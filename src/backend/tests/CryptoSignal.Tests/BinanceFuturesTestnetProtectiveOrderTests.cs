using System.Net;
using Xunit;
using CryptoSignal.Api.Application.Options;
using CryptoSignal.Api.Application.Security;
using CryptoSignal.Api.Application.Trading.Brokers;
using CryptoSignal.Api.Application.Trading.Models;
using CryptoSignal.Api.Domain.Enums.Trading;
using Microsoft.Extensions.Logging.Abstractions;
using Microsoft.Extensions.Options;
using Moq;

namespace CryptoSignal.Tests;

/// <summary>
/// The venue-side bracket. Until 2026-11-22 there was none: exits were market orders fired after a
/// candle showed the breach, and the same geometry that simulated at 47% wins realized 18% live.
/// </summary>
public sealed class BinanceFuturesTestnetProtectiveOrderTests
{
    private static readonly VenueCredentials Creds = new("test-api-key", "test-api-secret");

    private static BinanceFuturesTestnetBroker MakeBroker(FakeHttpMessageHandler handler)
    {
        var factory = new Mock<IHttpClientFactory>();
        factory.Setup(f => f.CreateClient(It.IsAny<string>())).Returns(
            new HttpClient(handler) { BaseAddress = new Uri("https://testnet.binancefuture.com") });
        return new BinanceFuturesTestnetBroker(
            factory.Object, Options.Create(new ExchangeOptions()),
            NullLogger<BinanceFuturesTestnetBroker>.Instance);
    }

    [Fact]
    public async Task Places_a_take_profit_and_a_stop_as_close_position_orders()
    {
        var handler = new FakeHttpMessageHandler();
        handler.Respond("/fapi/v1/algoOrder", HttpStatusCode.OK,
            "{\"algoId\":424242,\"clientAlgoId\":\"cstp1\",\"algoStatus\":\"NEW\"}");
        var broker = MakeBroker(handler);

        var bracket = await broker.PlaceBracketAsync(
            new ProtectiveBracketRequest("AKEUSDT", TradeDirection.Short, 0.00272m, 0.00285m),
            Creds, CancellationToken.None);

        Assert.True(bracket.Placed);
        Assert.Equal("424242", bracket.TakeProfitOrderId);
        Assert.Equal("424242", bracket.StopLossOrderId);

        var posts = handler.Requests.Where(r => r.Method == HttpMethod.Post
                                                && r.RequestUri!.AbsolutePath == "/fapi/v1/algoOrder")
            .Select(r => r.RequestUri!.Query)
            .ToList();
        Assert.Equal(2, posts.Count);

        // A short is closed with BUY on the SHORT book, and both legs close the whole position.
        Assert.All(posts, q =>
        {
            Assert.Contains("side=BUY", q, StringComparison.OrdinalIgnoreCase);
            Assert.Contains("algoType=CONDITIONAL", q, StringComparison.OrdinalIgnoreCase);
            Assert.Contains("positionSide=SHORT", q, StringComparison.OrdinalIgnoreCase);
            Assert.Contains("closePosition=true", q, StringComparison.OrdinalIgnoreCase);
            Assert.DoesNotContain("quantity=", q, StringComparison.OrdinalIgnoreCase);
            Assert.DoesNotContain("reduceOnly", q, StringComparison.OrdinalIgnoreCase);
        });
        Assert.Contains(posts, q => q.Contains("type=TAKE_PROFIT_MARKET", StringComparison.OrdinalIgnoreCase)
                                    && q.Contains("triggerPrice=0.00272", StringComparison.OrdinalIgnoreCase));
        Assert.Contains(posts, q => q.Contains("type=STOP_MARKET", StringComparison.OrdinalIgnoreCase)
                                    && q.Contains("triggerPrice=0.00285", StringComparison.OrdinalIgnoreCase));
    }

    [Fact]
    public async Task Quantises_the_levels_onto_the_venue_grid()
    {
        // Live failure on 2026-11-22: AKEUSDT answered -1111 "Precision is over the maximum" because an
        // ATR level can carry ten decimals while the venue's tick has four.
        var handler = new FakeHttpMessageHandler();
        handler.Respond("/fapi/v1/algoOrder", HttpStatusCode.OK, "{\"algoId\":7}");
        var broker = MakeBroker(handler);

        await broker.PlaceBracketAsync(
            new ProtectiveBracketRequest("AKEUSDT", TradeDirection.Short, 0.0027228572m, 0.0028460714m, 0.0001m),
            Creds, CancellationToken.None);

        var queries = handler.Requests
            .Where(r => r.RequestUri!.AbsolutePath == "/fapi/v1/algoOrder")
            .Select(r => r.RequestUri!.Query).ToList();
        Assert.Contains(queries, q => q.Contains("triggerPrice=0.0027", StringComparison.OrdinalIgnoreCase));
        Assert.Contains(queries, q => q.Contains("triggerPrice=0.0028", StringComparison.OrdinalIgnoreCase));
        Assert.All(queries, q => Assert.DoesNotContain("0.0027228572", q, StringComparison.Ordinal));
    }

    [Fact]
    public async Task Reports_a_bracket_that_did_not_fully_place()
    {
        var handler = new FakeHttpMessageHandler();
        handler.Respond("/fapi/v1/algoOrder", HttpStatusCode.BadRequest,
            "{\"code\":-2021,\"msg\":\"Order would immediately trigger.\"}");
        var broker = MakeBroker(handler);

        var bracket = await broker.PlaceBracketAsync(
            new ProtectiveBracketRequest("AKEUSDT", TradeDirection.Long, 100m, 90m),
            Creds, CancellationToken.None);

        Assert.False(bracket.Placed);
        Assert.Contains("FAILED", bracket.Detail, StringComparison.Ordinal);
    }

    [Fact]
    public async Task Reads_the_venue_position_for_the_right_book()
    {
        var handler = new FakeHttpMessageHandler();
        handler.Respond("/fapi/v2/positionRisk", HttpStatusCode.OK,
            "[{\"symbol\":\"AKEUSDT\",\"positionAmt\":\"0\",\"entryPrice\":\"0\",\"positionSide\":\"LONG\"}," +
            "{\"symbol\":\"AKEUSDT\",\"positionAmt\":\"-3565\",\"entryPrice\":\"0.002797\",\"positionSide\":\"SHORT\"}]");
        var broker = MakeBroker(handler);

        var open = await broker.GetPositionAsync("AKEUSDT", TradeDirection.Short, Creds, CancellationToken.None);
        Assert.NotNull(open);
        Assert.Equal(3565m, open!.Quantity);
        Assert.Equal(0.002797m, open.EntryPrice);

        var flat = await broker.GetPositionAsync("AKEUSDT", TradeDirection.Long, Creds, CancellationToken.None);
        Assert.Null(flat);
    }

    [Fact]
    public async Task Reconstructs_the_close_from_the_venues_own_trades()
    {
        var handler = new FakeHttpMessageHandler();
        handler.Respond("/fapi/v1/userTrades", HttpStatusCode.OK,
            "[{\"symbol\":\"AKEUSDT\",\"side\":\"SELL\",\"qty\":\"100\",\"price\":\"0.003000\"," +
            "\"commission\":\"0.0012\",\"realizedPnl\":\"0\",\"time\":1000}," +
            "{\"symbol\":\"AKEUSDT\",\"side\":\"BUY\",\"qty\":\"100\",\"price\":\"0.002970\"," +
            "\"commission\":\"0.0012\",\"realizedPnl\":\"3.0\",\"time\":2000}]");
        var broker = MakeBroker(handler);

        var report = await broker.TryReadCloseAsync(
            "AKEUSDT", TradeDirection.Short, new DateTime(1970, 1, 1, 0, 16, 40, DateTimeKind.Utc),
            Creds, CancellationToken.None);

        Assert.NotNull(report);
        Assert.Equal(0.00297m, report!.ExitPrice);
        Assert.Equal(3.0m, report.RealizedPnl);
        Assert.Equal(0.0024m, report.Fees);
        Assert.Equal(DateTimeOffset.FromUnixTimeMilliseconds(2000).UtcDateTime, report.ClosedAtUtc);
    }

    [Fact]
    public async Task Returns_null_when_the_position_was_never_closed()
    {
        var handler = new FakeHttpMessageHandler();
        handler.Respond("/fapi/v1/userTrades", HttpStatusCode.OK,
            "[{\"symbol\":\"AKEUSDT\",\"side\":\"SELL\",\"qty\":\"100\",\"price\":\"0.003000\"," +
            "\"commission\":\"0.0012\",\"realizedPnl\":\"0\",\"time\":1000}]");
        var broker = MakeBroker(handler);

        var report = await broker.TryReadCloseAsync(
            "AKEUSDT", TradeDirection.Short, DateTime.UtcNow.AddMinutes(-5), Creds, CancellationToken.None);

        Assert.Null(report);
    }
}
