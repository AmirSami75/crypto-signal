namespace CryptoSignal.Api.Application.Trading.Execution;

/// <summary>
/// How the scheduler runs, bound from <c>Trading</c>. Separate from <c>Trading:Risk</c>: this section
/// decides <em>when</em> a bot is evaluated, never <em>whether</em> an order may be placed.
/// </summary>
/// <remarks>
/// <see cref="SchedulerEnabled"/> defaults to false. A deployment that has not been told to run bots does
/// not run them — the same fail-closed reading as the risk limits, applied to the loop itself. It is what
/// makes an accidental config-less deploy inert rather than active.
/// </remarks>
public sealed class TradingOptions
{
    public const string SectionName = "Trading";

    /// <summary>Whether the bot scheduler runs at all. False keeps every bot idle.</summary>
    public bool SchedulerEnabled { get; init; }

    /// <summary>
    /// How often the scheduler looks for due bots. Bots have their own cadence; this is the resolution at
    /// which those cadences are honoured, so it should be no coarser than the shortest one.
    /// </summary>
    public int PollSeconds { get; init; } = 15;

    /// <summary>Bots evaluated per cycle. Bounds the work one slow cycle can queue up.</summary>
    public int MaxBotsPerCycle { get; init; } = 20;

    /// <summary>
    /// How many of the due bots may tick at the same time inside one cycle.
    /// </summary>
    /// <remarks>
    /// One is the original sequential loop. A fleet sets it higher so that a single slow venue call does
    /// not queue every other bot behind it; the ceiling is what keeps a fleet tick from turning into a
    /// burst the venue would rate-limit. Mutual exclusion is per bot (the executor's advisory lock), so
    /// parallelism here cannot double-trade one bot.
    /// </remarks>
    public int MaxParallelTicks { get; init; } = 1;

    /// <summary>Closed candles requested per evaluation. Must satisfy the engine's minimum window.</summary>
    public int CandleWindowSize { get; init; } = 300;

    /// <summary>
    /// How stale the newest closed candle may be, in intervals, before a tick faults instead of
    /// deciding. Mirrors Trading:Risk:MaxCandleAgeIntervals — that gate denies orders on stale data,
    /// this one refuses to even consult the model with it. Default tolerates two missed candles.
    /// </summary>
    public double MaxCandleAgeIntervals { get; init; } = 2.0;

    /// <summary>Wall-clock budget for one bot's tick. Exceeding it abandons the tick, not the bot.</summary>
    public int TickTimeoutSeconds { get; init; } = 60;

    /// <summary>
    /// Identifies this worker in the lease row. Defaults to the machine name, which is the container id in
    /// a compose deployment and is enough to tell two replicas apart.
    /// </summary>
    public string? LeaseOwner { get; init; }

    /// <summary>Seconds a heartbeat may lag before another worker may take the bot over.</summary>
    public int LeaseStaleSeconds { get; init; } = 180;

    /// <summary>
    /// Optional higher-timeframe interval (e.g. <c>4h</c>) that bots fetch and send as
    /// context candles so the engine can score MTF confluence features. Empty means
    /// no context is sent — the bot is scored on its own timeframe alone. The trainer
    /// must produce a model that includes MTF columns (controlled by
    /// <c>[features].mtf_context = true</c> in <c>config.toml</c>); sending context to
    /// a model not trained for it is a no-op the engine will warn about.
    /// </summary>
    public string? MtfContextInterval { get; init; }

    /// <summary>
    /// How many higher-TF candles to fetch when <see cref="MtfContextInterval"/> is set.
    /// The engine's <c>attach_higher_tf_features</c> reads the latest closed higher candle
    /// at each lower candle (backward join, no lookahead), so a handful suffices.
    /// </summary>
    public int MtfContextCandles { get; init; } = 48;

    /// <summary>
    /// The ranking floor a ScannerBot requires before it claims a proposal. The scanner writes the
    /// expected R into <c>ScannerSignal.Score</c> when the served bundle carries a points head (and the
    /// calibrated confidence when it does not, documented on the scanner), so this is the policy
    /// threshold in R: 0.10 means "the bet must be expected to make a tenth of what it risks".
    /// </summary>
    public decimal ScannerMinimumScore { get; init; } = 0.10m;

    /// <summary>
    /// How old a proposal may be before a bot refuses it. A signal from an hour ago is priced off
    /// candles that no longer describe the market; claiming it would be trading a stale level.
    /// </summary>
    public int ScannerMaxSignalAgeMinutes { get; init; } = 30;

    /// <summary>
    /// How many ranked proposals one tick considers. The tick walks them in order and takes the first
    /// whose bracket is representable on the venue's grid; one is not enough because the top proposal is
    /// frequently a market whose ATR is smaller than a tick.
    /// </summary>
    public int ScannerCandidateDepth { get; init; } = 12;

    /// <summary>
    /// Candles a scanner bot must wait before re-entering a market it just traded. Without it the bot
    /// re-claims the same symbol on the very next tick (SKYAIUSDT was entered ten times in one day),
    /// which turns one bad call into a run of identical bad calls.
    /// </summary>
    public int ScannerSymbolCooldownCandles { get; init; } = 3;

    /// <summary>
    /// When the resolved broker can hold a bracket at the venue, let it: the take-profit and stop-loss
    /// rest there and fill at their own level instead of at market after a candle shows the breach.
    /// Off leaves the old candle-driven exits in charge (and on venues without the capability).
    /// </summary>
    public bool VenueBracketOrders { get; init; } = true;

    /// <summary>
    /// Narrowest stop-loss a ScannerBot may take, in venue ticks. Below this the ATR bracket quantises
    /// onto the entry price and the position stops out on the next candle — a distance the venue cannot
    /// represent is not a stop. Eight ticks leaves the quantisation error under ~12% of the stop.
    /// </summary>
    public int ScannerMinimumStopTicks { get; init; } = 8;

    /// <summary>
    /// The daily portfolio book written by the ML side's portfolio worker. Empty means portfolio bots hold
    /// what they have and open nothing.
    /// </summary>
    public string? PortfolioBookPath { get; init; }
}
