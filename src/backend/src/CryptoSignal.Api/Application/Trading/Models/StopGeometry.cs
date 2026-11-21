namespace CryptoSignal.Api.Application.Trading.Models;

/// <summary>
/// Whether an ATR bracket is actually representable on a venue's price grid.
/// </summary>
/// <remarks>
/// <para>
/// A stop expressed in ATR units is a price distance, but a venue can only trade prices on its tick
/// grid. On a cheap instrument the ATR itself can be smaller than a single tick: PUMPBTCUSDT traded at
/// 0.00039 with a 14-period ATR of 0.0000064 against a tick of 0.00001, so a one-ATR stop was 0.36
/// ticks wide. Quantised onto the grid it collapsed onto the entry price and every position stopped out
/// on the next candle — five trades, five losses, −1.05 USDT of a −1.47 USDT day.
/// </para>
/// <para>
/// The rule is therefore a floor on geometry, not on risk appetite: below a handful of ticks the
/// bracket describes nothing the venue can hold, so the market is skipped rather than traded with a
/// stop that does not exist.
/// </para>
/// </remarks>
public static class StopGeometry
{
    /// <summary>How many ticks wide a stop at <paramref name="atrMultiple"/> ATRs is.</summary>
    public static decimal TicksWide(decimal atr, decimal atrMultiple, decimal tickSize) =>
        tickSize <= 0m || atr <= 0m || atrMultiple <= 0m
            ? 0m
            : (atr * atrMultiple) / tickSize;

    /// <summary>
    /// True when the stop is wide enough to survive the grid. A missing tick or ATR is a no: an
    /// unmeasurable bracket is not a safe one.
    /// </summary>
    public static bool IsTradeable(decimal atr, decimal atrMultiple, decimal tickSize, int minimumTicks) =>
        minimumTicks <= 0 || TicksWide(atr, atrMultiple, tickSize) >= minimumTicks;
}
