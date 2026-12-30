using CryptoSignal.Api.Domain.Enums.Trading;

namespace CryptoSignal.Api.Application.Trading.Execution;

/// <summary>Everything the decision needs, gathered by the supervisor from the database and the clocks.</summary>
/// <remarks>
/// A plain record on purpose: the decision is a pure function of these facts, so the interesting cases
/// (an ambiguous order, a kill switch, the attempt ceiling, a live-mode bot) are tested without a
/// database, a venue or a running service.
/// </remarks>
public sealed record RecoveryFacts(
    BotStatus Status,
    DateTime? FaultedAt,
    DateTime Now,
    TimeSpan Delay,
    int AttemptsInWindow,
    int MaxAttemptsPerWindow,
    bool ModeEnabled,
    bool SchedulerEnabled,
    bool HasUnresolvedAmbiguousIntent,
    bool BlockedByKillSwitch);

/// <summary>Recover, or stay faulted — with the sentence an operator will read in the log.</summary>
public sealed record RecoveryDecision(bool Recover, string Reason);

/// <summary>
/// The rule for resurrecting a faulted bot.
/// </summary>
/// <remarks>
/// <para>
/// The order of the checks is the safety argument, not a preference. A kill switch outranks everything: an
/// operator who pulled a stop does not want a supervisor undoing it. An unresolved ambiguous order
/// outranks the delay: the venue may or may not hold that order, and restarting onto it is the one failure
/// the executor's own policy calls must-not-trade-through. Only then do the ordinary conditions apply —
/// mode, delay, and the attempt ceiling that keeps a dead relay from becoming a restart loop.
/// </para>
/// <para>
/// Recovery is a restart, never a retry: the bot goes back to <see cref="BotStatus.Active"/> and the next
/// tick re-fetches, re-reads the venue and settles whatever happened while it was down. Nothing here
/// replays the failed tick.
/// </para>
/// </remarks>
public static class BotRecoveryPolicy
{
    /// <summary>Prefix on the audit summary that marks a supervised restart, and how attempts are counted.</summary>
    public const string AuditPrefix = "Auto-recovery:";

    /// <summary>The actor recorded on a supervised restart — a process, never a person.</summary>
    public const string Actor = "supervisor:auto-recovery";

    public static RecoveryDecision Decide(RecoveryFacts facts)
    {
        if (!facts.SchedulerEnabled)
            return new(false, "the scheduler is disabled, so nothing would pick the bot up");

        if (facts.Status != BotStatus.Faulted)
            return new(false, $"the bot is {facts.Status}, not faulted");

        if (facts.BlockedByKillSwitch)
            return new(false, "a kill switch covers this bot; an operator owns it");

        if (facts.HasUnresolvedAmbiguousIntent)
            return new(false, "an order outcome is still ambiguous — the venue may hold an order we cannot see");

        if (!facts.ModeEnabled)
            return new(false, "this operating mode is not in Trading:AutoRecovery:EnabledModes");

        if (facts.FaultedAt is not { } faultedAt)
            return new(false, "the fault has no timestamp, so the delay cannot be honoured");

        if (facts.AttemptsInWindow >= facts.MaxAttemptsPerWindow)
            return new(false,
                $"{facts.AttemptsInWindow} recovery attempt(s) already inside the window — the cause is not transient, an operator owns it now");

        var faultedFor = facts.Now - faultedAt;
        if (faultedFor < facts.Delay)
        {
            var remaining = facts.Delay - faultedFor;
            return new(false,
                $"faulted for {(int)faultedFor.TotalSeconds}s; backing off another {(int)Math.Ceiling(remaining.TotalSeconds)}s");
        }

        return new(true,
            $"faulted for {(int)faultedFor.TotalMinutes} min with {facts.AttemptsInWindow} attempt(s) already used");
    }
}
