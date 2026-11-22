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
    decimal TickSize = 0m);

/// <summary>What the venue answered when asked to hold the bracket.</summary>
public sealed record ProtectiveBracket(
    bool Placed,
    string? TakeProfitOrderId,
    string? StopLossOrderId,
    string Detail);

/// <summary>The venue's own view of one open position. Null quantity means flat.</summary>
public sealed record VenuePosition(decimal Quantity, decimal EntryPrice);

/// <summary>
/// A position the venue closed on its own — the bracket it was holding filled. Carries the venue's
/// numbers rather than ours, because this is the record that settles the books.
/// </summary>
public sealed record VenueCloseReport(
    decimal ExitPrice,
    decimal RealizedPnl,
    decimal Fees,
    DateTime ClosedAtUtc);
