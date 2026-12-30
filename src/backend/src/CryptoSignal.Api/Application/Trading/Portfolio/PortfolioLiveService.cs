using CryptoSignal.Api.Application.DTOs.Trading;
using CryptoSignal.Api.Application.Markers;
using CryptoSignal.Api.Application.Trading.Abstractions;
using CryptoSignal.Api.Application.Trading.MarketData;
using CryptoSignal.Api.Domain.Enums.Trading;
using CryptoSignal.Api.Domain.Models.Trading;
using CryptoSignal.Infra.Base.DB.AbstractRepo;
using Microsoft.EntityFrameworkCore;

namespace CryptoSignal.Api.Application.Trading.Portfolio;

public interface IPortfolioLiveService
{
    Task<PortfolioLiveDto> BuildAsync(CancellationToken cancellationToken);

    /// <summary>Stores one point of the equity curve, or nothing when there is nothing true to store.</summary>
    Task RecordAsync(CancellationToken cancellationToken);
}

/// <summary>The sandbox portfolio bots measured at the venue's live prices. Reads only; it never places an order.</summary>
public sealed class PortfolioLiveService(
    IRepo<TradingBot> bots,
    IRepo<BotPosition> positions,
    IRepo<PortfolioEquityPoint> equity,
    IRepo<KillSwitch> killSwitches,
    IKillSwitchGuard killSwitchGuard,
    IPortfolioBookReader portfolioBook,
    IVenuePriceBoard priceBoard,
    IMarketDataSourceResolver marketData) : IPortfolioLiveService, IScopedSvcMarker
{
    private const string Btc = "BTCUSDT";
    private const int EventCount = 14;
    private const int MaxEquityPoints = 400;

    private static readonly TimeSpan PricesStaleAfter = TimeSpan.FromSeconds(30);

    /// <summary>Two missed 5-minute candles and a minute of grace.</summary>
    private static readonly TimeSpan SilentAfter = TimeSpan.FromMinutes(11);

    public async Task<PortfolioLiveDto> BuildAsync(CancellationToken cancellationToken)
    {
        var now = DateTime.UtcNow;
        var fleet = await bots.TableNoTracking
            .Where(b => b.Kind == BotKind.Portfolio && b.OperatingMode == OperatingMode.Sandbox && !b.IsDeleted)
            .OrderBy(b => b.Name)
            .ToListAsync(cancellationToken);
        var names = fleet.ToDictionary(b => b.Id, b => b.Name);
        var ids = names.Keys.ToList();

        // shortcut: reads every position ever held (about 40 a day at most); aggregate in SQL after a year of them.
        var held = await positions.TableNoTracking
            .Where(p => ids.Contains(p.BotId) && p.OperatingMode == OperatingMode.Sandbox && !p.IsDeleted)
            .ToListAsync(cancellationToken);
        var open = held.Where(p => p.Status == PositionStatus.Open).ToList();
        var closed = held.Where(p => p.Status == PositionStatus.Closed).ToList();
        var openByBot = open.ToLookup(p => p.BotId);

        var (prices, readAt) = await priceBoard.GetAsync(cancellationToken);
        var pricesLive = DateTimeOffset.UtcNow - readAt < PricesStaleAfter && open.All(p => prices.ContainsKey(p.Symbol));

        decimal Price(BotPosition p) =>
            prices.TryGetValue(p.Symbol, out var live) ? live : p.LastMarkPrice ?? p.AverageEntryPrice;
        decimal Moved(BotPosition p) =>
            (p.Direction == TradeDirection.Long ? 1m : -1m) * (Price(p) - p.AverageEntryPrice) * p.Quantity;
        decimal Exposure(TradeDirection side) => open.Where(p => p.Direction == side).Sum(p => Price(p) * p.Quantity);

        var openPnl = open.Sum(Moved);
        var fees = held.Sum(p => p.FeesPaid);
        // RealizedPnl is already net of the fees recorded on the same row.
        var closedPnl = closed.Sum(p => p.RealizedPnl + p.FeesPaid);

        var (book, bookProblem) = await portfolioBook.ReadAsync(cancellationToken);

        var alerts = new List<PortfolioAlertDto>();
        if (!pricesLive)
            alerts.Add(new(PortfolioAlertCode.PricesStale));
        if (book is null)
            alerts.Add(new(PortfolioAlertCode.BookMissing, Detail: bookProblem));
        else if (book.ValidUntil <= DateTimeOffset.UtcNow)
            alerts.Add(new(PortfolioAlertCode.BookExpired, Detail: book.Day));

        var anySwitch = await killSwitches.TableNoTracking
            .AnyAsync(k => k.IsEngaged && !k.IsDeleted, cancellationToken);
        foreach (var bot in fleet)
        {
            var holding = openByBot[bot.Id].FirstOrDefault();
            void Alert(PortfolioAlertCode code, string? detail = null) => alerts.Add(new(code, bot.Id, bot.Name, detail));

            if (bot.Status == BotStatus.Faulted)
                Alert(PortfolioAlertCode.BotFaulted, bot.StatusReason);
            else if (bot.Status != BotStatus.Active && holding is not null)
                Alert(PortfolioAlertCode.HoldingWhileStopped, holding.Symbol);
            else if (bot.Status == BotStatus.Active && bot.LastTickAt is { } tick && now - tick > SilentAfter)
                Alert(PortfolioAlertCode.BotSilent);

            if (holding is { StopLossPrice: null })
                Alert(PortfolioAlertCode.NoStopLoss, holding.Symbol);
            if (anySwitch && (await killSwitchGuard.GetBlockingAsync(bot, cancellationToken)).Count > 0)
                Alert(PortfolioAlertCode.BotBlocked);
        }

        var events = held
            .Select(p => new PortfolioEventDto(
                p.OpenedAt, p.BotId, names[p.BotId], p.Symbol, p.Direction, p.EntryNotional, null, null))
            .Concat(closed.Where(p => p.ClosedAt is not null).Select(p => new PortfolioEventDto(
                p.ClosedAt!.Value, p.BotId, names[p.BotId], p.Symbol, p.Direction, p.EntryNotional,
                p.CloseReason ?? PositionCloseReason.Manual, p.RealizedPnl)))
            .OrderByDescending(e => e.At)
            .Take(EventCount)
            .ToList();

        var curve = await equity.TableNoTracking
            .Where(e => !e.IsDeleted)
            .OrderBy(e => e.At)
            .Select(e => new PortfolioEquityDto(e.At, e.NetPnl, e.BtcPrice))
            .ToListAsync(cancellationToken);

        return new PortfolioLiveDto(
            now,
            pricesLive,
            held.Count == 0 ? null : held.Min(p => p.OpenedAt),
            fleet.Sum(b => b.QuoteNotionalPerTrade),
            openPnl + closedPnl - fees,
            openPnl,
            closedPnl,
            fees,
            closed.Count,
            closed.Count(p => p.RealizedPnl > 0m),
            Exposure(TradeDirection.Long),
            Exposure(TradeDirection.Short),
            book?.Day,
            prices.TryGetValue(Btc, out var btc) ? btc : null,
            [.. fleet.Select(b => openByBot[b.Id].FirstOrDefault() is { } p
                ? new PortfolioLiveBotDto(
                    b.Id, b.Name, b.Status, p.Symbol, p.Direction, p.AverageEntryPrice, Price(p),
                    p.EntryNotional, Moved(p) + p.RealizedPnl - p.FeesPaid)
                : new PortfolioLiveBotDto(b.Id, b.Name, b.Status, null, null, null, null, null, null))],
            alerts,
            events,
            Thin(curve));
    }

    public async Task RecordAsync(CancellationToken cancellationToken)
    {
        var live = await BuildAsync(cancellationToken);
        // A point measured at old prices would look like a real one for ever.
        if (live is not { StartedAt: { } startedAt, PricesLive: true, BtcPrice: { } btcPrice })
            return;

        if (live.Equity.Count == 0)
        {
            // The curve begins where the portfolio did: nothing earned, and Bitcoin's price at that time.
            var candles = await marketData.Resolve(MarketVenue.BinanceFuturesTestnet)
                .GetClosedCandlesAsync(Btc, "5m", 300, cancellationToken);
            var start = candles.LastOrDefault(c => c.OpenTime.UtcDateTime <= startedAt) ?? candles[0];
            await equity.AddAsync(
                new PortfolioEquityPoint { At = startedAt, NetPnl = 0m, BtcPrice = start.Open }, saveNow: false, cancellationToken);
        }

        await equity.AddAsync(
            new PortfolioEquityPoint { At = live.GeneratedAt, NetPnl = live.NetPnl, BtcPrice = btcPrice },
            saveNow: true, cancellationToken);
    }

    /// <summary>Every n-th point, always with the first and the last.</summary>
    private static List<PortfolioEquityDto> Thin(List<PortfolioEquityDto> curve)
    {
        var step = curve.Count / MaxEquityPoints + 1;
        return [.. curve.Where((_, i) => i % step == 0 || i == curve.Count - 1)];
    }
}
