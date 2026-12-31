using System.Net;
using Xunit;
using CryptoSignal.Api.Application.Options;
using CryptoSignal.Api.Application.Security;
using CryptoSignal.Api.Application.Trading.Brokers;
using Microsoft.Extensions.Logging.Abstractions;
using Microsoft.Extensions.Options;
using Moq;

namespace CryptoSignal.Tests;

/// <summary>
/// The commission the venue charged. A Binance futures placement answers with a synchronous RESULT that
/// carries price and quantity but no commission, so a fill booked from placement alone lands at
/// <c>Fee = 0</c> and every close settles gross — 0.11 USDT of recorded fees across 50 trades, against
/// roughly 0.45 actually charged. The number lives in the trade history and is one read away.
/// </summary>
public sealed class BinanceFuturesTestnetCommissionTests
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
    public async Task Sums_the_commission_of_every_print_on_the_order()
    {
        var handler = new FakeHttpMessageHandler();
        handler.Respond("/fapi/v1/userTrades", HttpStatusCode.OK,
            "[{\"orderId\":77,\"side\":\"BUY\",\"price\":\"0.0213400\",\"qty\":\"468\"," +
            "\"commission\":\"0.00499212\",\"commissionAsset\":\"USDT\",\"realizedPnl\":\"0\",\"time\":1764000000000}," +
            "{\"orderId\":77,\"side\":\"BUY\",\"price\":\"0.0213500\",\"qty\":\"100\"," +
            "\"commission\":\"0.00106750\",\"commissionAsset\":\"USDT\",\"realizedPnl\":\"0\",\"time\":1764000001000}]");
        var broker = MakeBroker(handler);

        var commission = await broker.TryReadCommissionAsync("bmtusdt", "77", Creds, CancellationToken.None);

        Assert.NotNull(commission);
        Assert.Equal(0.00605962m, commission!.Value, 8);

        var sent = handler.Requests.Single();
        Assert.Equal("/fapi/v1/userTrades", sent.RequestUri!.AbsolutePath);
        Assert.Contains("symbol=BMTUSDT", sent.RequestUri!.Query, StringComparison.Ordinal);
        Assert.Contains("orderId=77", sent.RequestUri!.Query, StringComparison.Ordinal);
    }

    [Fact]
    public async Task Reads_a_refund_as_a_positive_charge()
    {
        var handler = new FakeHttpMessageHandler();
        handler.Respond("/fapi/v1/userTrades", HttpStatusCode.OK,
            "[{\"orderId\":9,\"commission\":\"-0.00250000\",\"commissionAsset\":\"USDT\"}]");

        var commission = await MakeBroker(handler)
            .TryReadCommissionAsync("BTCUSDT", "9", Creds, CancellationToken.None);

        Assert.Equal(0.0025m, commission);
    }

    [Fact]
    public async Task Returns_null_rather_than_zero_when_the_venue_refuses()
    {
        var handler = new FakeHttpMessageHandler();
        handler.Respond("/fapi/v1/userTrades", HttpStatusCode.Unauthorized, "{\"code\":-2015,\"msg\":\"bad key\"}");

        var commission = await MakeBroker(handler)
            .TryReadCommissionAsync("BTCUSDT", "9", Creds, CancellationToken.None);

        Assert.Null(commission);
    }

    [Fact]
    public async Task Returns_null_when_no_trade_row_has_landed_yet()
    {
        // A market order can be ACKed before its trade row is queryable; an empty body is "unknown", and
        // treating it as zero is exactly the gross-PnL defect this reader exists to close.
        var handler = new FakeHttpMessageHandler();
        handler.Respond("/fapi/v1/userTrades", HttpStatusCode.OK, "[]");

        var commission = await MakeBroker(handler)
            .TryReadCommissionAsync("BTCUSDT", "9", Creds, CancellationToken.None);

        Assert.Null(commission);
    }

    [Fact]
    public async Task Sends_nothing_when_the_order_has_no_venue_id()
    {
        var handler = new FakeHttpMessageHandler();

        var commission = await MakeBroker(handler)
            .TryReadCommissionAsync("BTCUSDT", "  ", Creds, CancellationToken.None);

        Assert.Null(commission);
        Assert.Empty(handler.Requests);
    }
}
