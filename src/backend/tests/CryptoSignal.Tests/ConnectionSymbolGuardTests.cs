using Xunit;
using CryptoSignal.Api.Application.Trading.Execution;
using CryptoSignal.Api.Domain.Enums.Trading;
using CryptoSignal.Api.Domain.Models.Trading;

namespace CryptoSignal.Tests;

/// <summary>
/// The entry guard that serialises one symbol per shared exchange connection: several fleet bots on
/// one connection opened BIGTIMEUSDT together on 2026-12-27 and the venue held one net position.
/// </summary>
public sealed class ConnectionSymbolGuardTests
{
    private static readonly Guid ConnectionA = Guid.Parse("01a1fd0f-88d0-73bc-9f5d-ad941c9155e0");
    private static readonly Guid ConnectionB = Guid.Parse("01a1fd0f-9999-73bc-9f5d-ad941c9155e0");

    private static TradingBot MakeBot(string name, Guid connectionId, string symbol = "BIGTIMEUSDT") => new()
    {
        Id = Guid.CreateVersion7(),
        Name = name,
        Symbol = symbol,
        Interval = "5m",
        Venue = MarketVenue.BinanceFuturesTestnet,
        OperatingMode = OperatingMode.Sandbox,
        ExchangeConnectionId = connectionId,
    };

    private static BotPosition MakePosition(
        TradingBot bot,
        string symbol = "BIGTIMEUSDT",
        PositionStatus status = PositionStatus.Open,
        TradeDirection direction = TradeDirection.Long) => new()
    {
        Id = Guid.CreateVersion7(),
        BotId = bot.Id,
        OperatingMode = bot.OperatingMode,
        Venue = bot.Venue,
        Symbol = symbol,
        Direction = direction,
        Status = status,
        Quantity = 1908m,
        AverageEntryPrice = 0.00524m,
    };

    [Fact]
    public void Skips_a_new_entry_when_another_bot_holds_the_symbol_on_the_same_connection()
    {
        var holder = MakeBot("fleet-16", ConnectionA);
        var candidate = MakeBot("fleet-10", ConnectionA);
        var held = MakePosition(holder, direction: TradeDirection.Short);

        var conflict = ConnectionSymbolGuard.DescribeConflict(
            candidate, "bigtimeusdt", new[] { (holder, held) });

        Assert.NotNull(conflict);
        Assert.Contains("BIGTIMEUSDT", conflict, StringComparison.OrdinalIgnoreCase);
        Assert.Contains("fleet-16", conflict, StringComparison.Ordinal);
        Assert.Contains("one position per (connection, symbol)", conflict, StringComparison.OrdinalIgnoreCase);
    }

    [Fact]
    public void Allows_the_entry_when_the_existing_position_is_on_a_different_connection()
    {
        var holder = MakeBot("fleet-16", ConnectionA);
        var candidate = MakeBot("other-account", ConnectionB);

        var conflict = ConnectionSymbolGuard.DescribeConflict(
            candidate, "BIGTIMEUSDT", new[] { (holder, MakePosition(holder)) });

        Assert.Null(conflict);
    }

    [Fact]
    public void Allows_the_entry_on_a_different_symbol()
    {
        var holder = MakeBot("fleet-16", ConnectionA);
        var candidate = MakeBot("fleet-10", ConnectionA);
        var held = MakePosition(holder, symbol: "SKYAIUSDT");

        var conflict = ConnectionSymbolGuard.DescribeConflict(
            candidate, "BIGTIMEUSDT", new[] { (holder, held) });

        Assert.Null(conflict);
    }

    [Fact]
    public void Ignores_closed_positions_and_the_candidates_own_position()
    {
        var candidate = MakeBot("fleet-10", ConnectionA);
        var holder = MakeBot("fleet-16", ConnectionA);

        var closed = ConnectionSymbolGuard.DescribeConflict(
            candidate, "BIGTIMEUSDT",
            new[] { (holder, MakePosition(holder, status: PositionStatus.Closed)) });
        var own = ConnectionSymbolGuard.DescribeConflict(
            candidate, "BIGTIMEUSDT",
            new[] { (candidate, MakePosition(candidate)) });

        Assert.Null(closed);
        Assert.Null(own);
    }

    [Fact]
    public void Ignores_a_position_in_another_operating_mode()
    {
        var holder = MakeBot("paper-bot", ConnectionA);
        holder.OperatingMode = OperatingMode.Paper;
        var candidate = MakeBot("fleet-10", ConnectionA);

        var conflict = ConnectionSymbolGuard.DescribeConflict(
            candidate, "BIGTIMEUSDT", new[] { (holder, MakePosition(holder)) });

        Assert.Null(conflict);
    }

    [Fact]
    public void Treats_two_unpinned_bots_on_the_same_venue_as_sharing_the_venue_connection()
    {
        var holder = MakeBot("fleet-16", ConnectionA);
        holder.ExchangeConnectionId = null;
        var candidate = MakeBot("fleet-10", ConnectionA);
        candidate.ExchangeConnectionId = null;

        var conflict = ConnectionSymbolGuard.DescribeConflict(
            candidate, "BIGTIMEUSDT", new[] { (holder, MakePosition(holder)) });

        Assert.NotNull(conflict);
    }
}
