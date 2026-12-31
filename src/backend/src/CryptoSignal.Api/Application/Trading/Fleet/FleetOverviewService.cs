using CryptoSignal.Api.Application.DTOs.Trading;
using CryptoSignal.Api.Application.Markers;
using CryptoSignal.Api.Application.Trading.Abstractions;
using CryptoSignal.Api.Application.Trading.Risk;
using CryptoSignal.Api.Domain.Enums.Trading;
using CryptoSignal.Api.Domain.Models.Trading;
using CryptoSignal.Infra.Base.DB.AbstractRepo;
using Microsoft.EntityFrameworkCore;

namespace CryptoSignal.Api.Application.Trading.Fleet;

/// <summary>
/// Builds the god's-eye fleet snapshot. Shared by the REST read and the SignalR push so both
/// transports carry byte-identical data.
/// </summary>
public interface IFleetOverviewService
{
    Task<FleetOverviewDto> BuildAsync(OperatingMode? operatingMode, CancellationToken cancellationToken);
}

/// <summary>
/// One read of the whole fleet: totals, every bot's live state, the shared knowledge board, the
/// decision feed, the cumulative profit curve and the decision manifold.
/// </summary>
/// <remarks>
/// <para>
/// Read-only and snapshot-shaped: the controller serves it, and <see cref="FleetStreamService"/>
/// calls the same method every few seconds and pushes the result through the hub.
/// </para>
/// <para>
/// The equity curve is bucketed by UTC day in memory from the closed positions; with a few thousand
/// closed trades that is cheaper than SQL date_trunc and keeps the bucketing unit in one place.
/// </para>
/// </remarks>
public sealed class FleetOverviewService(
    IRepo<TradingBot> bots,
    IRepo<BotPosition> positions,
    IRepo<StrategyDecision> decisions,
    IKillSwitchGuard killSwitches,
    IFleetKnowledgeService fleetKnowledge) : IFleetOverviewService, IScopedSvcMarker
{
    /// <summary>Days on the cumulative profit curve — old days are carried into its first point.</summary>
    public const int EquityWindowDays = 45;

    /// <summary>Knowledge rows sent per snapshot (the wall shows the top of the board).</summary>
    public const int KnowledgeRows = 40;

    /// <summary>Decision points on the manifold — newest first, then replayed oldest-first.</summary>
    public const int ManifoldPoints = 180;

    /// <summary>Decisions read for the feed / last-decision lookup.</summary>
    private const int DecisionWindowHours = 6;

    public async Task<FleetOverviewDto> BuildAsync(OperatingMode? operatingMode, CancellationToken ct)
    {
        var now = DateTime.UtcNow;
        var dayStart = new DateTime(now.Year, now.Month, now.Day, 0, 0, 0, DateTimeKind.Utc);

        // The knowledge board is per operating mode (paper and sandbox never share a book); when the
        // caller does not pin one, the board is the mode the fleet trades — sandbox on this platform.
        var mode = operatingMode ?? OperatingMode.Sandbox;

        var botQuery = bots.TableNoTracking;
        if (operatingMode.HasValue)
            botQuery = botQuery.Where(bot => bot.OperatingMode == operatingMode.Value);

        var fleet = await botQuery
            .OrderBy(bot => bot.Name)
            .Take(200)
            .ToListAsync(ct);

        var ids = fleet.Select(bot => bot.Id).ToList();

        var open = await positions.TableNoTracking
            .Where(p => ids.Contains(p.BotId) && p.Status == PositionStatus.Open)
            .OrderBy(p => p.OpenedAt)
            .ToListAsync(ct);

        var closed = await positions.TableNoTracking
            .Where(p => ids.Contains(p.BotId) && p.Status == PositionStatus.Closed)
            .GroupBy(p => p.BotId)
            .Select(g => new
            {
                BotId = g.Key,
                Trades = g.Count(),
                Wins = g.Count(p => p.RealizedPnl > 0),
                Pnl = g.Sum(p => p.RealizedPnl),
            })
            .ToListAsync(ct);

        var realizedToday = await positions.TableNoTracking
            .Where(p => ids.Contains(p.BotId) && p.ClosedAt != null && p.ClosedAt >= dayStart)
            .GroupBy(p => p.BotId)
            .Select(g => new { BotId = g.Key, Pnl = g.Sum(p => p.RealizedPnl) })
            .ToListAsync(ct);

        // The last decision per bot and the fleet-wide feed come from one bounded read: six hours of
        // decisions is more than the wall needs, and the per-bot pick runs in memory because there is no
        // "latest row per group" that EF translates here without a window function.
        var recent = await decisions.TableNoTracking
            .Where(d => ids.Contains(d.BotId) && d.CreatedAt >= now.AddHours(-DecisionWindowHours))
            .OrderByDescending(d => d.CreatedAt)
            .Select(d => new
            {
                d.BotId,
                d.CreatedAt,
                d.Symbol,
                d.Action,
                d.Direction,
                d.Confidence,
                d.ExpectedValue,
                d.ReasonCode,
            })
            .Take(4000)
            .ToListAsync(ct);

        var lastByBot = recent
            .GroupBy(d => d.BotId)
            .ToDictionary(g => g.Key, g => g.First());

        var names = fleet.ToDictionary(bot => bot.Id, bot => bot.Name);

        var blocked = new HashSet<Guid>();
        foreach (var bot in fleet)
        {
            if ((await killSwitches.GetBlockingAsync(bot, ct)).Count > 0)
                blocked.Add(bot.Id);
        }

        var openByBot = open
            .GroupBy(p => p.BotId)
            .ToDictionary(g => g.Key, g => g.OrderBy(p => p.OpenedAt).ToList());

        var botsDto = fleet
            .Select(bot =>
            {
                var botOpen = openByBot.TryGetValue(bot.Id, out var opened) ? opened : [];
                var position = botOpen.FirstOrDefault();
                var agg = closed.FirstOrDefault(x => x.BotId == bot.Id);
                var today = realizedToday.FirstOrDefault(x => x.BotId == bot.Id)?.Pnl ?? 0m;
                lastByBot.TryGetValue(bot.Id, out var last);

                return new FleetBotDto
                {
                    Id = bot.Id,
                    Name = bot.Name,
                    Symbol = bot.Symbol,
                    Interval = bot.Interval,
                    Kind = bot.Kind,
                    Status = bot.Status,
                    StatusReason = bot.StatusReason,
                    OperatingMode = bot.OperatingMode,
                    MinimumConfidence = bot.MinimumConfidence,
                    TakeProfitAtrMultiple = bot.TakeProfitAtrMultiple,
                    StopLossAtrMultiple = bot.StopLossAtrMultiple,
                    MaxHoldingPeriods = bot.MaxHoldingPeriods,
                    CadenceSeconds = bot.CadenceSeconds,
                    QuoteNotionalPerTrade = bot.QuoteNotionalPerTrade,
                    Leverage = bot.Leverage,
                    LastTickAt = bot.LastTickAt,
                    FaultedAt = bot.FaultedAt,
                    BlockedByKillSwitch = blocked.Contains(bot.Id),
                    OpenPositions = botOpen.Count,
                    RealizedPnl = agg?.Pnl ?? 0m,
                    RealizedToday = today,
                    ClosedTrades = agg?.Trades ?? 0,
                    Wins = agg?.Wins ?? 0,
                    Position = position is null
                        ? null
                        : new FleetPositionDto
                        {
                            Symbol = position.Symbol,
                            Direction = position.Direction,
                            EntryPrice = position.AverageEntryPrice,
                            Quantity = position.Quantity,
                            EntryNotional = position.EntryNotional,
                            UnrealizedPnl = position.UnrealizedPnl,
                            TakeProfitPrice = position.TakeProfitPrice,
                            StopLossPrice = position.StopLossPrice,
                            OpenedAt = position.OpenedAt,
                            BarsHeld = position.BarsHeld,
                        },
                    LastDecision = last is null
                        ? null
                        : new FleetDecisionDto
                        {
                            At = last.CreatedAt,
                            Symbol = last.Symbol,
                            Action = last.Action,
                            Direction = last.Direction,
                            Confidence = last.Confidence,
                            ExpectedValue = last.ExpectedValue,
                            ReasonCode = last.ReasonCode,
                        },
                };
            })
            .ToList();

        var memory = await fleetKnowledge.SnapshotAsync(mode, ct);

        var totals = new FleetTotalsDto
        {
            Bots = fleet.Count,
            Active = fleet.Count(bot => bot.Status == BotStatus.Active),
            Holding = botsDto.Count(bot => bot.OpenPositions > 0),
            Faulted = fleet.Count(bot => bot.Status == BotStatus.Faulted),
            OpenPositions = open.Count,
            OpenNotional = open.Sum(p => p.EntryNotional),
            RealizedToday = realizedToday.Sum(x => x.Pnl),
            RealizedLifetime = closed.Sum(x => x.Pnl),
            ClosedTrades = closed.Sum(x => x.Trades),
            Wins = closed.Sum(x => x.Wins),
            WinRate = closed.Sum(x => x.Trades) > 0
                ? Math.Round((decimal)closed.Sum(x => x.Wins) / closed.Sum(x => x.Trades), 4)
                : 0m,
        };

        // Markets the fleet holds right now come first; behind them the deepest history. That mixes
        // "what is live" with "what we remember" on a board whose whole job is both.
        var knowledgeRows = memory
            .OrderByDescending(k => k.OpenNow)
            .ThenByDescending(k => k.ClosedTrades)
            .Take(KnowledgeRows)
            .Select(k => new FleetKnowledgeRowDto
            {
                Symbol = k.Symbol,
                ClosedTrades = k.ClosedTrades,
                Wins = k.Wins,
                WinRate = k.ClosedTrades > 0 ? Math.Round((decimal)k.Wins / k.ClosedTrades, 4) : 0m,
                NetPnl = k.NetPnl,
                OpenNow = k.OpenNow,
                LastClosedAt = k.LastClosedAt,
                RecentLoss = k.RecentLoss,
                Multiplier = k.Multiplier,
            })
            .ToList();

        var feed = recent
            .Take(16)
            .Select(d => new FleetFeedItemDto
            {
                At = d.CreatedAt,
                BotId = d.BotId,
                BotName = names.TryGetValue(d.BotId, out var name) ? name : string.Empty,
                Symbol = d.Symbol,
                Action = d.Action,
                Direction = d.Direction,
                Confidence = d.Confidence,
                ExpectedValue = d.ExpectedValue,
                ReasonCode = d.ReasonCode,
            })
            .ToList();

        var equity = await BuildEquityAsync(ids, now, ct);

        // Newest decisions, replayed oldest-first: the manifold's time axis reads left to right.
        var manifoldRaw = await decisions.TableNoTracking
            .Where(d => ids.Contains(d.BotId))
            .OrderByDescending(d => d.CreatedAt)
            .Take(ManifoldPoints)
            .Select(d => new
            {
                d.BotId,
                d.CreatedAt,
                d.Symbol,
                d.Action,
                d.Direction,
                d.Confidence,
                d.ExpectedValue,
            })
            .ToListAsync(ct);

        var manifold = manifoldRaw
            .OrderBy(d => d.CreatedAt)
            .Select(d => new FleetManifoldPointDto
            {
                At = d.CreatedAt,
                BotId = d.BotId,
                Symbol = d.Symbol,
                Action = d.Action,
                Direction = d.Direction,
                Confidence = d.Confidence,
                ExpectedValue = d.ExpectedValue,
            })
            .ToList();

        return new FleetOverviewDto
        {
            GeneratedAt = now,
            OperatingMode = mode,
            Totals = totals,
            Bots = botsDto,
            Knowledge = knowledgeRows,
            Feed = feed,
            Equity = equity,
            Manifold = manifold,
        };
    }

    /// <summary>
    /// Cumulative realised P&amp;L, one point per UTC day for the last <see cref="EquityWindowDays"/>
    /// days. Trades older than the window are carried into its first point, so the curve starts at
    /// the fleet's true running total instead of at zero.
    /// </summary>
    private async Task<IReadOnlyList<FleetEquityPointDto>> BuildEquityAsync(
        IReadOnlyCollection<Guid> ids,
        DateTime now,
        CancellationToken ct)
    {
        var closed = await positions.TableNoTracking
            .Where(p => ids.Contains(p.BotId)
                        && p.Status == PositionStatus.Closed
                        && p.ClosedAt != null)
            .OrderBy(p => p.ClosedAt)
            .Select(p => new { ClosedAt = p.ClosedAt!.Value, p.RealizedPnl })
            .ToListAsync(ct);

        if (closed.Count == 0)
            return [];

        var windowStart = now.Date.AddDays(-(EquityWindowDays - 1));
        var carry = 0m;
        var daily = new Dictionary<DateTime, (decimal Pnl, int Trades)>();

        foreach (var trade in closed)
        {
            var day = trade.ClosedAt.Date;
            if (day < windowStart)
            {
                carry += trade.RealizedPnl;
                continue;
            }

            daily.TryGetValue(day, out var bucket);
            daily[day] = (bucket.Pnl + trade.RealizedPnl, bucket.Trades + 1);
        }

        var points = new List<FleetEquityPointDto>();
        var running = carry;

        for (var day = windowStart; day <= now.Date; day = day.AddDays(1))
        {
            daily.TryGetValue(day, out var bucket);
            running += bucket.Pnl;
            points.Add(new FleetEquityPointDto
            {
                Day = DateTime.SpecifyKind(day, DateTimeKind.Utc),
                DailyPnl = bucket.Pnl,
                CumulativePnl = running,
                Trades = bucket.Trades,
            });
        }

        return points;
    }
}
