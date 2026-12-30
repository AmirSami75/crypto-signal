using CryptoSignal.Api.Application.Trading.Abstractions;
using CryptoSignal.Api.Application.Trading.Audit;
using CryptoSignal.Api.Domain.Enums.Trading;
using CryptoSignal.Api.Domain.Models.Trading;
using CryptoSignal.Infra.Base.DB.AbstractRepo;
using Microsoft.EntityFrameworkCore;
using Microsoft.Extensions.Options;

namespace CryptoSignal.Api.Application.Trading.Execution;

/// <summary>
/// Watches for faulted bots and restarts them, within a policy that cannot undo an operator or trade
/// through an unknown order.
/// </summary>
/// <remarks>
/// <para>
/// The scheduler only ever looks at <see cref="BotStatus.Active"/> bots, so a fault is terminal until a
/// human notices. Nothing noticed on 2026-11-23 (seven days) or on 2026-11-30 (eighteen hours, during
/// which a position the venue had already stopped out sat on the books as open and blocked every new
/// entry). This service is the missing half of the fault policy: it stops, waits, and starts again.
/// </para>
/// <para>
/// It never places, cancels or closes anything, never resets a position, and never edits a bot's
/// configuration — it flips <see cref="TradingBot.Status"/> back to Active and writes an audit row saying
/// who did it and why. Everything that happens next is the ordinary tick, including the reconciliation
/// that settles whatever the venue did while the bot was down.
/// </para>
/// <para>
/// The decision itself is <see cref="BotRecoveryPolicy"/>, a pure function, so the interesting refusals are
/// unit-tested rather than inferred from a running system.
/// </para>
/// </remarks>
public sealed class BotRecoveryService(
    IServiceScopeFactory scopeFactory,
    IOptions<AutoRecoveryOptions> recoveryOptions,
    IOptions<TradingOptions> tradingOptions,
    ILogger<BotRecoveryService> logger) : BackgroundService
{
    protected override async Task ExecuteAsync(CancellationToken stoppingToken)
    {
        var settings = recoveryOptions.Value;

        // Off unless configured, and pointless without the scheduler: the bot would come back Active and
        // nothing would ever evaluate it, which reads as "recovered" while trading nothing.
        if (!settings.Enabled)
        {
            logger.LogInformation(
                "Auto-recovery is disabled (Trading:AutoRecovery:Enabled = false). A faulted bot stays faulted until an operator restarts it.");
            return;
        }

        if (!tradingOptions.Value.SchedulerEnabled)
        {
            logger.LogInformation(
                "Auto-recovery is idle because the scheduler is disabled — restarting a bot nothing evaluates would be theatre.");
            return;
        }

        logger.LogInformation(
            "Auto-recovery started: delay {Delay}s, at most {Max} attempt(s) per {Window}min, modes={Modes}, every {Interval}s",
            settings.DelaySeconds, settings.MaxAttemptsPerWindow, settings.WindowMinutes,
            string.Join(",", ResolveModes(settings)), settings.IntervalSeconds);

        using var timer = new PeriodicTimer(TimeSpan.FromSeconds(Math.Max(5, settings.IntervalSeconds)));

        while (!stoppingToken.IsCancellationRequested)
        {
            try
            {
                await RunCycleAsync(stoppingToken);
            }
            catch (OperationCanceledException) when (stoppingToken.IsCancellationRequested)
            {
                break;
            }
            catch (Exception exception)
            {
                // Same rule as the scheduler: a supervising cycle that throws must not kill the supervisor.
                logger.LogError(exception, "Auto-recovery cycle failed");
            }

            try
            {
                await timer.WaitForNextTickAsync(stoppingToken);
            }
            catch (OperationCanceledException)
            {
                break;
            }
        }

        logger.LogInformation("Auto-recovery stopped");
    }

    /// <summary>
    /// The set of modes the supervisor may restart: the configured ones, deduplicated, or PAPER+SANDBOX
    /// when nothing is configured. LIVE only ever appears if someone names it explicitly.
    /// </summary>
    private static string[] ResolveModes(AutoRecoveryOptions settings)
    {
        var configured = settings.EnabledModes
            .Where(mode => !string.IsNullOrWhiteSpace(mode))
            .Select(mode => mode.Trim())
            .Distinct(StringComparer.OrdinalIgnoreCase)
            .ToArray();

        return configured.Length > 0 ? configured : ["PAPER", "SANDBOX"];
    }

    private async Task RunCycleAsync(CancellationToken cancellationToken)
    {
        var settings = recoveryOptions.Value;

        using var scope = scopeFactory.CreateScope();
        var bots = scope.ServiceProvider.GetRequiredService<IRepo<TradingBot>>();
        var intents = scope.ServiceProvider.GetRequiredService<IRepo<OrderIntent>>();
        var events = scope.ServiceProvider.GetRequiredService<IRepo<BotAuditEvent>>();
        var killSwitches = scope.ServiceProvider.GetRequiredService<IKillSwitchGuard>();
        var audit = scope.ServiceProvider.GetRequiredService<IBotAuditTrail>();
        var executor = scope.ServiceProvider.GetRequiredService<BotTickExecutor>();

        var faulted = await bots.Table
            .Where(b => b.Status == BotStatus.Faulted)
            .ToListAsync(cancellationToken);

        if (faulted.Count == 0)
            return;

        var now = DateTime.UtcNow;
        var windowStart = now.AddMinutes(-Math.Max(1, settings.WindowMinutes));
        var delay = TimeSpan.FromSeconds(Math.Max(0, settings.DelaySeconds));
        var maxAttempts = Math.Max(1, settings.MaxAttemptsPerWindow);
        var modes = ResolveModes(settings);

        foreach (var bot in faulted)
        {
            cancellationToken.ThrowIfCancellationRequested();

            try
            {
                var attempts = await events.TableNoTracking.CountAsync(
                    e => e.BotId == bot.Id
                         && e.EventType == BotAuditEventType.ConfigurationChanged
                         && e.OccurredAt >= windowStart
                         && e.Summary.StartsWith(BotRecoveryPolicy.AuditPrefix),
                    cancellationToken);

                var blocking = await killSwitches.GetBlockingAsync(bot, cancellationToken);

                // Ask the venue first, so an unknown order is resolved instead of parking the bot for good.
                if (blocking.Count == 0)
                    await executor.ReconcileAmbiguousAsync(bot.Id, cancellationToken);

                // The one fault that must never be restarted onto: the venue may or may not hold an order.
                var ambiguous = await intents.TableNoTracking.AnyAsync(
                    i => i.BotId == bot.Id && i.Status == OrderIntentStatus.Ambiguous,
                    cancellationToken);

                var decision = BotRecoveryPolicy.Decide(new RecoveryFacts(
                    Status: bot.Status,
                    FaultedAt: bot.FaultedAt,
                    Now: now,
                    Delay: delay,
                    AttemptsInWindow: attempts,
                    MaxAttemptsPerWindow: maxAttempts,
                    ModeEnabled: modes.Contains(
                        bot.OperatingMode.ToString(), StringComparer.OrdinalIgnoreCase),
                    SchedulerEnabled: tradingOptions.Value.SchedulerEnabled,
                    HasUnresolvedAmbiguousIntent: ambiguous,
                    BlockedByKillSwitch: blocking.Count > 0));

                if (!decision.Recover)
                {
                    logger.LogDebug(
                        "Bot {BotId} stays faulted: {Reason}", bot.Id, decision.Reason);
                    continue;
                }

                var faultReason = bot.StatusReason;
                bot.Status = BotStatus.Active;
                bot.StatusReason = null;
                await bots.UpdateAsync(bot, saveNow: true, cancellationToken);

                logger.LogWarning(
                    "Recovered faulted bot {BotId} ({Symbol}): {Reason}. Previous fault: {Fault}",
                    bot.Id, bot.Symbol, decision.Reason, faultReason ?? "(no reason recorded)");

                await audit.AppendAsync(
                    new BotAuditEntry(
                        Guid.CreateVersion7().ToString("N"),
                        BotAuditEventType.ConfigurationChanged,
                        bot.OperatingMode,
                        $"{BotRecoveryPolicy.AuditPrefix} restarted after a fault — {decision.Reason}. " +
                        $"Previous fault: {faultReason ?? "(no reason recorded)"}",
                        BotId: bot.Id,
                        Symbol: bot.Symbol,
                        ActorUserName: BotRecoveryPolicy.Actor,
                        Detail: new { decision.Reason, previousFault = faultReason, attemptsInWindow = attempts }),
                    cancellationToken);
            }
            catch (OperationCanceledException) when (cancellationToken.IsCancellationRequested)
            {
                throw;
            }
            catch (Exception exception)
            {
                // One unhappy bot must not stop the supervisor from reaching the others.
                logger.LogError(exception, "Auto-recovery could not evaluate bot {BotId}", bot.Id);
            }
        }
    }
}
