using CryptoSignal.Api.Domain.Enums.Trading;

namespace CryptoSignal.Api.Application.Trading.Models;

/// <summary>A take-profit and a stop-loss the venue itself will hold for an open position.</summary>
/// <remarks>
/// Resting orders exist because a stop that is only evaluated once per closed candle is not a stop: by
/// the time the bot sees the breach, the price has moved and the exit fills at market, several times
/// further than the level it was supposed to honour. On 2026-11-22 the same bracket that simulates at
/// 47% wins realized 18% live for exactly that reason.
/// </remarks>
public sealed record ProtectiveBracketRequest(
    string Symbol,
    TradeDirection Direction,
    decimal TakeProfitPrice,
    decimal StopLossPrice,
    // The venue's price grid. ATR levels arrive with ten decimals and the venue answers -1111
    // "Precision is over the maximum defined for this asset" for anything finer than its tick, so the
    // levels are quantised here exactly as an order price is.
    decimal TickSize = 0m,
    // The position's own size. Both legs are scoped to this quantity because several
    // bots share one exchange connection: a closePosition=true bracket is account+symbol scoped and
    // flattens every co-located bot's position when one leg fires (2026-12-27 BIGTIME/SKYAI).
    decimal Quantity = 0m,
    // Identifies the owning position on the venue: the clientAlgoId of each leg is derived from this
    // id, so a later cancel can target this position's two legs and never another bot's bracket.
    Guid PositionId = default);

/// <summary>What the venue answered when asked to hold the bracket.</summary>
public sealed record ProtectiveBracket(
    bool Placed,
    string? TakeProfitOrderId,
    string? StopLossOrderId,
    string Detail);

/// <summary>
/// Deterministic venue identifiers for one position's two bracket legs.
/// </summary>
/// <remarks>
/// Binance accepts a clientAlgoId of at most 36 characters; the four-letter prefix plus the 32
/// lowercase hex characters of the position id is exactly 36. Encoding the position id here is what
/// makes cancellation ownership-scoped without a schema change: the venue order itself carries the
/// link back to the position, and <c>CancelBracketAsync</c> matches only these two ids.
/// </remarks>
public static class ProtectiveBracketIds
{
    private const string TakeProfitPrefix = "cstp";
    private const string StopLossPrefix = "cssl";

    public static string TakeProfitClientId(Guid positionId) =>
        TakeProfitPrefix + positionId.ToString("N");

    public static string StopLossClientId(Guid positionId) =>
        StopLossPrefix + positionId.ToString("N");
}

/// <summary>The venue's own view of one position. Zero quantity means flat.</summary>
public sealed record VenuePosition(decimal Quantity, decimal EntryPrice);

/// <summary>
/// A position the venue closed on its own — the bracket it was holding filled. Carries the venue's
/// numbers rather than ours, because this is the record that settles the books.
/// </summary>
/// <remarks>
/// <para>
/// <see cref="RealizedPnl"/> and <see cref="Fees"/> are the venue's account-wide totals for every
/// fill on the symbol since this position opened. Several bots share one exchange connection, so
/// those totals include co-closing positions and are not this position's P&amp;L. The executor
/// therefore settles from its own entry and quantity, using <see cref="ExitPrice"/> and its share
/// of the closing-only commissions (<see cref="ClosingFees"/> / <see cref="ClosedQuantity"/>).
/// </para>
/// </remarks>
public sealed record VenueCloseReport(
    decimal ExitPrice,
    decimal RealizedPnl,
    decimal Fees,
    DateTime ClosedAtUtc,
    decimal ClosedQuantity = 0m,
    decimal ClosingFees = 0m);
