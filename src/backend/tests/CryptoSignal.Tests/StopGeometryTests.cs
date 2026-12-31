using Xunit;
using CryptoSignal.Api.Application.Trading.Models;

namespace CryptoSignal.Tests;

/// <summary>
/// The grid floor for ATR brackets. The case that motivated it is real: PUMPBTCUSDT at 0.00039 with a
/// 0.0000064 ATR on a 0.00001 tick — a one-ATR stop of 0.36 ticks, which quantised onto the entry price
/// and stopped out five trades in a row.
/// </summary>
public sealed class StopGeometryTests
{
    [Fact]
    public void Measures_a_stop_in_venue_ticks()
    {
        Assert.Equal(0.64m, decimal.Round(StopGeometry.TicksWide(0.0000064m, 1m, 0.00001m), 2));
        Assert.Equal(2m, StopGeometry.TicksWide(0.00002m, 1m, 0.00001m));
    }

    [Fact]
    public void Rejects_a_stop_narrower_than_the_floor()
    {
        Assert.False(StopGeometry.IsTradeable(0.0000064m, 1m, 0.00001m, 8));
        Assert.False(StopGeometry.IsTradeable(0.00005m, 1m, 0.00001m, 8)); // 5 ticks
    }

    [Fact]
    public void Accepts_a_stop_wide_enough_to_survive_quantisation()
    {
        Assert.True(StopGeometry.IsTradeable(0.00008m, 1m, 0.00001m, 8)); // 8 ticks exactly
        Assert.True(StopGeometry.IsTradeable(0.075m * 0.02m, 1m, 0.0001m, 8)); // 15 ticks, fine grid
    }

    [Fact]
    public void Catches_the_two_markets_that_lost_real_money()
    {
        // PUMPBTCUSDT: ATR 0.0000064 on a 0.00001 tick (0.64 ticks) — five stop-outs in a row.
        Assert.False(StopGeometry.IsTradeable(0.0000064m, 1m, 0.00001m, 8));
        // BERAUSDT: ATR 0.0006857 on a 0.001 tick (0.69 ticks) — its "stop" quantised to the entry.
        Assert.False(StopGeometry.IsTradeable(0.0006857143m, 1m, 0.001m, 8));
    }

    [Fact]
    public void A_wider_atr_multiple_earns_more_ticks()
    {
        Assert.False(StopGeometry.IsTradeable(0.00004m, 1m, 0.00001m, 8));
        Assert.True(StopGeometry.IsTradeable(0.00004m, 2m, 0.00001m, 8));
    }

    [Fact]
    public void Treats_unmeasurable_geometry_as_untradeable()
    {
        Assert.False(StopGeometry.IsTradeable(0m, 1m, 0.00001m, 8));   // no ATR
        Assert.False(StopGeometry.IsTradeable(0.001m, 1m, 0m, 8));     // no tick
        Assert.False(StopGeometry.IsTradeable(0.001m, 0m, 0.00001m, 8)); // no multiple
    }

    [Fact]
    public void A_zero_floor_disables_the_check()
    {
        Assert.True(StopGeometry.IsTradeable(0.0000064m, 1m, 0.00001m, 0));
    }
}
