using CryptoSignal.Api.Application.Trading.Abstractions;
using CryptoSignal.Api.Application.Trading.Instruments;
using CryptoSignal.Api.Application.Trading.Models;
using CryptoSignal.Api.Application.Trading.Portfolio;
using CryptoSignal.Api.Domain.Enums.Trading;
using CryptoSignal.Api.Domain.Models.Trading;
using Microsoft.EntityFrameworkCore;

namespace CryptoSignal.Api.Application.Trading.Execution;

public sealed partial class BotTickExecutor
{
    /// <summary>
    /// Step 4 for a portfolio bot: keep, close or open one coin of the day's book. Whatever it decides walks
    /// the same intent, risk and placement path as every other bot.
    /// </summary>
    private async Task<TickOutcome> RunPortfolioBotAsync(
        TradingBot bot,
        IReadOnlyList<MarketCandleData> window,
        DateTime candleOpenTime,
        BotPosition? openPosition,
        string correlationId,
        CancellationToken cancellationToken)
    {
        TickOutcome Hold(string message) => new(TickResult.Hold, correlationId, Message: message);

        if (openPosition is not null)
        {
            var venueOwnsBracket = options.Value.VenueBracketOrders
                                   && brokers.Resolve(bot.OperatingMode, bot.Venue) is IProtectiveOrderBroker
                                   && openPosition is { TakeProfitPrice: not null, StopLossPrice: not null };
            if (await EvaluateScannerExitAsync(
                    bot, openPosition, candleOpenTime, correlationId, venueOwnsBracket, cancellationToken) is { } exit)
            {
                return await ActOnDecisionAsync(
                    bot, exit.Decision, exit.Action, openPosition, window, correlationId, candleOpenTime,
                    cancellationToken);
            }
        }

        var (book, problem) = await portfolioBook.ReadAsync(cancellationToken);
        if (book is null || book.ValidUntil <= DateTimeOffset.UtcNow)
        {
            // An old book opens nothing and closes nothing: the position keeps its bracket until there is news.
            return Hold(problem ?? $"the portfolio book of {book!.Day} expired at {book.ValidUntil:O}");
        }

        if (openPosition is not null)
        {
            if (PortfolioSlot.ExitReason(bot, openPosition, book) is not { } reason)
                return Hold($"the {book.Day} book keeps {openPosition.Symbol}");

            var closing = PortfolioDecision(
                bot, book, BotDecisionAction.Close, openPosition.Symbol, openPosition.Direction, reason,
                openPosition.LastMarkPrice ?? openPosition.AverageEntryPrice, openPosition.TakeProfitPrice,
                openPosition.StopLossPrice, candleOpenTime, correlationId);
            await decisions.AddAsync(closing, saveNow: true, cancellationToken);
            return await ActOnDecisionAsync(
                bot, closing, BotDecisionAction.Close, openPosition, window, correlationId, candleOpenTime,
                cancellationToken);
        }

        if (await PickPortfolioCoinAsync(bot, book, cancellationToken) is not { } target)
            return Hold($"the {book.Day} book has no free coin for this bot");

        decimal price;
        try
        {
            price = (await marketData.Resolve(bot.Venue)
                .GetClosedCandlesAsync(target.Symbol, bot.Interval, 2, cancellationToken))[^1].Close;
        }
        catch (Exception exception) when (exception is not OperationCanceledException)
        {
            return Hold($"{target.Symbol} entry price unavailable: {exception.Message}");
        }

        // shortcut: the bot waits on a coin whose venue price is off instead of taking the next one, so the
        // slot stays empty; price the whole list up front if the testnet makes this common.
        if (Math.Abs(price / target.Price - 1m) > PortfolioSlot.MaxPriceGap)
            return Hold($"{target.Symbol} trades at {price} here but closed at {target.Price} on the real market");

        var side = PortfolioSlot.Side(target);
        var (takeProfit, stopLoss) = PortfolioSlot.Levels(book, side, price);
        var opening = PortfolioDecision(
            bot, book, BotDecisionAction.Open, target.Symbol, side, "portfolio_target",
            price, takeProfit, stopLoss, candleOpenTime, correlationId);
        opening.Warning = $"{book.Day} book weight {target.Weight:P2}";
        await decisions.AddAsync(opening, saveNow: true, cancellationToken);
        return await ActOnDecisionAsync(
            bot, opening, BotDecisionAction.Open, null, window, correlationId, candleOpenTime, cancellationToken,
            PortfolioSlot.Notional(bot, book, target));
    }

    /// <summary>The heaviest coin that is free, tradable here, and not another idle bot's to take.</summary>
    private async Task<PortfolioTarget?> PickPortfolioCoinAsync(
        TradingBot bot, PortfolioBook book, CancellationToken cancellationToken)
    {
        var barredSince = DateTime.UtcNow - PortfolioSlot.BarredFor;
        var peers = (await bots.TableNoTracking
                .Where(b => b.OperatingMode == bot.OperatingMode && b.Venue == bot.Venue)
                .ToListAsync(cancellationToken))
            .Where(b => ConnectionSymbolGuard.SharesExchangeConnection(bot, b))
            .ToDictionary(b => b.Id);
        var rows = await positions.TableNoTracking
            .Where(p => p.OperatingMode == bot.OperatingMode
                        && (p.Status == PositionStatus.Open || p.ClosedAt >= barredSince))
            .Select(p => new { p.BotId, p.Symbol, p.Status, p.CloseReason })
            .ToListAsync(cancellationToken);
        rows.RemoveAll(p => !peers.ContainsKey(p.BotId));

        var holding = rows.Where(p => p.Status == PositionStatus.Open).Select(p => p.BotId).ToHashSet();
        var idle = peers.Values
            .Where(b => b is { Kind: BotKind.Portfolio, Status: BotStatus.Active } && !holding.Contains(b.Id))
            .Select(b => b.Id);

        var taken = rows
            .Where(p => p.Status == PositionStatus.Open
                        || (peers[p.BotId].Kind == BotKind.Portfolio
                            && p.CloseReason is PositionCloseReason.StopLossTouched
                                or PositionCloseReason.TakeProfitTouched or PositionCloseReason.Unprotected))
            .Select(p => p.Symbol)
            .ToHashSet(StringComparer.OrdinalIgnoreCase);

        var free = new List<PortfolioTarget>();
        foreach (var target in book.Targets)
        {
            if (taken.Contains(target.Symbol)
                || (target.Weight < 0m && !bot.AllowShort)
                || !riskLimits.Value.AllowedSymbols.Contains(target.Symbol, StringComparer.OrdinalIgnoreCase))
                continue;

            try
            {
                var rules = await instrumentRules.GetRulesAsync(bot.Venue, target.Symbol, cancellationToken);
                var quantity = rules.QuantizeQuantity(PortfolioSlot.Notional(bot, book, target) / target.Price);
                if (rules.IsTradable && quantity >= rules.MinQuantity && quantity > 0m
                    && quantity * target.Price >= rules.MinNotional)
                    free.Add(target);
            }
            catch (InstrumentRulesUnavailableException)
            {
                // Not listed on this venue: the testnet carries fewer coins than the real market.
            }
        }

        return PortfolioSlot.Pick(bot.Id, idle, free);
    }

    private static StrategyDecision PortfolioDecision(
        TradingBot bot, PortfolioBook book, BotDecisionAction action, string symbol, TradeDirection side, string reason,
        decimal price, decimal? takeProfit, decimal? stopLoss, DateTime candleOpenTime, string correlationId) => new()
    {
        BotId = bot.Id,
        OperatingMode = bot.OperatingMode,
        Symbol = symbol,
        Interval = bot.Interval,
        CandleOpenTime = candleOpenTime,
        CandleWindowDigest = string.Empty,
        Action = action,
        Direction = side,
        ReasonCode = reason,
        // A rule, not a forecast: there is no probability to report.
        Confidence = 1d,
        LongConfidence = side == TradeDirection.Long ? 1d : 0d,
        ShortConfidence = side == TradeDirection.Short ? 1d : 0d,
        EntryPrice = price,
        TakeProfitPrice = takeProfit,
        StopLossPrice = stopLoss,
        ModelId = "portfolio",
        ModelVersion = book.Rule,
        EngineRequestId = correlationId,
    };
}
