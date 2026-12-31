using System.Text.Json;
using CryptoSignal.Api.Application.Markers;
using CryptoSignal.Api.Application.Trading.Execution;
using Microsoft.Extensions.Options;

namespace CryptoSignal.Api.Application.Trading.Portfolio;

/// <summary>One coin the book wants. The weight is a signed share of the portfolio's capital.</summary>
public sealed record PortfolioTarget(
    string Symbol, string Coin, decimal Weight, decimal Price,
    decimal? DailyVolatility, decimal? Momentum28d, decimal? TrendShare);

/// <summary>The day's book as the ML side's portfolio worker wrote it (crypto_signal/portfolio/worker.py).</summary>
public sealed record PortfolioBook(
    string Rule, string Day, DateTimeOffset GeneratedAt, DateTimeOffset ValidUntil,
    int Slots, decimal LongStop, decimal ShortStop, decimal ResizeBand, decimal Gross,
    IReadOnlyList<PortfolioTarget> Targets, PortfolioFundamentals Fundamentals);

/// <summary>Fundamental and on-chain context. Shown to people; no order depends on it.</summary>
public sealed record PortfolioFundamentals(
    PortfolioMarket Market, IReadOnlyList<CoinFundamentals> Coins, IReadOnlyList<PortfolioSource> Sources,
    IReadOnlyList<string> Unavailable);

public sealed record PortfolioMarket(decimal? BtcChange60d, decimal? StablecoinUsd, decimal? StablecoinGrowth30d);

public sealed record CoinFundamentals(
    string Coin, decimal? Fees30d, decimal? FeeGrowth, decimal? ActiveAddresses, decimal? AddressGrowth, decimal? MarketCap);

public sealed record PortfolioSource(string Name, string Url, string Gives, string License);

public interface IPortfolioBookReader
{
    /// <summary>The newest book, or why there is none that can be believed. Freshness is the caller's to check.</summary>
    Task<(PortfolioBook? Book, string? Problem)> ReadAsync(CancellationToken cancellationToken);
}

public sealed class PortfolioBookReader(IOptions<TradingOptions> options) : IPortfolioBookReader, ISingletonSvcMarker
{
    private static readonly JsonSerializerOptions Json = new(JsonSerializerDefaults.Web);

    public async Task<(PortfolioBook? Book, string? Problem)> ReadAsync(CancellationToken cancellationToken)
    {
        if (string.IsNullOrWhiteSpace(options.Value.PortfolioBookPath))
            return (null, "Trading:PortfolioBookPath is not configured");

        try
        {
            await using var file = File.OpenRead(options.Value.PortfolioBookPath);
            var book = await JsonSerializer.DeserializeAsync<PortfolioBook>(file, Json, cancellationToken);
            return IsSane(book) ? (book, null) : (null, "the portfolio book holds values outside its own rules");
        }
        catch (Exception exception) when (exception is IOException or UnauthorizedAccessException or JsonException)
        {
            return (null, $"the portfolio book could not be read: {exception.Message}");
        }
    }

    // The file sizes real orders, so nothing in it is taken on trust: E23's largest weight ever was 8.4%.
    private static bool IsSane(PortfolioBook? book) =>
        book is
        {
            Rule.Length: > 0, Slots: > 0 and <= 200, Targets.Count: > 0,
            LongStop: > 0m and < 1m, ShortStop: > 0m and <= 2m, ResizeBand: > 0m,
        }
        && book.Targets.All(t => t is { Symbol.Length: > 0, Price: > 0m } && Math.Abs(t.Weight) is > 0m and <= 0.15m)
        && book.Targets.Sum(t => Math.Abs(t.Weight)) <= 2m
        && book.Targets.DistinctBy(t => t.Symbol).Count() == book.Targets.Count;
}
