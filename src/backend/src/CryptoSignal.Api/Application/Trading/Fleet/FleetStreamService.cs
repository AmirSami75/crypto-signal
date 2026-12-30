using CryptoSignal.Api.API.Hubs;
using Microsoft.AspNetCore.SignalR;

namespace CryptoSignal.Api.Application.Trading.Fleet;

/// <summary>
/// Pushes the fleet snapshot to every connected <see cref="FleetHub"/> client every couple of seconds.
/// </summary>
/// <remarks>
/// The snapshot is built by the same <see cref="IFleetOverviewService"/> the REST read uses, inside a
/// fresh scope per tick, so the push and the pull can never disagree about what the fleet looked like.
/// With nobody connected the loop does no work at all — the wall is the only consumer.
/// </remarks>
public sealed class FleetStreamService(
    IServiceScopeFactory scopeFactory,
    IHubContext<FleetHub> hub,
    ILogger<FleetStreamService> logger) : BackgroundService
{
    /// <summary>Push cadence. Fast enough to feel live, slow enough that forty ticks do not spam.</summary>
    public static readonly TimeSpan Period = TimeSpan.FromSeconds(2.5);

    protected override async Task ExecuteAsync(CancellationToken stoppingToken)
    {
        using var timer = new PeriodicTimer(Period);

        while (!stoppingToken.IsCancellationRequested)
        {
            try
            {
                if (FleetHub.Connections > 0)
                {
                    using var scope = scopeFactory.CreateScope();
                    var overview = scope.ServiceProvider.GetRequiredService<IFleetOverviewService>();
                    var snapshot = await overview.BuildAsync(null, stoppingToken);

                    await hub.Clients.All.SendAsync("fleet", snapshot, stoppingToken);
                }
            }
            catch (OperationCanceledException) when (stoppingToken.IsCancellationRequested)
            {
                break;
            }
            catch (Exception exception)
            {
                // A failed broadcast is a missed frame, not a dead loop.
                logger.LogError(exception, "Fleet stream broadcast failed");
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

        logger.LogInformation("Fleet stream stopped");
    }
}
