using System.Net.Http.Json;
using System.Text.Json;
using CryptoSignal.Api.Application.Markers;

namespace CryptoSignal.Api.Application.Trading.MarketData;

public interface IVenuePriceBoard
{
    /// <summary>The futures testnet's last prices and when they were read; empty until the first success.</summary>
    Task<(IReadOnlyDictionary<string, decimal> Prices, DateTimeOffset ReadAt)> GetAsync(CancellationToken cancellationToken);
}

/// <summary>
/// Every last price in one cheap call (weight 2), shared by all open dashboards. A failed read keeps the old
/// prices with their old time, so the caller can say that they are old.
/// </summary>
public sealed class VenuePriceBoard(IHttpClientFactory httpClientFactory, ILogger<VenuePriceBoard> logger)
    : IVenuePriceBoard, ISingletonSvcMarker, IDisposable
{
    private static readonly TimeSpan KeepFor = TimeSpan.FromSeconds(3);

    private readonly SemaphoreSlim gate = new(1, 1);
    private (IReadOnlyDictionary<string, decimal> Prices, DateTimeOffset ReadAt) board =
        (new Dictionary<string, decimal>(), DateTimeOffset.MinValue);
    private DateTimeOffset askedAt = DateTimeOffset.MinValue;

    public async Task<(IReadOnlyDictionary<string, decimal> Prices, DateTimeOffset ReadAt)> GetAsync(
        CancellationToken cancellationToken)
    {
        await gate.WaitAsync(cancellationToken);
        try
        {
            if (DateTimeOffset.UtcNow - askedAt < KeepFor)
                return board;

            var client = httpClientFactory.CreateClient(TradingHttpClients.BinanceFuturesTestnet);
            using var document = await client.GetFromJsonAsync<JsonDocument>("/fapi/v1/ticker/price", cancellationToken)
                                 ?? throw new InvalidDataException("the venue returned an empty price list");
            var prices = document.RootElement.EnumerateArray().ToDictionary(
                entry => entry.GetProperty("symbol").GetString()!,
                entry => BinanceJson.Decimal(entry.GetProperty("price"), "price"),
                StringComparer.OrdinalIgnoreCase);
            board = (prices, DateTimeOffset.UtcNow);
        }
        catch (Exception exception) when (!cancellationToken.IsCancellationRequested)
        {
            logger.LogWarning(exception, "Live prices could not be read; keeping those of {ReadAt:O}", board.ReadAt);
        }
        finally
        {
            askedAt = DateTimeOffset.UtcNow;
            gate.Release();
        }

        return board;
    }

    public void Dispose() => gate.Dispose();
}
