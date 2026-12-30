using CryptoSignal.Api.Domain.Enums.Trading;
using CryptoSignal.Api.Domain.Models.Trading;

namespace CryptoSignal.Api.Application.Trading.Execution;

/// <summary>
/// One-position-per-(exchange connection, symbol) rule for entries.
/// </summary>
/// <remarks>
/// <para>
/// Several fleet bots can share one exchange connection, and a venue position is account-and-symbol
/// scoped, not bot scoped. When seven bots opened BIGTIMEUSDT on the same shared connection on
/// 2026-12-27 the venue held one net position and one bracket flattened all of them. Quantity-scoped
/// brackets bound each exit to its own size; this guard stops the stack from forming in the first place
/// by refusing a new entry while another bot already holds that symbol on the same connection.
/// </para>
/// <para>
/// Pure on purpose: the executor supplies the open positions it read from the database, so the rule can
/// be unit-tested without a host or DbContext.
/// </para>
/// </remarks>
public static class ConnectionSymbolGuard
{
    /// <summary>
    /// Whether two bots trade through the same venue account/connection.
    /// </summary>
    /// <remarks>
    /// A pinned equality is exact. When both bots are unpinned they fall through to the same shared
    /// venue credentials for the same operating mode, so they are treated as co-located; one pinned and
    /// one unpinned are conservatively treated as separate because the pinned connection is explicit.
    /// </remarks>
    public static bool SharesExchangeConnection(TradingBot left, TradingBot right)
    {
        if (left.Venue != right.Venue || left.OperatingMode != right.OperatingMode)
            return false;

        if (left.ExchangeConnectionId is { } leftConnection || right.ExchangeConnectionId is { } rightConnection)
            return left.ExchangeConnectionId is { } l && right.ExchangeConnectionId is { } r && l == r;

        return true;
    }

    /// <summary>
    /// Returns a human-readable refusal when another open position already holds
    /// <paramref name="symbol"/> on <paramref name="bot"/>'s exchange connection; null when entry is
    /// allowed. Any side counts: a long and a short on one shared venue book are still one symbol held.
    /// </summary>
    public static string? DescribeConflict(
        TradingBot bot,
        string symbol,
        IEnumerable<(TradingBot Bot, BotPosition Position)> openHoldings)
    {
        var wanted = symbol.Trim();

        foreach (var (otherBot, position) in openHoldings)
        {
            if (position.Status != PositionStatus.Open)
                continue;
            if (position.OperatingMode != bot.OperatingMode)
                continue;
            if (position.BotId == bot.Id)
                continue;
            if (!string.Equals(position.Symbol, wanted, StringComparison.OrdinalIgnoreCase))
                continue;
            if (!SharesExchangeConnection(bot, otherBot))
                continue;

            return $"entry skipped: {wanted} is already held on this exchange connection by bot " +
                   $"{otherBot.Name} ({otherBot.Id}) position {position.Id} ({position.Direction}); " +
                   "one position per (connection, symbol)";
        }

        return null;
    }
}
