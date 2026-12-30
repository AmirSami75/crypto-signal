using CryptoSignal.Api.Application.Security;

namespace CryptoSignal.Api.Application.Trading.Abstractions;

/// <summary>
/// A broker that can report what it actually charged for an order.
/// </summary>
/// <remarks>
/// <para>
/// Binance's synchronous <c>RESULT</c> response to <c>POST /fapi/v1/order</c> carries no commission, so a
/// fill recorded from placement alone lands with <c>Fee = 0</c> and every close settles its P&amp;L gross of
/// fees. The commission only exists in the venue's trade history, one read per order away.
/// </para>
/// <para>
/// Optional like <see cref="IProtectiveOrderBroker"/>: a paper broker has no fee to report, and venues whose
/// placement response already carries one need nothing extra. Returns null when the number cannot be read —
/// the caller must treat null as "unknown", never as zero.
/// </para>
/// </remarks>
public interface ICommissionReader
{
    /// <summary>Total commission the venue charged for one order, or null when it cannot be read.</summary>
    Task<decimal?> TryReadCommissionAsync(
        string symbol,
        string venueOrderId,
        VenueCredentials? credentials = null,
        CancellationToken cancellationToken = default);
}
