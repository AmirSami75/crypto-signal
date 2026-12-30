using CryptoSignal.Api.Adapter.Persistence.Contexts;
using CryptoSignal.Api.Adapter.Repos.Implementations.Trading;
using CryptoSignal.Api.Application.DTOs.Trading;
using CryptoSignal.Api.Application.Trading.Abstractions;
using CryptoSignal.Api.Application.Trading.MarketData;
using CryptoSignal.Api.Application.Trading.Models;
using CryptoSignal.Api.Application.Trading.Portfolio;
using CryptoSignal.Api.Domain.Enums.Trading;
using CryptoSignal.Api.Domain.Models.Trading;
using Microsoft.EntityFrameworkCore;
using Moq;
using Xunit;

namespace CryptoSignal.Tests;

/// <summary>The first page's numbers: they add up, belong to the portfolio alone, and say when they are old.</summary>
public sealed class PortfolioLiveTests
{
    private static readonly DateTime Start = DateTime.UtcNow.AddHours(-2);

    private readonly CryptoSignalDbContext _db = new(
        new DbContextOptionsBuilder<CryptoSignalDbContext>().UseInMemoryDatabase(Guid.NewGuid().ToString()).Options);

    private DateTimeOffset _pricesReadAt = DateTimeOffset.UtcNow;

    private PortfolioLiveService Service()
    {
        var switches = new KillSwitchRepo(_db);
        var from = new DateTimeOffset(Start.AddMinutes(-3), TimeSpan.Zero);
        IReadOnlyList<MarketCandleData> candles =
        [
            new(from.AddMinutes(-5), from, 90m, 90m, 90m, 90m, 1m),
            new(from, from.AddMinutes(5), 100m, 100m, 100m, 100m, 1m),
            new(from.AddMinutes(5), from.AddMinutes(10), 110m, 110m, 110m, 110m, 1m),
        ];
        var prices = new Dictionary<string, decimal> { ["BTCUSDT"] = 120m, ["AUSDT"] = 11m, ["BUSDT"] = 11m };
        (PortfolioBook? Book, string? Problem) book = (null, "no book");
        (IReadOnlyDictionary<string, decimal> Prices, DateTimeOffset ReadAt) board = (prices, _pricesReadAt);
        return new PortfolioLiveService(
            new TradingBotRepo(_db), new BotPositionRepo(_db), new PortfolioEquityPointRepo(_db), switches,
            new Api.Application.Trading.Risk.KillSwitchGuard(switches),
            Mock.Of<IPortfolioBookReader>(r => r.ReadAsync(It.IsAny<CancellationToken>()) == Task.FromResult(book)),
            Mock.Of<IVenuePriceBoard>(b => b.GetAsync(It.IsAny<CancellationToken>()) == Task.FromResult(board)),
            Mock.Of<IMarketDataSourceResolver>(r => r.Resolve(It.IsAny<MarketVenue>())
                == Mock.Of<IMarketDataSource>(s => s.GetClosedCandlesAsync(
                    It.IsAny<string>(), It.IsAny<string>(), It.IsAny<int>(), It.IsAny<CancellationToken>())
                    == Task.FromResult(candles))));
    }

    private TradingBot Bot(string name, BotStatus status = BotStatus.Active, BotKind kind = BotKind.Portfolio)
    {
        var bot = new TradingBot
        {
            Name = name, Symbol = "*", Interval = "5m", Kind = kind, OperatingMode = OperatingMode.Sandbox,
            Status = status, QuoteNotionalPerTrade = 100m, LastTickAt = DateTime.UtcNow,
        };
        _db.Add(bot);
        _db.SaveChanges();
        return bot;
    }

    private void Hold(TradingBot bot, string symbol, TradeDirection side, decimal fees, decimal? closedNet = null, decimal? stop = 1m)
    {
        _db.Add(new BotPosition
        {
            BotId = bot.Id, OperatingMode = OperatingMode.Sandbox, Symbol = symbol, Direction = side,
            Status = closedNet is null ? PositionStatus.Open : PositionStatus.Closed, OpenedAt = Start,
            ClosedAt = closedNet is null ? null : Start.AddHours(1), RealizedPnl = closedNet ?? 0m,
            AverageEntryPrice = 10m, Quantity = 5m, EntryNotional = 50m, FeesPaid = fees, StopLossPrice = stop,
        });
        _db.SaveChanges();
    }

    [Fact]
    public async Task The_parts_add_up_to_the_net_and_other_bots_are_left_out()
    {
        var first = Bot("p-1");
        Hold(first, "OLDUSDT", TradeDirection.Long, fees: 0.2m, closedNet: 2.8m); // 3 before fees
        Hold(first, "AUSDT", TradeDirection.Long, fees: 0.1m); // +5
        Hold(Bot("p-2"), "BUSDT", TradeDirection.Short, fees: 0.1m); // -5
        Hold(Bot("scanner", kind: BotKind.Scanner), "AUSDT", TradeDirection.Long, fees: 9m);

        var live = await Service().BuildAsync(CancellationToken.None);

        Assert.Equal((0m, 3m, 0.4m, 2.6m), (live.OpenPnl, live.ClosedPnl, live.Fees, live.NetPnl));
        Assert.Equal((200m, 55m, 55m), (live.Capital, live.LongNotional, live.ShortNotional));
        Assert.Equal([4.9m, -5.1m], live.Bots.Select(b => b.Pnl));
        Assert.Equal(PositionCloseReason.Manual, live.Events[0].CloseReason); // newest first
        Assert.Equal(4, live.Events.Count);
        Assert.Equal([PortfolioAlertCode.BookMissing], live.Alerts.Select(a => a.Code));
    }

    [Fact]
    public async Task What_needs_a_person_is_an_alert()
    {
        Bot("faulted", BotStatus.Faulted);
        Hold(Bot("paused", BotStatus.Paused), "AUSDT", TradeDirection.Long, fees: 0m, stop: null);
        Bot("silent").LastTickAt = DateTime.UtcNow.AddMinutes(-20);
        _db.Add(new KillSwitch { Scope = KillSwitchScope.Global, IsEngaged = true, Reason = "stop" });
        await _db.SaveChangesAsync();

        var codes = (await Service().BuildAsync(CancellationToken.None)).Alerts
            .Where(a => a.BotName is not null).ToLookup(a => a.BotName, a => a.Code);

        Assert.Equal([PortfolioAlertCode.BotFaulted, PortfolioAlertCode.BotBlocked], codes["faulted"]);
        Assert.Equal(
            [PortfolioAlertCode.HoldingWhileStopped, PortfolioAlertCode.NoStopLoss, PortfolioAlertCode.BotBlocked], codes["paused"]);
        Assert.Equal([PortfolioAlertCode.BotSilent, PortfolioAlertCode.BotBlocked], codes["silent"]);
    }

    [Fact]
    public async Task The_curve_starts_at_zero_and_never_stores_an_old_price()
    {
        await Service().RecordAsync(CancellationToken.None); // nothing held yet
        Hold(Bot("p-1"), "AUSDT", TradeDirection.Long, fees: 0.1m);

        _pricesReadAt = DateTimeOffset.UtcNow.AddMinutes(-2);
        await Service().RecordAsync(CancellationToken.None);
        Assert.Contains(
            PortfolioAlertCode.PricesStale, (await Service().BuildAsync(CancellationToken.None)).Alerts.Select(a => a.Code));
        Assert.Empty(_db.Set<PortfolioEquityPoint>());

        _pricesReadAt = DateTimeOffset.UtcNow;
        await Service().RecordAsync(CancellationToken.None);
        await Service().RecordAsync(CancellationToken.None);

        var curve = (await Service().BuildAsync(CancellationToken.None)).Equity;
        Assert.Equal([0m, 4.9m, 4.9m], curve.Select(e => e.NetPnl));
        Assert.Equal([100m, 120m, 120m], curve.Select(e => e.BtcPrice));
        Assert.Equal(Start, curve[0].At);
    }
}
