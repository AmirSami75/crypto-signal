using CryptoSignal.Api.Application.Markers;
using CryptoSignal.Api.Domain.Enums.Trading;
using CryptoSignal.Api.Domain.Models.Trading;
using CryptoSignal.Infra.Base.DB.AbstractRepo;
using Microsoft.EntityFrameworkCore;

namespace CryptoSignal.Api.Application.Trading.Fleet;

/// <summary>
/// What the fleet as a whole remembers about one market, and the ranking weight that memory earns.
/// </summary>
/// <param name="Symbol">Market, e.g. <c>BTCUSDT</c>.</param>
/// <param name="ClosedTrades">Closed positions across every bot in the operating mode.</param>
/// <param name="Wins">Closed positions that ended with positive realised P&amp;L.</param>
/// <param name="NetPnl">Sum of realised P&amp;L across those closed positions.</param>
/// <param name="OpenNow">Bots currently holding this market in the fleet.</param>
/// <param name="LastClosedAt">Most recent close, if any.</param>
/// <param name="RecentLoss">Some bot lost money here inside the recent-loss window.</param>
/// <param name="Multiplier">Ranking weight the bots apply to a proposal on this market.</param>
public sealed record FleetSymbolKnowledge(
    string Symbol,
    int ClosedTrades,
    int Wins,
    decimal NetPnl,
    int OpenNow,
    DateTime? LastClosedAt,
    bool RecentLoss,
    double Multiplier);

/// <summary>
/// The fleet's shared memory: every bot's closed trades and live positions, aggregated per market.
/// </summary>
public interface IFleetKnowledgeService
{
    /// <summary>Knowledge for the named markets only (the candidate ranking path).</summary>
    Task<IReadOnlyDictionary<string, FleetSymbolKnowledge>> ForSymbolsAsync(
        OperatingMode mode,
        IReadOnlyCollection<string> symbols,
        CancellationToken cancellationToken);

    /// <summary>Every market the mode has traded or holds, strongest history first.</summary>
    Task<IReadOnlyList<FleetSymbolKnowledge>> SnapshotAsync(
        OperatingMode mode,
        CancellationToken cancellationToken);
}

/// <summary>
/// Turns the fleet's own closed positions and open books into a per-symbol conviction that every bot
/// reads before choosing which scanner proposal to take.
/// </summary>
/// <remarks>
/// <para>
/// This is the "sharing knowledge" half of the fleet: a bot does not only learn from its own fills. It
/// sees what all forty books did on a market (Bayesian-smoothed win rate, net P&amp;L), how crowded the
/// market currently is, and whether anyone just lost money there.
/// </para>
/// <para>
/// The multiplier is a ranking weight, never a hard veto: <see cref="PriorWinRate"/> 0.5 with
/// <see cref="PriorWeight"/> pseudo-trades gives a fresh market exactly 1.0, so a brand-new symbol is
/// neither blessed nor banned. The risk engine alone decides whether an order may be placed.
/// </para>
/// <para>
/// Everything is computed on demand from <see cref="BotPosition"/> — the positions table is the single
/// source of truth, so knowledge cannot drift from the books the way a duplicated summary table would.
/// </para>
/// </remarks>
public sealed class FleetKnowledgeService(IRepo<BotPosition> positions) : IFleetKnowledgeService, IScopedSvcMarker
{
    /// <summary>Win rate assumed for a market the fleet has never traded.</summary>
    public const double PriorWinRate = 0.5;

    /// <summary>Pseudo-trades backing the prior — two trades of evidence to move the needle materially.</summary>
    public const double PriorWeight = 2.0;

    /// <summary>How long after a losing close the market keeps a shared penalty.</summary>
    public static readonly TimeSpan RecentLossWindow = TimeSpan.FromMinutes(30);

    /// <summary>How many bots already holding the market before the crowding penalty bottoms out.</summary>
    private const int CrowdSaturation = 5;

    /// <summary>
    /// The ranking weight for one market: smoothed out-of-sample belief × crowding penalty × recent-loss
    /// memory, clamped to a band that can reorder candidates but cannot invent an edge.
    /// </summary>
    public static double Multiplier(int closedTrades, int wins, int openNow, bool recentLoss)
    {
        var sample = Math.Max(0, closedTrades);
        var posterior = (Math.Max(0, wins) + PriorWeight * PriorWinRate) / (sample + PriorWeight);

        // 0.5 posterior -> 1.0. 0.65 -> 1.12. 0.35 -> 0.88.
        var belief = 0.6 + 0.8 * posterior;

        // Crowding: every open bot on the market costs 12% of weight until the floor.
        var crowd = Math.Max(0.5, 1.0 - 0.12 * Math.Clamp(openNow, 0, CrowdSaturation));

        // A loss on this market inside the window is shared: the fleet pauses, it does not forget.
        var memory = recentLoss ? 0.85 : 1.0;

        return Math.Round(Math.Clamp(belief * crowd * memory, 0.4, 1.5), 3);
    }

    public async Task<IReadOnlyDictionary<string, FleetSymbolKnowledge>> ForSymbolsAsync(
        OperatingMode mode,
        IReadOnlyCollection<string> symbols,
        CancellationToken cancellationToken)
    {
        var rows = await LoadAsync(mode, symbols.ToArray(), cancellationToken);
        return rows.ToDictionary(
            row => row.Symbol,
            row => row,
            StringComparer.OrdinalIgnoreCase);
    }

    public async Task<IReadOnlyList<FleetSymbolKnowledge>> SnapshotAsync(
        OperatingMode mode,
        CancellationToken cancellationToken)
    {
        var rows = await LoadAsync(mode, null, cancellationToken);
        return rows
            .OrderByDescending(row => row.ClosedTrades)
            .ThenByDescending(row => row.OpenNow)
            .ThenBy(row => row.Symbol, StringComparer.Ordinal)
            .ToList();
    }

    private async Task<List<FleetSymbolKnowledge>> LoadAsync(
        OperatingMode mode,
        string[]? symbols,
        CancellationToken cancellationToken)
    {
        var closedQuery = positions.TableNoTracking
            .Where(p => p.OperatingMode == mode && p.Status == PositionStatus.Closed);

        var openQuery = positions.TableNoTracking
            .Where(p => p.OperatingMode == mode && p.Status == PositionStatus.Open);

        if (symbols is { Length: > 0 })
        {
            closedQuery = closedQuery.Where(p => symbols.Contains(p.Symbol));
            openQuery = openQuery.Where(p => symbols.Contains(p.Symbol));
        }

        var closed = await closedQuery
            .GroupBy(p => p.Symbol)
            .Select(g => new
            {
                Symbol = g.Key,
                Count = g.Count(),
                Wins = g.Count(p => p.RealizedPnl > 0),
                NetPnl = g.Sum(p => p.RealizedPnl),
                LastClosedAt = g.Max(p => p.ClosedAt),
            })
            .ToListAsync(cancellationToken);

        var open = await openQuery
            .GroupBy(p => p.Symbol)
            .Select(g => new { Symbol = g.Key, Count = g.Count() })
            .ToListAsync(cancellationToken);

        var lossCutoff = DateTime.UtcNow - RecentLossWindow;
        var recentLossQuery = positions.TableNoTracking
            .Where(p => p.OperatingMode == mode
                        && p.Status == PositionStatus.Closed
                        && p.ClosedAt != null
                        && p.ClosedAt >= lossCutoff
                        && p.RealizedPnl < 0);

        if (symbols is { Length: > 0 })
            recentLossQuery = recentLossQuery.Where(p => symbols.Contains(p.Symbol));

        var recentLosses = (await recentLossQuery
                .Select(p => p.Symbol)
                .Distinct()
                .ToListAsync(cancellationToken))
            .ToHashSet(StringComparer.OrdinalIgnoreCase);

        var openBySymbol = open.ToDictionary(x => x.Symbol, x => x.Count, StringComparer.OrdinalIgnoreCase);

        return closed
            .Select(row =>
            {
                var openNow = openBySymbol.TryGetValue(row.Symbol, out var count) ? count : 0;
                var recentLoss = recentLosses.Contains(row.Symbol);
                return new FleetSymbolKnowledge(
                    row.Symbol,
                    row.Count,
                    row.Wins,
                    row.NetPnl,
                    openNow,
                    row.LastClosedAt,
                    recentLoss,
                    Multiplier(row.Count, row.Wins, openNow, recentLoss));
            })
            .ToList();
    }
}
