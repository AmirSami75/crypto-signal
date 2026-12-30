using CryptoSignal.Api.Domain.Enums.Trading;

namespace CryptoSignal.Api.Application.Trading.Models;

/// <summary>
/// The two facts a closed position is useless without: how long it was held and which bracket leg ended it.
/// </summary>
/// <remarks>
/// <para>
/// Both are pure functions on purpose — the dashboard, the tearsheet and the engine's online learner all
/// read them, so they are tested directly instead of through a running tick.
/// </para>
/// <para>
/// Neither was ever written before 2026-11-30. <c>BarsHeld</c> kept the zero set at open (49 of 50 closed
/// rows) and that same zero was the <c>bars_held</c> the engine saw on every tick, so a holding-period exit
/// could not fire and every duration on the dashboard was fiction. And a venue-settled bracket whose fill
/// landed between its levels was labelled <c>Manual</c> — an operator close nobody performed.
/// </para>
/// </remarks>
public static class PositionAccounting
{
    /// <summary>Whole candles between two candle-open stamps, or 0 when either stamp is missing.</summary>
    public static int BarsBetween(DateTime? openedAt, DateTime? closedAt, TimeSpan interval)
    {
        if (openedAt is not { } from || closedAt is not { } to || interval <= TimeSpan.Zero)
            return 0;

        var bars = (to - from).Ticks / (double)interval.Ticks;
        return bars <= 0d ? 0 : (int)Math.Round(bars, MidpointRounding.AwayFromZero);
    }

    /// <summary>
    /// How far equity now stands below its peak, in quote terms: closed trades oldest first, then the open
    /// paper P&amp;L. The curve starts at zero, so a bot that only ever lost is down by all of it.
    /// </summary>
    public static decimal CurrentDrawdown(IEnumerable<decimal> closedPnl, decimal openPnl)
    {
        decimal equity = 0m, peak = 0m;
        foreach (var pnl in closedPnl)
        {
            equity += pnl;
            peak = Math.Max(peak, equity);
        }

        return Math.Max(0m, peak - (equity + openPnl));
    }

    /// <summary>
    /// The bracket leg a venue-initiated close belongs to.
    /// </summary>
    /// <remarks>
    /// The trade history says what filled and at what price, not which of our two resting orders fired, so
    /// the level is the first test. When the fill landed between the levels — a gap through the trigger, or
    /// a level that moved after the order was accepted — the side of entry still identifies the leg: a
    /// take-profit can only fill in profit and a stop only in loss. <c>Manual</c> is never the answer here;
    /// that enum value belongs to a close an operator performed, and this path only runs for closes the
    /// venue performed on its own.
    /// </remarks>
    public static PositionCloseReason MapVenueClose(
        decimal entryPrice,
        decimal exitPrice,
        TradeDirection direction,
        decimal? takeProfitPrice,
        decimal? stopLossPrice)
    {
        var isLong = direction == TradeDirection.Long;

        if (takeProfitPrice is { } takeProfit && (isLong ? exitPrice >= takeProfit : exitPrice <= takeProfit))
            return PositionCloseReason.TakeProfitTouched;

        if (stopLossPrice is { } stopLoss && (isLong ? exitPrice <= stopLoss : exitPrice >= stopLoss))
            return PositionCloseReason.StopLossTouched;

        var inProfit = isLong ? exitPrice > entryPrice : exitPrice < entryPrice;
        return inProfit ? PositionCloseReason.TakeProfitTouched : PositionCloseReason.StopLossTouched;
    }

    /// <summary>
    /// Books one venue-closed position from its own entry and quantity, not from the venue's
    /// account-wide totals.
    /// </summary>
    /// <remarks>
    /// The venue's trade history is per exchange connection, and every bot on that connection trades
    /// the same symbol: <c>realizedPnl</c> and commission totals cover every co-closing bot's fills.
    /// Booking them directly multiplied one position's loss by the fleet slice (2026-12-27, 11/347
    /// closes inflated 2.5-7.3x). Gross P&amp;L is reconstructed here from the position's own entry
    /// price and quantity against the venue exit price, and only its proportional share of the
    /// closing commissions is charged on top of the opening fees it already recorded.
    /// </remarks>
    public static (decimal FeesPaid, decimal RealizedPnl) SettleVenueClose(
        decimal entryPrice,
        decimal exitPrice,
        decimal quantity,
        TradeDirection direction,
        decimal openingFeesPaid,
        decimal venueClosingFees,
        decimal venueClosedQuantity)
    {
        var closingFeeShare = venueClosedQuantity > 0m && quantity > 0m
            ? venueClosingFees * quantity / venueClosedQuantity
            : 0m;
        var feesPaid = openingFeesPaid + closingFeeShare;
        var gross = direction == TradeDirection.Long
            ? (exitPrice - entryPrice) * quantity
            : (entryPrice - exitPrice) * quantity;
        return (feesPaid, gross - feesPaid);
    }
}
