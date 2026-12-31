using CryptoSignal.Api.Domain.Enums.Trading;

namespace CryptoSignal.Api.Application.DTOs.Trading;

/// <summary>The fleet strip: how many bots are where, and what the whole book is worth right now.</summary>
public sealed record FleetTotalsDto
{
    public int Bots { get; init; }
    public int Active { get; init; }
    public int Holding { get; init; }
    public int Faulted { get; init; }
    public int OpenPositions { get; init; }
    public decimal OpenNotional { get; init; }
    public decimal RealizedToday { get; init; }
    public decimal RealizedLifetime { get; init; }
    public int ClosedTrades { get; init; }
    public int Wins { get; init; }

    /// <summary>Wins / closed trades, 0..1. Zero when nothing has closed.</summary>
    public decimal WinRate { get; init; }
}

/// <summary>One open position as the fleet wall shows it.</summary>
public sealed record FleetPositionDto
{
    public string Symbol { get; init; } = string.Empty;
    public TradeDirection Direction { get; init; }
    public decimal EntryPrice { get; init; }
    public decimal Quantity { get; init; }
    public decimal EntryNotional { get; init; }
    public decimal? UnrealizedPnl { get; init; }
    public decimal? TakeProfitPrice { get; init; }
    public decimal? StopLossPrice { get; init; }
    public DateTime OpenedAt { get; init; }
    public int BarsHeld { get; init; }
}

/// <summary>The last decision one bot wrote — the bot's "mood" on the wall.</summary>
public sealed record FleetDecisionDto
{
    public DateTime At { get; init; }
    public string Symbol { get; init; } = string.Empty;
    public BotDecisionAction Action { get; init; }
    public TradeDirection Direction { get; init; }
    public double Confidence { get; init; }
    public double ExpectedValue { get; init; }
    public string ReasonCode { get; init; } = string.Empty;
}

/// <summary>One tile on the god's-eye wall.</summary>
public sealed record FleetBotDto
{
    public Guid Id { get; init; }
    public string Name { get; init; } = string.Empty;
    public string Symbol { get; init; } = string.Empty;
    public string Interval { get; init; } = string.Empty;
    public BotKind Kind { get; init; }
    public BotStatus Status { get; init; }
    public string? StatusReason { get; init; }
    public OperatingMode OperatingMode { get; init; }
    public double MinimumConfidence { get; init; }
    public decimal? TakeProfitAtrMultiple { get; init; }
    public decimal? StopLossAtrMultiple { get; init; }
    public int MaxHoldingPeriods { get; init; }
    public int CadenceSeconds { get; init; }
    public decimal QuoteNotionalPerTrade { get; init; }
    public int Leverage { get; init; }
    public DateTime? LastTickAt { get; init; }
    public DateTime? FaultedAt { get; init; }
    public bool BlockedByKillSwitch { get; init; }
    public int OpenPositions { get; init; }
    public decimal RealizedPnl { get; init; }
    public decimal RealizedToday { get; init; }
    public int ClosedTrades { get; init; }
    public int Wins { get; init; }
    public FleetPositionDto? Position { get; init; }
    public FleetDecisionDto? LastDecision { get; init; }
}

/// <summary>One row of the shared knowledge board: what the fleet remembers about a market.</summary>
public sealed record FleetKnowledgeRowDto
{
    public string Symbol { get; init; } = string.Empty;
    public int ClosedTrades { get; init; }
    public int Wins { get; init; }
    public decimal WinRate { get; init; }
    public decimal NetPnl { get; init; }
    public int OpenNow { get; init; }
    public DateTime? LastClosedAt { get; init; }
    public bool RecentLoss { get; init; }

    /// <summary>The ranking weight every bot multiplies a proposal's score by.</summary>
    public double Multiplier { get; init; }
}

/// <summary>One line of the live decision feed.</summary>
public sealed record FleetFeedItemDto
{
    public DateTime At { get; init; }
    public Guid BotId { get; init; }
    public string BotName { get; init; } = string.Empty;
    public string Symbol { get; init; } = string.Empty;
    public BotDecisionAction Action { get; init; }
    public TradeDirection Direction { get; init; }
    public double Confidence { get; init; }
    public double ExpectedValue { get; init; }
    public string ReasonCode { get; init; } = string.Empty;
}

/// <summary>One day of the fleet's cumulative realised P&amp;L curve.</summary>
public sealed record FleetEquityPointDto
{
    public DateTime Day { get; init; }
    public decimal DailyPnl { get; init; }
    public decimal CumulativePnl { get; init; }
    public int Trades { get; init; }
}

/// <summary>One decision on the manifold: confidence × expected value × time, coloured by action.</summary>
public sealed record FleetManifoldPointDto
{
    public DateTime At { get; init; }
    public Guid BotId { get; init; }
    public string Symbol { get; init; } = string.Empty;
    public BotDecisionAction Action { get; init; }
    public TradeDirection Direction { get; init; }
    public double Confidence { get; init; }
    public double ExpectedValue { get; init; }
}

/// <summary>Everything the god's-eye fleet wall needs, in one read.</summary>
public sealed record FleetOverviewDto
{
    public DateTime GeneratedAt { get; init; }
    public OperatingMode OperatingMode { get; init; }
    public FleetTotalsDto Totals { get; init; } = new();
    public IReadOnlyList<FleetBotDto> Bots { get; init; } = [];
    public IReadOnlyList<FleetKnowledgeRowDto> Knowledge { get; init; } = [];
    public IReadOnlyList<FleetFeedItemDto> Feed { get; init; } = [];

    /// <summary>Daily cumulative realised P&amp;L across the fleet (oldest first).</summary>
    public IReadOnlyList<FleetEquityPointDto> Equity { get; init; } = [];

    /// <summary>The newest decisions across the fleet (oldest first) for the decision manifold.</summary>
    public IReadOnlyList<FleetManifoldPointDto> Manifold { get; init; } = [];
}
