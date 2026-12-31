namespace CryptoSignal.Api.Application.Trading.Portfolio;

/// <summary>Writes one point of the portfolio's equity curve every five minutes, watched or not.</summary>
public sealed class PortfolioEquityRecorder(
    IServiceScopeFactory scopeFactory, ILogger<PortfolioEquityRecorder> logger) : BackgroundService
{
    private static readonly TimeSpan Period = TimeSpan.FromMinutes(5);

    protected override async Task ExecuteAsync(CancellationToken stoppingToken)
    {
        using var timer = new PeriodicTimer(Period);
        do
        {
            try
            {
                await using var scope = scopeFactory.CreateAsyncScope();
                await scope.ServiceProvider.GetRequiredService<IPortfolioLiveService>().RecordAsync(stoppingToken);
            }
            catch (Exception exception) when (!stoppingToken.IsCancellationRequested)
            {
                logger.LogError(exception, "A portfolio equity point could not be recorded");
            }
        } while (await timer.WaitForNextTickAsync(stoppingToken));
    }
}
