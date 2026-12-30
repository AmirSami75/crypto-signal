using CryptoSignal.Api.Adapter.Persistence.Contexts;
using CryptoSignal.Api.Adapter.Repos.Implementations.Trading;
using CryptoSignal.Api.Application.Security;
using CryptoSignal.Api.Application.Trading.Abstractions;
using CryptoSignal.Api.Application.Trading.Fleet;
using CryptoSignal.Api.Application.Trading.Execution;
using CryptoSignal.Api.Application.Trading.Models;
using CryptoSignal.Api.Application.Trading.Portfolio;
using CryptoSignal.Api.Application.Trading.Risk;
using CryptoSignal.Api.Clients;
using CryptoSignal.Api.Contracts;
using CryptoSignal.Api.Domain.Enums.Trading;
using CryptoSignal.Api.Domain.Models.Trading;
using Microsoft.EntityFrameworkCore;
using Microsoft.Extensions.Logging.Abstractions;
using Microsoft.Extensions.Options;
using Moq;
using Xunit;

namespace CryptoSignal.Tests;

/// <summary>
/// Whole ticks through the real executor and the real risk engine, against a scripted venue: a position is
/// protected or closed, and no limit stands between a position and its exit.
/// </summary>
public sealed partial class ExecutionSafetyTests
{
    private const string Symbol = "BTCUSDT";

    private readonly CryptoSignalDbContext _db = new(
        new DbContextOptionsBuilder<CryptoSignalDbContext>().UseInMemoryDatabase(Guid.NewGuid().ToString()).Options);

    private readonly FakeVenue _venue = new();
    private readonly TradingBot _bot;
    private MlBotAction _advice = MlBotAction.Hold;

    public ExecutionSafetyTests()
    {
        _bot = new TradingBot
        {
            Name = "t", Symbol = Symbol, Interval = "5m", Venue = MarketVenue.BinanceFuturesTestnet,
            OperatingMode = OperatingMode.Sandbox, Status = BotStatus.Active, QuoteNotionalPerTrade = 100m,
            TakeProfitPercent = 2m, StopLossPercent = 1m, MaxOrderNotional = 1000m, MaxPositionNotional = 1000m,
            MaxDailyLoss = 50m, MaxDrawdown = 30m, MaxConcurrentPositions = 1, MaxOrdersPerDay = 10,
            MaxConsecutiveFailures = 3, MaxSlippageBps = 10,
        };
        _db.Add(_bot);
        _db.SaveChanges();
    }

    [Fact]
    public async Task An_entry_whose_bracket_is_placed_stays_open()
    {
        _advice = MlBotAction.Open;

        var outcome = await Tick();

        Assert.Equal(TickResult.Traded, outcome.Result);
        Assert.Equal(PositionStatus.Open, Position().Status);
        Assert.Equal([OrderSide.Buy], _venue.Orders);
    }

    [Fact]
    public async Task An_entry_whose_bracket_is_refused_is_closed_in_the_same_tick()
    {
        _advice = MlBotAction.Open;
        _venue.AcceptsBrackets = false;

        await Tick();

        Assert.Equal([OrderSide.Buy, OrderSide.Sell], _venue.Orders);
        Assert.Equal(PositionStatus.Closed, Position().Status);
        Assert.Equal(PositionCloseReason.Unprotected, Position().CloseReason);
    }

    [Fact]
    public async Task A_position_that_lost_its_bracket_gets_it_back()
    {
        HoldPosition();
        _venue.BracketRests = false;

        await Tick();

        Assert.True(_venue.BracketRests);
        Assert.Empty(_venue.Orders);
        Assert.Equal(PositionStatus.Open, Position().Status);
    }

    [Fact]
    public async Task An_unreadable_venue_is_not_treated_as_a_naked_or_a_flat_position()
    {
        HoldPosition();
        _venue.BracketRests = null;
        _venue.Live = null;

        await Tick();

        Assert.Equal(0, _venue.BracketsPlaced);
        Assert.Empty(_venue.Orders);
        Assert.Equal(PositionStatus.Open, Position().Status);
    }

    [Fact]
    public async Task A_model_bot_settles_a_position_the_venue_closed()
    {
        HoldPosition();
        _venue.Live = 0m;
        _venue.CloseReport = new VenueCloseReport(99m, -1m, 0m, DateTime.UtcNow, 1m);

        await Tick();

        Assert.Equal(PositionStatus.Closed, Position().Status);
        Assert.Equal(PositionCloseReason.StopLossTouched, Position().CloseReason);
        Assert.Equal(-1m, Position().RealizedPnl);
    }

    [Fact]
    public async Task Exhausted_limits_do_not_block_an_exit()
    {
        HoldPosition();
        AddClosed(-500m); // past the daily loss and the drawdown
        for (var i = 0; i < 10; i++) // past the order quota
            _db.Add(new OrderIntent
            {
                BotId = _bot.Id, OperatingMode = _bot.OperatingMode, Symbol = Symbol, ClientOrderId = $"x{i}",
                Status = OrderIntentStatus.Filled, SubmittedAt = DateTime.UtcNow, Quantity = 1m,
            });
        await _db.SaveChangesAsync();
        _advice = MlBotAction.Close;

        var outcome = await Tick();

        Assert.Equal(TickResult.Traded, outcome.Result);
        Assert.Equal([OrderSide.Sell], _venue.Orders);
        Assert.False(_venue.BracketRests); // cancelled once the close was confirmed
    }

    [Fact]
    public async Task A_refused_close_leaves_the_bracket_resting()
    {
        HoldPosition();
        _advice = MlBotAction.Close;
        _venue.NextOutcome = BrokerOutcome.Rejected;

        await Tick();

        Assert.True(_venue.BracketRests);
        Assert.Equal(PositionStatus.Open, Position().Status);
    }

    [Fact]
    public async Task A_part_filled_close_keeps_the_rest_open_and_the_books_add_up()
    {
        HoldPosition(fees: 0.1m);
        _advice = MlBotAction.Close;
        _venue.FillFraction = 0.25m;

        await Tick();

        Assert.Equal(PositionStatus.Open, Position().Status);
        Assert.Equal(0.75m, Position().Quantity);

        _venue.FillFraction = 1m;
        _venue.AcceptsBrackets = false;
        _venue.BracketRests = false; // forces the remainder closed on the next tick
        await Tick();

        Assert.Equal(PositionStatus.Closed, Position().Status);
        Assert.Equal(-0.1m, Position().RealizedPnl); // bought and sold at 100: only the fee is lost
    }

    [Theory]
    [InlineData(-29, true)]
    [InlineData(-30, false)]
    public async Task Entries_stop_once_the_drawdown_from_the_peak_reaches_the_limit(int fall, bool allowed)
    {
        AddClosed(100m, daysAgo: 3); // still 70 up overall, but down from the peak
        AddClosed(fall, daysAgo: 2);
        await _db.SaveChangesAsync();
        _advice = MlBotAction.Open;

        var outcome = await Tick();

        Assert.Equal(allowed ? TickResult.Traded : TickResult.RiskDenied, outcome.Result);
        if (!allowed)
            Assert.Equal([RiskCheck.LossAndDrawdownWithinLimits], outcome.FailedChecks!);
    }

    [Fact]
    public async Task A_held_position_is_marked_to_the_last_candle()
    {
        HoldPosition(entry: 104m);

        await Tick();

        Assert.Equal(-4m, Position().UnrealizedPnl);
        Assert.Equal(100m, Position().LastMarkPrice);
    }

    [Fact]
    public async Task An_ambiguous_entry_that_filled_is_booked_and_protected_on_reconciliation()
    {
        _advice = MlBotAction.Open;
        _venue.NextOutcome = BrokerOutcome.Ambiguous;

        Assert.Equal(TickResult.Faulted, (await Tick()).Result);
        Assert.Empty(_db.Set<BotPosition>());

        _db.Set<OrderIntent>().Single().SubmittedAt = DateTime.UtcNow.AddMinutes(-5);
        await _db.SaveChangesAsync();
        await MakeExecutor().ReconcileAmbiguousAsync(_bot.Id, CancellationToken.None);

        Assert.Equal(PositionStatus.Open, Position().Status);
        Assert.Equal(1, _venue.BracketsPlaced);
        Assert.Equal(OrderIntentStatus.Filled, _db.Set<OrderIntent>().Single().Status);
    }

    [Theory]
    [InlineData("Order does not exist. (code -2013)", OrderIntentStatus.Rejected)]
    [InlineData("Too many requests (code -1003)", OrderIntentStatus.Ambiguous)]
    public async Task Only_an_unknown_order_answer_clears_an_ambiguous_intent(string answer, OrderIntentStatus expected)
    {
        _advice = MlBotAction.Open;
        _venue.NextOutcome = BrokerOutcome.Ambiguous;
        await Tick();
        _db.Set<OrderIntent>().Single().SubmittedAt = DateTime.UtcNow.AddMinutes(-5);
        await _db.SaveChangesAsync();
        _venue.ReconcileRefusal = answer;

        await MakeExecutor().ReconcileAmbiguousAsync(_bot.Id, CancellationToken.None);

        Assert.Equal(expected, _db.Set<OrderIntent>().Single().Status);
        Assert.Empty(_db.Set<BotPosition>());
    }

    [Fact]
    public async Task An_engaged_kill_switch_still_blocks_a_close()
    {
        HoldPosition();
        _db.Add(new KillSwitch { Scope = KillSwitchScope.Global, IsEngaged = true, Reason = "stop" });
        await _db.SaveChangesAsync();
        _advice = MlBotAction.Close;

        Assert.Equal(TickResult.Blocked, (await Tick()).Result);
        Assert.Empty(_venue.Orders);
        Assert.True(_venue.BracketRests);
    }

    // ── scaffolding ──────────────────────────────────────────────────────────────

    private BotPosition Position() => _db.Set<BotPosition>().Single(p => p.OpenedFromCandleOpenTime != default);

    private void HoldPosition(decimal entry = 100m, decimal fees = 0m)
    {
        _db.Add(new BotPosition
        {
            BotId = _bot.Id, OperatingMode = _bot.OperatingMode, Venue = _bot.Venue, Symbol = Symbol,
            Direction = TradeDirection.Long, AverageEntryPrice = entry, Quantity = 1m, EntryNotional = entry,
            TakeProfitPrice = 110m, StopLossPrice = 99m, FeesPaid = fees,
            OpenedAt = DateTime.UtcNow.AddMinutes(-20), OpenedFromCandleOpenTime = DateTime.UtcNow.AddMinutes(-25),
        });
        _db.SaveChanges();
        _venue.Live = 1m;
        _venue.BracketRests = true;
    }

    private void AddClosed(decimal pnl, int daysAgo = 0) => _db.Add(new BotPosition
    {
        BotId = _bot.Id, OperatingMode = _bot.OperatingMode, Venue = _bot.Venue, Symbol = Symbol, Quantity = 1m,
        Status = PositionStatus.Closed, RealizedPnl = pnl, ClosedAt = DateTime.UtcNow.AddDays(-daysAgo),
    });

    private async Task<TickOutcome> Tick()
    {
        // Each tick is a new candle to the bot, as a real one would be.
        foreach (var decision in _db.Set<StrategyDecision>())
            decision.CandleOpenTime = decision.CandleOpenTime.AddDays(-1);
        _bot.LastEvaluatedCandleOpenTime = null;
        await _db.SaveChangesAsync();
        return await MakeExecutor().ExecuteAsync(_bot.Id, CancellationToken.None);
    }

    private BotTickExecutor MakeExecutor()
    {
        var limits = Options.Create(new TradingRiskOptions
        {
            EnabledOperatingModes = ["Sandbox"], AllowedSymbols = [Symbol], SpotOnly = false, MaxLeverage = 5,
            MaxOrderNotional = 1000m, MaxPositionNotional = 1000m, MaxDailyLoss = 50m, MaxOrdersPerDay = 10,
            MaxConcurrentPositions = 1, MaxCandleAgeIntervals = 3, MaxConsecutiveFailures = 3,
            FleetMaxOpenPositions = 5, FleetMaxOpenNotional = 5000m, FleetMaxSymbolPositions = 5, FleetMaxDailyLoss = 100m,
        });
        var step = TimeSpan.FromMinutes(5);
        var open = new DateTimeOffset(DateTime.UtcNow.Ticks / step.Ticks * step.Ticks, TimeSpan.Zero) - step;
        IReadOnlyList<MarketCandleData> window = [new(open, open + step, 100m, 100m, 100m, 100m, 1m)];

        var source = new Mock<IMarketDataSource>();
        source.Setup(s => s.GetClosedCandlesAsync(It.IsAny<string>(), It.IsAny<string>(), It.IsAny<int>(), It.IsAny<CancellationToken>()))
            .ReturnsAsync(window);
        var rules = new Mock<IInstrumentRuleProvider>();
        rules.Setup(r => r.GetRulesAsync(It.IsAny<MarketVenue>(), It.IsAny<string>(), It.IsAny<CancellationToken>()))
            .ReturnsAsync(new InstrumentRules(Symbol, "BTC", "USDT", 0.1m, 0.01m, 0.01m, 1000m, 5m, true, true, 1, 2));
        var engine = new Mock<IMlServiceClient>();
        engine.Setup(e => e.EvaluateBotDecisionAsync(It.IsAny<MlBotDecisionRequest>(), It.IsAny<CancellationToken>()))
            .ReturnsAsync(() => new MlBotDecision(
                "r", _advice, MlDirection.Long, new MlTradeLevels(100m, 102m, 99m, 1m, 2, 2, 1), 0.9,
                new MlBarrierProbabilities(0.6, 0.3, 0.1), 0.1, "signal", [], Symbol, "5m", open, null, "m", "v1",
                null, false, "d", "", 1, false));
        var locks = new Mock<IAdvisoryLock>();
        locks.Setup(l => l.TryAcquireAsync(It.IsAny<long>(), It.IsAny<CancellationToken>()))
            .ReturnsAsync(Mock.Of<IAsyncDisposable>());

        var positions = new BotPositionRepo(_db);
        var intents = new OrderIntentRepo(_db);
        var switches = new KillSwitchRepo(_db);
        return new BotTickExecutor(
            new TradingBotRepo(_db), new MarketCandleRepo(_db), new StrategyDecisionRepo(_db),
            new ScannerSignalRepo(_db), new ScannerSignalClaimRepo(_db), Mock.Of<IFleetKnowledgeService>(),
            Mock.Of<IPortfolioBookReader>(r => r.ReadAsync(It.IsAny<CancellationToken>()) == Task.FromResult(_book)),
            intents, new RiskDecisionRepo(_db), new ExchangeOrderRepo(_db), new OrderFillRepo(_db), positions,
            locks.Object, new KillSwitchGuard(switches),
            Mock.Of<IMarketDataSourceResolver>(r => r.Resolve(It.IsAny<MarketVenue>()) == source.Object),
            rules.Object, engine.Object,
            new RiskEngine(positions, intents, switches, new BotRunRepo(_db), limits, NullLogger<RiskEngine>.Instance),
            Mock.Of<IBrokerResolver>(r => r.Resolve(It.IsAny<OperatingMode>(), It.IsAny<MarketVenue>()) == _venue),
            Mock.Of<ICredentialProvider>(), Mock.Of<IBotAuditTrail>(),
            Options.Create(new TradingOptions { MtfContextInterval = "" }), limits, NullLogger<BotTickExecutor>.Instance);
    }

    /// <summary>A hedge-mode venue reduced to what these tests script.</summary>
    private sealed class FakeVenue : IBroker, IProtectiveOrderBroker
    {
        public List<OrderSide> Orders { get; } = [];
        public int BracketsPlaced { get; private set; }
        public bool AcceptsBrackets { get; set; } = true;
        public bool? BracketRests { get; set; } = false;
        public decimal? Live { get; set; } = 0m;
        public decimal FillFraction { get; set; } = 1m;
        public BrokerOutcome NextOutcome { get; set; } = BrokerOutcome.Accepted;
        public string? ReconcileRefusal { get; set; }
        public VenueCloseReport? CloseReport { get; set; }

        private BrokerPlacement _filled = null!;

        public string Name => "fake";
        public bool Supports(OperatingMode mode, MarketVenue venue) => true;

        public Task<BrokerPlacement> PlaceAsync(
            BrokerOrderRequest request, VenueCredentials? credentials = null, CancellationToken cancellationToken = default)
        {
            Orders.Add(request.Side);
            var quantity = request.Quantity * FillFraction;
            _filled = new BrokerPlacement(
                BrokerOutcome.Accepted, FillFraction < 1m ? ExchangeOrderStatus.Expired : ExchangeOrderStatus.Filled,
                $"v{Orders.Count}", quantity, 100m,
                [new BrokerFill($"f{Orders.Count}", 100m, quantity, 0m, "USDT", DateTimeOffset.UtcNow)]);
            if (NextOutcome != BrokerOutcome.Rejected)
                Live = (Live ?? 0m) + (request.Side == OrderSide.Buy ? quantity : -quantity);
            return Task.FromResult(NextOutcome == BrokerOutcome.Accepted
                ? _filled
                : new BrokerPlacement(NextOutcome, ExchangeOrderStatus.Unknown, null, 0m, null, []));
        }

        public Task<BrokerPlacement> ReconcileAsync(
            string symbol, string clientOrderId, VenueCredentials? credentials = null, CancellationToken cancellationToken = default) =>
            Task.FromResult(ReconcileRefusal is null
                ? _filled
                : new BrokerPlacement(BrokerOutcome.Rejected, ExchangeOrderStatus.Rejected, null, 0m, null, [], Detail: ReconcileRefusal));

        public Task<decimal?> GetAvailableBalanceAsync(
            string quoteAsset, VenueCredentials? credentials = null, CancellationToken cancellationToken = default) =>
            Task.FromResult<decimal?>(10_000m);

        public Task<ProtectiveBracket> PlaceBracketAsync(
            ProtectiveBracketRequest request, VenueCredentials? credentials = null, CancellationToken cancellationToken = default)
        {
            BracketRests = AcceptsBrackets;
            BracketsPlaced += AcceptsBrackets ? 1 : 0;
            return Task.FromResult(new ProtectiveBracket(AcceptsBrackets, null, null, "scripted"));
        }

        public Task<VenuePosition?> GetPositionAsync(
            string symbol, TradeDirection direction, VenueCredentials? credentials = null, CancellationToken cancellationToken = default) =>
            Task.FromResult(Live is { } quantity ? new VenuePosition(quantity, 100m) : null);

        public Task<bool?> IsBracketRestingAsync(
            string symbol, Guid positionId, decimal quantity, VenueCredentials? credentials = null, CancellationToken cancellationToken = default) =>
            Task.FromResult(BracketRests);

        public Task<VenueCloseReport?> TryReadCloseAsync(
            string symbol, TradeDirection direction, DateTime openedAtUtc, VenueCredentials? credentials = null, CancellationToken cancellationToken = default) =>
            Task.FromResult(CloseReport);

        public Task CancelBracketAsync(
            string symbol, Guid positionId, VenueCredentials? credentials = null, CancellationToken cancellationToken = default)
        {
            BracketRests = false;
            return Task.CompletedTask;
        }
    }
}
