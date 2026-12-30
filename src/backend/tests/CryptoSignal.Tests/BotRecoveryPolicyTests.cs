using System;
using CryptoSignal.Api.Application.Trading.Execution;
using CryptoSignal.Api.Domain.Enums.Trading;
using Xunit;

namespace CryptoSignal.Tests;

/// <summary>
/// The rule that brings a faulted bot back. Every refusal here is a case that cost real uptime or real
/// money: a live bot restarted by a process, a kill switch undone, a retry onto an order whose outcome is
/// unknown, or a dead relay turned into a restart loop.
/// </summary>
public sealed class BotRecoveryPolicyTests
{
    private static readonly DateTime Now = new(2026, 12, 1, 8, 0, 0, DateTimeKind.Utc);
    private static readonly TimeSpan Delay = TimeSpan.FromMinutes(5);

    private static RecoveryFacts Facts(
        BotStatus status = BotStatus.Faulted,
        DateTime? faultedAt = null,
        int attempts = 0,
        int maxAttempts = 3,
        bool modeEnabled = true,
        bool schedulerEnabled = true,
        bool ambiguous = false,
        bool killSwitch = false) =>
        new(
            Status: status,
            FaultedAt: faultedAt ?? Now.AddMinutes(-30),
            Now: Now,
            Delay: Delay,
            AttemptsInWindow: attempts,
            MaxAttemptsPerWindow: maxAttempts,
            ModeEnabled: modeEnabled,
            SchedulerEnabled: schedulerEnabled,
            HasUnresolvedAmbiguousIntent: ambiguous,
            BlockedByKillSwitch: killSwitch);

    [Fact]
    public void Recovers_a_faulted_bot_after_the_backoff()
    {
        var decision = BotRecoveryPolicy.Decide(Facts());

        Assert.True(decision.Recover);
        Assert.Contains("faulted for 30 min", decision.Reason);
    }

    [Fact]
    public void Waits_out_the_backoff()
    {
        var decision = BotRecoveryPolicy.Decide(Facts(faultedAt: Now.AddMinutes(-2)));

        Assert.False(decision.Recover);
        Assert.Contains("backing off", decision.Reason);
    }

    [Fact]
    public void Never_touches_a_bot_the_scheduler_would_not_evaluate()
    {
        var decision = BotRecoveryPolicy.Decide(Facts(schedulerEnabled: false));

        Assert.False(decision.Recover);
        Assert.Contains("scheduler is disabled", decision.Reason);
    }

    [Fact]
    public void Ignores_a_bot_that_is_not_faulted()
    {
        var decision = BotRecoveryPolicy.Decide(Facts(status: BotStatus.Active));

        Assert.False(decision.Recover);
    }

    [Fact]
    public void A_kill_switch_outranks_everything()
    {
        // Even with the delay elapsed, the ceiling free and an ambiguous order present, an operator's
        // stop is the answer — a supervisor that undoes it is worse than no supervisor.
        var decision = BotRecoveryPolicy.Decide(Facts(killSwitch: true, ambiguous: true, attempts: 99));

        Assert.False(decision.Recover);
        Assert.Contains("kill switch", decision.Reason);
    }

    [Fact]
    public void Never_restarts_onto_an_ambiguous_order()
    {
        // The venue may or may not hold the order. This is the one fault the executor calls
        // must-not-trade-through, and a supervisor that restarts anyway hands it straight back.
        var decision = BotRecoveryPolicy.Decide(Facts(ambiguous: true));

        Assert.False(decision.Recover);
        Assert.Contains("ambiguous", decision.Reason);
    }

    [Fact]
    public void Live_mode_is_never_recovered_by_a_process()
    {
        var decision = BotRecoveryPolicy.Decide(Facts(modeEnabled: false));

        Assert.False(decision.Recover);
        Assert.Contains("EnabledModes", decision.Reason);
    }

    [Fact]
    public void Refuses_when_the_fault_has_no_timestamp()
    {
        var decision = BotRecoveryPolicy.Decide(Facts() with { FaultedAt = null });

        Assert.False(decision.Recover);
        Assert.Contains("no timestamp", decision.Reason);
    }

    [Fact]
    public void Stops_trying_at_the_attempt_ceiling()
    {
        // A dead relay is not transient. After the ceiling the bot stays faulted on purpose, so the
        // operator sees an outage instead of a loop of restarts that look like activity.
        var decision = BotRecoveryPolicy.Decide(Facts(attempts: 3, maxAttempts: 3));

        Assert.False(decision.Recover);
        Assert.Contains("not transient", decision.Reason);
    }

    [Fact]
    public void Uses_the_attempts_it_has_left()
    {
        var decision = BotRecoveryPolicy.Decide(Facts(attempts: 2, maxAttempts: 3));

        Assert.True(decision.Recover);
    }

    [Fact]
    public void Counts_the_window_from_the_facts_not_from_a_clock()
    {
        // The policy is pure: identical facts must decide identically, however often they are asked.
        var facts = Facts(faultedAt: Now.AddSeconds(-(int)Delay.TotalSeconds));

        Assert.Equal(
            BotRecoveryPolicy.Decide(facts),
            BotRecoveryPolicy.Decide(facts));
        Assert.True(BotRecoveryPolicy.Decide(facts).Recover);
    }

    [Fact]
    public void The_audit_prefix_is_stable()
    {
        // The supervisor counts its own attempts by this prefix; changing it silently resets the ceiling.
        Assert.Equal("Auto-recovery:", BotRecoveryPolicy.AuditPrefix);
        Assert.Equal("supervisor:auto-recovery", BotRecoveryPolicy.Actor);
    }
}
