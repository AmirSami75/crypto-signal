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
    private static readonly Guid PositionId = Guid.Parse("01a2b784-0693-7002-99fd-d0eaeddfa7d7");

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
    public async Task Places_a_take_profit_and_a_stop_as_quantity_scoped_hedge_mode_orders()
    {
        var handler = new FakeHttpMessageHandler();
        handler.Respond("/fapi/v1/algoOrder", HttpStatusCode.OK,
            "{\"algoId\":424242,\"clientAlgoId\":\"cstp1\",\"algoStatus\":\"NEW\"}");
        var broker = MakeBroker(handler);

        var bracket = await broker.PlaceBracketAsync(
            new ProtectiveBracketRequest(
                "AKEUSDT", TradeDirection.Short, 0.00272m, 0.00285m, 0m, 3565m, PositionId),
            Creds, CancellationToken.None);

        Assert.True(bracket.Placed);
        Assert.Equal("424242", bracket.TakeProfitOrderId);
        Assert.Equal("424242", bracket.StopLossOrderId);

        var posts = handler.Requests.Where(r => r.Method == HttpMethod.Post
                                                && r.RequestUri!.AbsolutePath == "/fapi/v1/algoOrder")
            .Select(r => r.RequestUri!.Query)
            .ToList();
        Assert.Equal(2, posts.Count);

        // A short is closed with BUY on the SHORT book, and each leg is scoped to this position's own
        // quantity — never closePosition=true, which would flatten every co-located bot's position on the
        // shared exchange connection, and never reduceOnly, which the venue refuses in Hedge Mode.
        Assert.All(posts, q =>
        {
            Assert.Contains("side=BUY", q, StringComparison.OrdinalIgnoreCase);
            Assert.Contains("algoType=CONDITIONAL", q, StringComparison.OrdinalIgnoreCase);
            Assert.Contains("positionSide=SHORT", q, StringComparison.OrdinalIgnoreCase);
            Assert.Contains("quantity=3565", q, StringComparison.OrdinalIgnoreCase);
            Assert.DoesNotContain("reduceOnly", q, StringComparison.OrdinalIgnoreCase);
            Assert.DoesNotContain("closePosition", q, StringComparison.OrdinalIgnoreCase);
        });
        Assert.Contains(posts, q => q.Contains("type=TAKE_PROFIT_MARKET", StringComparison.OrdinalIgnoreCase)
                                    && q.Contains("triggerPrice=0.00272", StringComparison.OrdinalIgnoreCase)
                                    && q.Contains(
                                        $"clientAlgoId={ProtectiveBracketIds.TakeProfitClientId(PositionId)}",
                                        StringComparison.OrdinalIgnoreCase));
        Assert.Contains(posts, q => q.Contains("type=STOP_MARKET", StringComparison.OrdinalIgnoreCase)
                                    && q.Contains("triggerPrice=0.00285", StringComparison.OrdinalIgnoreCase)
                                    && q.Contains(
                                        $"clientAlgoId={ProtectiveBracketIds.StopLossClientId(PositionId)}",
                                        StringComparison.OrdinalIgnoreCase));
    }

    [Fact]
    public async Task Refuses_a_bracket_without_a_quantity_or_owner_instead_of_falling_back_to_close_position()
    {
        var handler = new FakeHttpMessageHandler();
        var broker = MakeBroker(handler);

        var noQuantity = await broker.PlaceBracketAsync(
            new ProtectiveBracketRequest("AKEUSDT", TradeDirection.Short, 0.00272m, 0.00285m, 0m, 0m, PositionId),
            Creds, CancellationToken.None);
        var noOwner = await broker.PlaceBracketAsync(
            new ProtectiveBracketRequest("AKEUSDT", TradeDirection.Short, 0.00272m, 0.00285m, 0m, 100m, Guid.Empty),
            Creds, CancellationToken.None);

        Assert.False(noQuantity.Placed);
        Assert.Contains("quantity", noQuantity.Detail, StringComparison.OrdinalIgnoreCase);
        Assert.False(noOwner.Placed);
        Assert.Contains("position id", noOwner.Detail, StringComparison.OrdinalIgnoreCase);
        Assert.DoesNotContain(handler.Requests, r => r.RequestUri!.AbsolutePath == "/fapi/v1/algoOrder");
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
            new ProtectiveBracketRequest(
                "AKEUSDT", TradeDirection.Short, 0.0027228572m, 0.0028460714m, 0.0001m, 3565m, PositionId),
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
            new ProtectiveBracketRequest("AKEUSDT", TradeDirection.Long, 100m, 90m, 0m, 100m, PositionId),
            Creds, CancellationToken.None);

        Assert.False(bracket.Placed);
        Assert.Contains("FAILED", bracket.Detail, StringComparison.Ordinal);
    }

    [Fact]
    public async Task Cancels_the_sibling_leg_when_only_one_leg_was_accepted()
    {
        var handler = new FakeHttpMessageHandler();
        handler.RespondSequence(
            "POST", "/fapi/v1/algoOrder",
            (HttpStatusCode.OK, "{\"algoId\":111}"),
            (HttpStatusCode.BadRequest, "{\"code\":-2021,\"msg\":\"Order would immediately trigger.\"}"));
        handler.Respond("DELETE", "/fapi/v1/algoOrder", HttpStatusCode.OK, "{\"algoId\":111}");
        var broker = MakeBroker(handler);

        var bracket = await broker.PlaceBracketAsync(
            new ProtectiveBracketRequest("AKEUSDT", TradeDirection.Long, 100m, 90m, 0m, 100m, PositionId),
            Creds, CancellationToken.None);

        Assert.False(bracket.Placed);
        Assert.Null(bracket.TakeProfitOrderId);
        Assert.Null(bracket.StopLossOrderId);
        var deletes = handler.Requests
            .Where(r => r.Method == HttpMethod.Delete && r.RequestUri!.AbsolutePath == "/fapi/v1/algoOrder")
            .Select(r => r.RequestUri!.Query)
            .ToList();
        Assert.Single(deletes);
        Assert.Contains("algoId=111", deletes[0], StringComparison.OrdinalIgnoreCase);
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
        Assert.Equal(0m, flat!.Quantity);

        // "Could not read" must stay distinguishable from "flat": only flat may settle the book.
        handler.Respond("/fapi/v2/positionRisk", HttpStatusCode.TooManyRequests, "{}");
        Assert.Null(await broker.GetPositionAsync("AKEUSDT", TradeDirection.Long, Creds, CancellationToken.None));
    }

    [Fact]
    public async Task A_long_stop_is_never_widened_by_the_grid()
    {
        var handler = new FakeHttpMessageHandler();
        handler.Respond("/fapi/v1/algoOrder", HttpStatusCode.OK, "{\"algoId\":7}");

        await MakeBroker(handler).PlaceBracketAsync(
            new ProtectiveBracketRequest("AKEUSDT", TradeDirection.Long, 110.07m, 95.03m, 0.1m, 1m, PositionId),
            Creds, CancellationToken.None);

        Assert.Contains(handler.Requests, r => r.RequestUri!.Query.Contains("triggerPrice=95.1&"));
    }

    [Theory]
    [InlineData("3565", true)]
    [InlineData("5000", false)] // sized for a position that has since been part-closed
    [InlineData(null, false)]
    public async Task A_bracket_rests_only_when_both_legs_match_the_position(string? stopQuantity, bool expected)
    {
        var handler = new FakeHttpMessageHandler();
        var stop = stopQuantity is null ? "" :
            $",{{\"algoId\":2,\"clientAlgoId\":\"{ProtectiveBracketIds.StopLossClientId(PositionId)}\",\"quantity\":\"{stopQuantity}\"}}";
        handler.Respond("/fapi/v1/openAlgoOrders", HttpStatusCode.OK,
            $"[{{\"algoId\":1,\"clientAlgoId\":\"{ProtectiveBracketIds.TakeProfitClientId(PositionId)}\",\"quantity\":\"3565\"}}{stop}]");
        var broker = MakeBroker(handler);

        Assert.Equal(expected, await broker.IsBracketRestingAsync("AKEUSDT", PositionId, 3565m, Creds));

        handler.Respond("/fapi/v1/openAlgoOrders", HttpStatusCode.ServiceUnavailable, "");
        Assert.Null(await broker.IsBracketRestingAsync("AKEUSDT", PositionId, 3565m, Creds));
    }

    [Fact]
    public async Task Cancels_only_this_positions_algo_orders_by_id()
    {
        // Another bot's bracket is resting on the same symbol. A timeout close on this position must
        // delete its own two legs and leave the other bot's leg alone.
        var handler = new FakeHttpMessageHandler();
        var otherPositionId = Guid.Parse("01a2b784-aaaa-7002-99fd-d0eaeddfa7d7");
        handler.Respond("GET", "/fapi/v1/openAlgoOrders", HttpStatusCode.OK,
            "[" +
            $"{{\"algoId\":111,\"clientAlgoId\":\"{ProtectiveBracketIds.TakeProfitClientId(PositionId)}\"}}," +
            $"{{\"algoId\":222,\"clientAlgoId\":\"{ProtectiveBracketIds.StopLossClientId(otherPositionId)}\"}}," +
            $"{{\"algoId\":112,\"clientAlgoId\":\"{ProtectiveBracketIds.StopLossClientId(PositionId)}\"}}" +
            "]");
        handler.Respond("DELETE", "/fapi/v1/algoOrder", HttpStatusCode.OK, "{}");
        var broker = MakeBroker(handler);

        await broker.CancelBracketAsync("AKEUSDT", PositionId, Creds, CancellationToken.None);

        var deletes = handler.Requests
            .Where(r => r.Method == HttpMethod.Delete && r.RequestUri!.AbsolutePath == "/fapi/v1/algoOrder")
            .Select(r => r.RequestUri!.Query)
            .ToList();
        Assert.Equal(2, deletes.Count);
        Assert.Contains(deletes, q => q.Contains("algoId=111", StringComparison.OrdinalIgnoreCase));
        Assert.Contains(deletes, q => q.Contains("algoId=112", StringComparison.OrdinalIgnoreCase));
        Assert.DoesNotContain(deletes, q => q.Contains("algoId=222", StringComparison.OrdinalIgnoreCase));
    }

    [Fact]
    public async Task Cancel_by_id_is_idempotent_when_the_legs_are_already_gone()
    {
        var handler = new FakeHttpMessageHandler();
        handler.RespondSequence(
            "GET", "/fapi/v1/openAlgoOrders",
            (HttpStatusCode.OK,
                $"[{{\"algoId\":111,\"clientAlgoId\":\"{ProtectiveBracketIds.TakeProfitClientId(PositionId)}\"}}]"),
            (HttpStatusCode.OK, "[]"));
        handler.Respond("DELETE", "/fapi/v1/algoOrder", HttpStatusCode.OK, "{}");
        var broker = MakeBroker(handler);

        await broker.CancelBracketAsync("AKEUSDT", PositionId, Creds, CancellationToken.None);
        await broker.CancelBracketAsync("AKEUSDT", PositionId, Creds, CancellationToken.None);

        var deletes = handler.Requests
            .Where(r => r.Method == HttpMethod.Delete && r.RequestUri!.AbsolutePath == "/fapi/v1/algoOrder")
            .ToList();
        Assert.Single(deletes);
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
        Assert.Equal(100m, report.ClosedQuantity);
        Assert.Equal(0.0012m, report.ClosingFees);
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
