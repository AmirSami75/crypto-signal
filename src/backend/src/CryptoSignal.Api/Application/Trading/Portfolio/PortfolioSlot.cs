using CryptoSignal.Api.Domain.Enums.Trading;
using CryptoSignal.Api.Domain.Models.Trading;

namespace CryptoSignal.Api.Application.Trading.Portfolio;

/// <summary>
/// What one portfolio bot does with the book: it holds one coin at the book's size for as long as the book
/// wants it. The same rules as <c>slots</c> in the E23 experiment, which is what was measured.
/// </summary>
public static class PortfolioSlot
{
    public const string TargetGone = "target_gone";
    public const string Reversed = "direction_reversed";
    public const string Resized = "resized";

    /// <summary>A venue price this far from the real market's last close is not a price to trade at.</summary>
    public const decimal MaxPriceGap = 0.35m;

    /// <summary>A coin whose position ended on its bracket is left alone this long, one ranking period.</summary>
    public static readonly TimeSpan BarredFor = TimeSpan.FromDays(7);

    public static TradeDirection Side(PortfolioTarget target) =>
        target.Weight > 0m ? TradeDirection.Long : TradeDirection.Short;

    /// <summary>
    /// The coin's size in quote currency. A bot's per-trade budget is its equal share of the capital, so the
    /// capital is the budget times the number of slots; the bot's own order limit still caps the result.
    /// </summary>
    public static decimal Notional(TradingBot bot, PortfolioBook book, PortfolioTarget target) =>
        // 1% under the limit leaves room for the fee and slippage the risk engine adds to the estimate.
        Math.Min(Math.Abs(target.Weight) * book.Slots * bot.QuoteNotionalPerTrade, bot.MaxOrderNotional * 0.99m);

    /// <summary>Why the position should be closed now, or null to keep it. A resize closes and reopens.</summary>
    public static string? ExitReason(TradingBot bot, BotPosition position, PortfolioBook book)
    {
        // Opened under this very book: already sized by it. This also caps the churn at one resize a day.
        if (position.OpenedAt >= book.GeneratedAt.UtcDateTime)
            return null;

        var target = book.Targets.FirstOrDefault(t => SameSymbol(t.Symbol, position.Symbol));
        if (target is null)
            return TargetGone;
        if (Side(target) != position.Direction)
            return Reversed;

        var wanted = Notional(bot, book, target);
        return Math.Abs(position.Quantity * target.Price - wanted) > book.ResizeBand * wanted ? Resized : null;
    }

    /// <summary>
    /// The coin for this bot: idle bots in a fixed order take free coins in order of weight, so bots ticking in
    /// parallel pick different coins, and a pair that has been filled moves everyone else's pairing nowhere.
    /// </summary>
    public static PortfolioTarget? Pick(Guid botId, IEnumerable<Guid> idleBots, IEnumerable<PortfolioTarget> freeCoins)
    {
        var place = idleBots.Order().ToList().IndexOf(botId);
        return place < 0
            ? null
            : freeCoins.OrderByDescending(t => Math.Abs(t.Weight)).ThenBy(t => t.Symbol, StringComparer.Ordinal)
                .ElementAtOrDefault(place);
    }

    /// <summary>
    /// Disaster levels only: the daily resize is what trims a position. The venue wants both legs, so the
    /// take-profit rests where no ordinary week reaches it.
    /// </summary>
    public static (decimal TakeProfit, decimal StopLoss) Levels(PortfolioBook book, TradeDirection side, decimal entry) =>
        side == TradeDirection.Long
            ? (entry * 3m, entry * (1m - book.LongStop))
            : (entry * 0.1m, entry * (1m + book.ShortStop));

    public static bool SameSymbol(string left, string right) =>
        string.Equals(left, right, StringComparison.OrdinalIgnoreCase);
}
