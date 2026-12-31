using CryptoSignal.Api.Application.Trading.Execution;
using CryptoSignal.Api.Application.Trading.Portfolio;
using CryptoSignal.Api.Domain.Enums.Trading;
using CryptoSignal.Api.Domain.Models.Trading;
using Microsoft.Extensions.Options;
using Xunit;

namespace CryptoSignal.Tests;

/// <summary>Portfolio bots through the same executor, risk engine and scripted venue (price 100, budget 100).</summary>
public sealed partial class ExecutionSafetyTests
{
    private (PortfolioBook? Book, string? Problem) _book = (null, "no book");

    private static PortfolioBook Book(params (string Symbol, decimal Weight)[] targets) => new(
        "blend40-v1", "2026-12-29", DateTimeOffset.UtcNow.AddMinutes(-10), DateTimeOffset.UtcNow.AddHours(20),
        40, 0.8m, 1m, 0.5m, 0.4m,
        [.. targets.Select(t => new PortfolioTarget(t.Symbol, t.Symbol, t.Weight, 100m, null, null, null))],
        new PortfolioFundamentals(new PortfolioMarket(null, null, null), [], [], []));

    private void FollowBook(params (string Symbol, decimal Weight)[] targets)
    {
        _bot.Kind = BotKind.Portfolio;
        _bot.Symbol = "*";
        _bot.AllowShort = true;
        _book = (Book(targets), null);
        _db.SaveChanges();
    }

    [Fact]
    public async Task A_portfolio_bot_opens_at_the_books_weight_with_disaster_levels()
    {
        FollowBook((Symbol, 0.05m)); // of a capital of 40 x 100

        Assert.Equal(TickResult.Traded, (await Tick()).Result);

        Assert.Equal([OrderSide.Buy], _venue.Orders);
        Assert.Equal(2m, Position().Quantity);
        Assert.Equal(20m, Position().StopLossPrice);
        Assert.Equal(300m, Position().TakeProfitPrice);
        Assert.Equal(1, _venue.BracketsPlaced);
    }

    [Theory]
    [InlineData("OTHERUSDT", 0.05, PositionCloseReason.Rebalanced)] // dropped by the book
    [InlineData(Symbol, -0.05, PositionCloseReason.DirectionReversed)]
    [InlineData(Symbol, 0.06, PositionCloseReason.Rebalanced)] // holds 1, wants 2.4
    public async Task A_position_the_book_no_longer_wants_is_closed(string symbol, double weight, PositionCloseReason reason)
    {
        FollowBook((symbol, (decimal)weight));
        HoldPosition();

        await Tick();

        Assert.Equal([OrderSide.Sell], _venue.Orders);
        Assert.Equal(reason, Position().CloseReason);
        Assert.False(_venue.BracketRests);
    }

    [Fact]
    public async Task A_position_near_its_size_or_opened_under_this_book_is_kept()
    {
        FollowBook((Symbol, 0.03m)); // holds 1 of a wanted 1.2
        HoldPosition();
        await Tick();

        _book = (Book((Symbol, 0.2m)) with { GeneratedAt = DateTimeOffset.UtcNow.AddHours(-1) }, null);
        await Tick();

        Assert.Empty(_venue.Orders);
        Assert.Equal(PositionStatus.Open, Position().Status);
    }

    [Fact]
    public async Task Without_a_current_book_nothing_is_opened_or_closed()
    {
        FollowBook((Symbol, 0.05m));
        _book = (_book.Book! with { ValidUntil = DateTimeOffset.UtcNow.AddMinutes(-1) }, null);
        await Tick();
        HoldPosition();
        _book = (null, "unreadable");
        await Tick();

        Assert.Empty(_venue.Orders);
    }

    [Fact]
    public async Task A_coin_that_ended_on_its_stop_is_not_bought_back_the_same_week()
    {
        FollowBook((Symbol, 0.05m));
        AddClosed(-10m, daysAgo: 6);
        await _db.SaveChangesAsync();
        _db.Set<BotPosition>().Single().CloseReason = PositionCloseReason.StopLossTouched;
        await _db.SaveChangesAsync();

        Assert.Equal(TickResult.Hold, (await Tick()).Result);
        Assert.Empty(_venue.Orders);
    }

    [Fact]
    public void Idle_bots_pair_with_free_coins_and_a_filled_pair_moves_nobody_else()
    {
        var idle = Enumerable.Range(0, 40).Select(_ => Guid.NewGuid()).Order().ToList();
        var coins = Enumerable.Range(1, 60).Select(i => new PortfolioTarget($"C{i}", "", 0.001m * i * (i % 2 == 0 ? 1 : -1), 1m, null, null, null)).ToList();

        var before = Enumerable.Range(0, 40).Select(i => PortfolioSlot.Pick(idle[i], idle, coins)!.Symbol).ToList();
        Assert.Equal("C60", before[0]);
        Assert.Equal(40, before.Distinct().Count());

        var gone = idle[5];
        var later = idle[9];
        idle.Remove(gone);
        coins.RemoveAll(c => c.Symbol == before[5]);
        Assert.Equal(before[9], PortfolioSlot.Pick(later, idle, coins)!.Symbol);
        Assert.Null(PortfolioSlot.Pick(gone, idle, coins));
    }

    [Theory]
    [InlineData("\"weight\":0.05", "\"weight\":0.5", false)] // half the capital in one coin
    [InlineData("\"price\":10", "\"price\":0", false)]
    [InlineData("\"slots\":40", "\"slots\":40", true)]
    public async Task A_book_is_read_only_when_its_numbers_are_sane(string from, string to, bool usable)
    {
        const string json = """
            {"rule":"blend40-v1","day":"2026-12-29","generatedAt":"2026-12-30T00:12:00+00:00","validUntil":"2026-12-31T06:00:00+00:00",
             "slots":40,"longStop":0.8,"shortStop":1.0,"resizeBand":0.5,"gross":0.4,"shadow":null,
             "targets":[{"symbol":"BTCUSDT","coin":"BTC","weight":0.05,"price":10,"dailyVolatility":0.04,"momentum28d":0.1,"trendShare":null}],
             "fundamentals":{"market":{"btcChange60d":-0.1},"coins":[{"coin":"BTC","activeAddresses":1}],"sources":[],"unavailable":[]}}
            """;
        var path = Path.GetTempFileName();
        try
        {
            await File.WriteAllTextAsync(path, json.Replace(from, to));
            var (book, problem) = await new PortfolioBookReader(
                Options.Create(new TradingOptions { PortfolioBookPath = path })).ReadAsync(CancellationToken.None);
            Assert.Equal(usable, book is not null);
            Assert.Equal(usable, problem is null);
        }
        finally
        {
            File.Delete(path);
        }
    }
}
