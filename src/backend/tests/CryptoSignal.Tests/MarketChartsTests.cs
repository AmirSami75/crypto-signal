using CryptoSignal.Api.API.Controllers.v1.Trading;
using CryptoSignal.Api.Application.Trading.Abstractions;
using CryptoSignal.Api.Application.Trading.Models;
using CryptoSignal.Api.Domain.Enums.Trading;
using Moq;
using Xunit;

namespace CryptoSignal.Tests;

public sealed class MarketChartsTests
{
    [Theory]
    [InlineData(false, 5, new[] { 1, 2 })]
    [InlineData(true, 5, new[] { 1, 2, 3 })]
    [InlineData(true, 0, new[] { 1, 2 })] // closed between the two reads: already in the window
    public async Task The_moving_candle_is_added_once_and_only_when_asked_for(bool forming, int minutesAfter, int[] closes)
    {
        var start = DateTimeOffset.UtcNow.AddMinutes(-20);
        MarketCandleData Candle(int minutes, decimal close) =>
            new(start.AddMinutes(minutes), start.AddMinutes(minutes + 5), close, close, close, close, close * 10);
        var source = new Mock<IMarketDataSource>();
        source.Setup(s => s.GetClosedCandlesAsync("AUSDT", "5m", 96, It.IsAny<CancellationToken>()))
            .ReturnsAsync([Candle(0, 1m), Candle(5, 2m)]);
        source.Setup(s => s.GetFormingCandleAsync("AUSDT", "5m", It.IsAny<CancellationToken>()))
            .ReturnsAsync(Candle(5 + minutesAfter, 3m));
        var charts = new MarketChartsController(
            Mock.Of<IMarketDataSourceResolver>(r => r.Resolve(MarketVenue.BinanceFuturesTestnet) == source.Object));

        var answer = await charts.GetCandles(
            CancellationToken.None, "BinanceFuturesTestnet", "AUSDT", "5m", forming: forming);

        Assert.Equal(closes.Select(c => (decimal)c), answer.Data!.Select(c => c.Close));
        Assert.All(answer.Data!, c => Assert.Equal(c.Close * 10, c.Volume));
    }
}
