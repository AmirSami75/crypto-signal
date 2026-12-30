using CryptoSignal.Api.Domain.Enums.Trading;

namespace CryptoSignal.Api.Application.DTOs.Trading;

/// <summary>The first page's one read: what the portfolio bots hold and have earned right now.</summary>
/// <remarks><c>NetPnl = OpenPnl + ClosedPnl - Fees</c>; the first two are price movement alone.</remarks>
public sealed record PortfolioLiveDto(
    DateTime GeneratedAt,
    bool PricesLive,
    DateTime? StartedAt,
    decimal Capital,
    decimal NetPnl,
    decimal OpenPnl,
    decimal ClosedPnl,
    decimal Fees,
    int ClosedTrades,
    int Wins,
    decimal LongNotional,
    decimal ShortNotional,
    string? BookDay,
    decimal? BtcPrice,
    IReadOnlyList<PortfolioLiveBotDto> Bots,
    IReadOnlyList<PortfolioAlertDto> Alerts,
    IReadOnlyList<PortfolioEventDto> Events,
    IReadOnlyList<PortfolioEquityDto> Equity);

/// <summary>One bot and the position it holds; every position field is null while it holds none.</summary>
public sealed record PortfolioLiveBotDto(
    Guid Id, string Name, BotStatus Status, string? Symbol, TradeDirection? Direction,
    decimal? EntryPrice, decimal? Price, decimal? Notional, decimal? Pnl);

public enum PortfolioAlertCode
{
    PricesStale = 1,
    BookMissing = 2,
    BookExpired = 3,
    BotFaulted = 4,
    BotBlocked = 5,
    BotSilent = 6,
    NoStopLoss = 7,
    HoldingWhileStopped = 8,
}

public sealed record PortfolioAlertDto(PortfolioAlertCode Code, Guid? BotId = null, string? BotName = null, string? Detail = null);

/// <summary>A position that opened, or closed when <see cref="CloseReason"/> is set.</summary>
public sealed record PortfolioEventDto(
    DateTime At, Guid BotId, string BotName, string Symbol, TradeDirection Direction,
    decimal Notional, PositionCloseReason? CloseReason, decimal? Pnl);

public sealed record PortfolioEquityDto(DateTime At, decimal NetPnl, decimal BtcPrice);
