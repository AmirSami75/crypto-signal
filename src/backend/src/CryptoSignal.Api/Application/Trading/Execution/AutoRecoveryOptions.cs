namespace CryptoSignal.Api.Application.Trading.Execution;

/// <summary>
/// How a faulted bot is brought back without an operator, and how hard that is allowed to try.
/// </summary>
/// <remarks>
/// <para>
/// The policy the executor enforces is "a bot must not trade through a fault" — a candle window that
/// cannot be fetched, or an order whose outcome is unknown, halts it. That policy is right and is not
/// changed here. What was missing is the other half: nothing ever brought the bot back, so a two-second
/// TLS reset through the relay cost a full day of uptime three times in nine days, and on 2026-11-30 it
/// left a position the venue had already stopped out sitting on the books as open for eighteen hours,
/// blocking every new entry.
/// </para>
/// <para>
/// Disabled by default, like every other switch here: a deployment that has not opted in never resurrects
/// anything. <see cref="EnabledModes"/> deliberately excludes <c>LIVE</c> — restarting a live bot without a
/// human is a decision this platform should not make on its own.
/// </para>
/// </remarks>
public sealed class AutoRecoveryOptions
{
    public const string SectionName = "Trading:AutoRecovery";

    /// <summary>Whether the supervisor runs at all. False keeps every faulted bot faulted.</summary>
    public bool Enabled { get; init; }

    /// <summary>
    /// How long a bot must have been faulted before the supervisor touches it — the backoff. Long enough
    /// that the relay has probably reconnected, short enough that a candle or two is all that is lost.
    /// </summary>
    public int DelaySeconds { get; init; } = 300;

    /// <summary>
    /// Recoveries allowed inside <see cref="WindowMinutes"/>. The ceiling is what stops a dead proxy from
    /// producing an infinite fault/restart loop: after this many, the bot stays faulted and the operator
    /// owns it again.
    /// </summary>
    public int MaxAttemptsPerWindow { get; init; } = 3;

    /// <summary>The sliding window the attempts are counted in.</summary>
    public int WindowMinutes { get; init; } = 60;

    /// <summary>
    /// Operating modes the supervisor may resurrect. Empty means the default, PAPER and SANDBOX;
    /// <c>LIVE</c> is never a default. Kept empty rather than pre-filled because the configuration binder
    /// appends to an initialised array — a default here would silently become PAPER,SANDBOX,PAPER,SANDBOX
    /// and any future addition would keep doubling.
    /// </summary>
    public string[] EnabledModes { get; init; } = [];

    /// <summary>How often the supervisor looks. It is a cheap indexed query when nothing is faulted.</summary>
    public int IntervalSeconds { get; init; } = 30;
}
