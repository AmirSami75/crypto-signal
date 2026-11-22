using CryptoSignal.Api.Application.Security;
using CryptoSignal.Api.Application.Trading.Models;
using CryptoSignal.Api.Domain.Enums.Trading;

namespace CryptoSignal.Api.Application.Trading.Abstractions;

/// <summary>
/// A broker that can leave take-profit and stop-loss orders resting **at the venue**.
/// </summary>
/// <remarks>
/// Optional on purpose: a paper book has nothing to protect and Bitunix/Bybit have their own conditional
/// order shapes, so the executor asks whether the resolved broker implements this rather than widening
/// <see cref="IBroker"/> for every venue. When it is implemented and
/// <c>Trading:VenueBracketOrders</c> is on, the venue owns the exits and the tick only checks that the
/// position is still there.
/// </remarks>
public interface IProtectiveOrderBroker
{
    /// <summary>Places the pair of closing orders. Best-effort: a failure leaves candle exits in charge.</summary>
    Task<ProtectiveBracket> PlaceBracketAsync(
        ProtectiveBracketRequest request,
        VenueCredentials? credentials = null,
        CancellationToken cancellationToken = default);

    /// <summary>The venue's own position, or null when it is flat.</summary>
    Task<VenuePosition?> GetPositionAsync(
        string symbol,
        TradeDirection direction,
        VenueCredentials? credentials = null,
        CancellationToken cancellationToken = default);

    /// <summary>
    /// The close the venue already performed, reconstructed from its trade history since the position
    /// opened. Null when the position is still open or the trades cannot be read.
    /// </summary>
    Task<VenueCloseReport?> TryReadCloseAsync(
        string symbol,
        TradeDirection direction,
        DateTime openedAtUtc,
        VenueCredentials? credentials = null,
        CancellationToken cancellationToken = default);

    /// <summary>Cancels every resting order on the symbol — used before a timeout close.</summary>
    Task CancelBracketAsync(
        string symbol,
        VenueCredentials? credentials = null,
        CancellationToken cancellationToken = default);
}
