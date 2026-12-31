using CryptoSignal.Infra.Base.Auth;
using Microsoft.AspNetCore.Authorization;
using Microsoft.AspNetCore.SignalR;

namespace CryptoSignal.Api.API.Hubs;

/// <summary>
/// The fleet's realtime channel. Clients do not invoke anything: the server pushes the whole
/// <c>FleetOverview</c> snapshot through a <c>fleet</c> message every few seconds while anyone is
/// connected (<see cref="CryptoSignal.Api.Application.Trading.Fleet.FleetStreamService"/>).
/// </summary>
/// <remarks>
/// Authenticated like every API call — the browser WebSocket cannot set an Authorization header, so
/// the JWT rides the <c>access_token</c> query parameter, which the bearer handler accepts for
/// <c>/hubs</c> only. The REST fleet read is gated by the Bot.Get permission; only a super admin
/// holds it in this deployment, and a non-owner connection is aborted rather than streamed the whole
/// book. The page falls back to polling when the socket is refused.
/// </remarks>
[Authorize]
public sealed class FleetHub : Hub
{
    private static int _connections;

    /// <summary>Live connections, used by the broadcaster to skip snapshots nobody is listening to.</summary>
    public static int Connections => Volatile.Read(ref _connections);

    public override async Task OnConnectedAsync()
    {
        var superAdmin = Context.User?.FindFirst(CryptoSignalClaimTypes.IsSuperAdminUser)?.Value;
        if (!string.Equals(superAdmin, "True", StringComparison.OrdinalIgnoreCase))
        {
            Context.Abort();
            return;
        }

        Context.Items["fleet"] = true;
        Interlocked.Increment(ref _connections);
        await base.OnConnectedAsync();
    }

    public override async Task OnDisconnectedAsync(Exception? exception)
    {
        if (Context.Items.ContainsKey("fleet"))
            Interlocked.Decrement(ref _connections);

        await base.OnDisconnectedAsync(exception);
    }
}
