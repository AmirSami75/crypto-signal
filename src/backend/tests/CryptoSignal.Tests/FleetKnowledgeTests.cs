using CryptoSignal.Api.Application.Trading.Fleet;
using Xunit;

namespace CryptoSignal.Tests;

/// <summary>
/// The fleet's shared-memory weight. The multiplier reorders scanner proposals by what every bot has
/// learned about a market (smoothed win rate, crowding, a fresh loss) and must stay neutral for a
/// market nobody has traded, so a brand-new symbol is neither blessed nor banned.
/// </summary>
public sealed class FleetKnowledgeTests
{
    [Fact]
    public void A_market_with_no_history_is_neutral()
    {
        Assert.Equal(1.0, FleetKnowledgeService.Multiplier(0, 0, 0, false));
    }

    [Fact]
    public void A_proven_winner_is_promoted()
    {
        // 15 wins in 22 games: posterior (15 + 1) / (20 + 2) = 0.727 -> 0.6 + 0.8 * 0.727
        Assert.Equal(1.182, FleetKnowledgeService.Multiplier(20, 15, 0, false));
    }

    [Fact]
    public void A_proven_loser_is_demoted()
    {
        Assert.Equal(0.818, FleetKnowledgeService.Multiplier(20, 5, 0, false));
    }

    [Fact]
    public void Crowding_penalises_a_market_the_fleet_is_already_staked_in()
    {
        Assert.Equal(0.76, FleetKnowledgeService.Multiplier(10, 5, 2, false));
        // The penalty bottoms out instead of driving the weight to nothing.
        Assert.Equal(0.5, FleetKnowledgeService.Multiplier(10, 5, 10, false));
    }

    [Fact]
    public void A_recent_loss_is_shared_and_softens_the_weight()
    {
        Assert.Equal(0.85, FleetKnowledgeService.Multiplier(10, 5, 0, true));
    }

    [Fact]
    public void The_weight_is_clamped_to_a_band_that_can_reorder_but_not_invent_an_edge()
    {
        Assert.Equal(1.398, FleetKnowledgeService.Multiplier(500, 500, 0, false)); // below the 1.5 ceiling
        Assert.Equal(0.4, FleetKnowledgeService.Multiplier(500, 0, 5, true));      // on the floor
    }
}
