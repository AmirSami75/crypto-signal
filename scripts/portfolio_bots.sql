-- Creates the forty portfolio bots, all Paused, for the owner and exchange connection of an existing bot.
-- Running it again adds nothing. Starting them is a person's decision, on the dashboard's portfolio page.
--
--   psql -v ON_ERROR_STOP=1 -v mode=2 -v prefix=portfolio -v budget=100 -f portfolio_bots.sql
--
-- mode: 1 paper, 2 sandbox. budget: USDT per bot; the portfolio's capital is forty times this, so keep
-- 40 x budget under the demo account's balance.
INSERT INTO "TradingBots" (
    "Id", "Name", "Description", "Symbol", "Interval", "Venue", "OperatingMode", "Kind", "Status", "StatusReason",
    "TakeProfitPercent", "StopLossPercent", "AllowShort", "Leverage", "QuoteNotionalPerTrade", "MinimumConfidence",
    "MaxHoldingPeriods", "CadenceSeconds", "MaxOrderNotional", "MaxPositionNotional", "MaxDailyLoss", "MaxDrawdown",
    "MaxConcurrentPositions", "MaxOrdersPerDay", "MaxConsecutiveFailures", "MaxSlippageBps",
    "ExchangeConnectionId", "UserCreatedId", "UserCreatedName", "CreatedAt", "IsDeleted")
SELECT gen_random_uuid(), :'prefix' || '-' || lpad(n::text, 2, '0'), 'One slot of the daily portfolio book blend40-v1',
    '*', '5m', source."Venue", :mode, 2, 3, 'Waiting for an operator to start it',
    -- The percentages are unused by portfolio bots, which take their levels from the book, but must be positive.
    200, 80, true, 1, :budget, 0,
    0, 60, 4 * :budget, 5 * :budget, :budget, 4 * :budget,
    1, 24, 5, 50,
    source."ExchangeConnectionId", source."UserCreatedId", source."UserCreatedName", now(), false
FROM generate_series(1, 40) AS n
CROSS JOIN (
    SELECT * FROM "TradingBots"
    WHERE "Kind" = 1 AND "OperatingMode" = 2 AND "ExchangeConnectionId" IS NOT NULL AND NOT "IsDeleted"
    ORDER BY "CreatedAt" LIMIT 1) AS source
WHERE NOT EXISTS (
    SELECT 1 FROM "TradingBots" b
    WHERE b."Name" = :'prefix' || '-' || lpad(n::text, 2, '0') AND NOT b."IsDeleted");
