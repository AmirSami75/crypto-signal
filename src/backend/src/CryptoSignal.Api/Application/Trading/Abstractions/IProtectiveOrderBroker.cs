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
    /// <summary>Places the pair of closing orders. When <c>Placed</c> is false nothing protects the position.</summary>
    Task<ProtectiveBracket> PlaceBracketAsync(
        ProtectiveBracketRequest request,
        VenueCredentials? credentials = null,
        CancellationToken cancellationToken = default);

    /// <summary>The venue's own position, with zero quantity when flat. Null means it could not be read.</summary>
    Task<VenuePosition?> GetPositionAsync(
        string symbol,
        TradeDirection direction,
        VenueCredentials? credentials = null,
        CancellationToken cancellationToken = default);

    /// <summary>
    /// Whether both of this position's legs rest at the venue for <paramref name="quantity"/>. Null means the
    /// venue could not be read, which is not evidence that the position is naked.
    /// </summary>
    Task<bool?> IsBracketRestingAsync(
        string symbol,
        Guid positionId,
        decimal quantity,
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

    /// <summary>
    /// Cancels this position's two bracket legs by id, matched through the clientAlgoId derived from
    /// <paramref name="positionId"/>. Never cancels another bot's resting orders on the same symbol.
    /// </summary>
    Task CancelBracketAsync(
        string symbol,
        Guid positionId,
        VenueCredentials? credentials = null,
        CancellationToken cancellationToken = default);
}
