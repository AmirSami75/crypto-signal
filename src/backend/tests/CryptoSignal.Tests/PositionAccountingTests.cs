using System;
using CryptoSignal.Api.Application.Trading.Models;
using CryptoSignal.Api.Domain.Enums.Trading;
using Xunit;

namespace CryptoSignal.Tests;

/// <summary>
/// The two facts a closed position is worthless without: how long it was held and which bracket leg ended it.
/// </summary>
/// <remarks>
/// Both were unwritten before 2026-11-30 — every closed row carried <c>BarsHeld = 0</c> and a venue-settled
/// bracket that filled between its levels was stamped <c>Manual</c>. A book of 50 trades with a zero holding
/// clock and seven "operator" closes nobody performed is why these are now pure functions with their own
/// tests: the dashboard and the tearsheet read them directly.
/// </remarks>
public sealed class PositionAccountingTests
{
    private static readonly TimeSpan FiveMinutes = TimeSpan.FromMinutes(5);
    private static readonly DateTime Open = new(2026, 11, 23, 10, 0, 0, DateTimeKind.Utc);

    [Fact]
    public void Counts_the_candles_between_the_open_and_the_close()
    {
        Assert.Equal(1, PositionAccounting.BarsBetween(Open, Open.AddMinutes(5), FiveMinutes));
        Assert.Equal(7, PositionAccounting.BarsBetween(Open, Open.AddMinutes(35), FiveMinutes));
        Assert.Equal(12, PositionAccounting.BarsBetween(Open, Open.AddHours(1), FiveMinutes));
    }

    [Fact]
    public void Returns_zero_when_a_stamp_is_missing_or_the_interval_is_unusable()
    {
        Assert.Equal(0, PositionAccounting.BarsBetween(null, Open, FiveMinutes));
        Assert.Equal(0, PositionAccounting.BarsBetween(Open, null, FiveMinutes));
        Assert.Equal(0, PositionAccounting.BarsBetween(Open, Open, FiveMinutes));
        Assert.Equal(0, PositionAccounting.BarsBetween(Open, Open.AddMinutes(5), TimeSpan.Zero));
    }

    [Fact]
    public void Never_reports_a_negative_hold()
    {
        Assert.Equal(0, PositionAccounting.BarsBetween(Open, Open.AddMinutes(-30), FiveMinutes));
    }

    [Theory]
    // A long whose exit landed on or past its take-profit.
    [InlineData(100.0, 121.0, 120.0, 80.0, TradeDirection.Long, PositionCloseReason.TakeProfitTouched)]
    // A long stopped out.
    [InlineData(100.0, 79.0, 120.0, 80.0, TradeDirection.Long, PositionCloseReason.StopLossTouched)]
    // A short's take-profit sits below entry; its stop above.
    [InlineData(100.0, 79.0, 80.0, 120.0, TradeDirection.Short, PositionCloseReason.TakeProfitTouched)]
    [InlineData(100.0, 121.0, 80.0, 120.0, TradeDirection.Short, PositionCloseReason.StopLossTouched)]
    // Filled between the levels: the side of entry still says which leg fired.
    [InlineData(100.0, 105.0, 120.0, 80.0, TradeDirection.Long, PositionCloseReason.TakeProfitTouched)]
    [InlineData(100.0, 95.0, 120.0, 80.0, TradeDirection.Long, PositionCloseReason.StopLossTouched)]
    [InlineData(100.0, 95.0, 80.0, 120.0, TradeDirection.Short, PositionCloseReason.TakeProfitTouched)]
    [InlineData(100.0, 105.0, 80.0, 120.0, TradeDirection.Short, PositionCloseReason.StopLossTouched)]
    public void Maps_a_venue_close_onto_the_leg_that_could_have_filled_it(
        decimal entry,
        decimal exit,
        decimal takeProfit,
        decimal stopLoss,
        TradeDirection direction,
        PositionCloseReason expected)
    {
        var reason = PositionAccounting.MapVenueClose(
            entry, exit, direction, takeProfit, stopLoss);

        Assert.Equal(expected, reason);
    }

    [Fact]
    public void Never_calls_a_venue_close_manual()
    {
        // `Manual` means an operator closed the position. This path settles closes the venue made on its
        // own, so no price can produce that label — that was the defect, not a corner case.
        foreach (var direction in new[] { TradeDirection.Long, TradeDirection.Short })
        {
            foreach (var exit in new[] { 0.5m, 79m, 100m, 121m, 500m })
            {
                var reason = PositionAccounting.MapVenueClose(100m, exit, direction, 120m, 80m);
                Assert.NotEqual(PositionCloseReason.Manual, reason);
            }
        }
    }

    [Fact]
    public void Maps_a_close_with_no_levels_on_the_row_by_the_side_of_entry()
    {
        // A row whose bracket columns are empty can still be settled: profit-taking above entry, loss below.
        Assert.Equal(
            PositionCloseReason.TakeProfitTouched,
            PositionAccounting.MapVenueClose(100m, 101m, TradeDirection.Long, null, null));
        Assert.Equal(
            PositionCloseReason.StopLossTouched,
            PositionAccounting.MapVenueClose(100m, 99m, TradeDirection.Long, null, null));
    }

    [Fact]
    public void Settles_a_shared_connection_venue_close_from_its_own_quantity_and_entry()
    {
        // SKYAIUSDT 2026-12-27 11:40:31: five fleet bots on one exchange connection closed at
        // 0.10639. The venue trade history for the symbol sums all five (452 units, fees 0.019235);
        // one bot held 92 units entered at 0.10864 and had already recorded 0.003998 opening fees.
        var (feesPaid, realizedPnl) = PositionAccounting.SettleVenueClose(
            entryPrice: 0.10864m,
            exitPrice: 0.10639m,
            quantity: 92m,
            direction: TradeDirection.Long,
            openingFeesPaid: 0.003998m,
            venueClosingFees: 0.019235m,
            venueClosedQuantity: 452m);

        // Gross is reconstructible: (0.10639 - 0.10864) * 92 = -0.207. Closing fee is its 92/452 share.
        Assert.Equal(-0.207m, (0.10639m - 0.10864m) * 92m);
        Assert.Equal(0.003998m + 0.019235m * 92m / 452m, feesPaid);
        Assert.Equal(-0.207m - feesPaid, realizedPnl);
        // Not the 7.18x inflated booking the account-wide venue totals produced (-1.52595643).
        Assert.True(realizedPnl > -0.22m && realizedPnl < -0.20m);
    }
}
