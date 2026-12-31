using CryptoSignal.Infra.Base.Entity;

namespace CryptoSignal.Api.Domain.Models.Trading;

/// <summary>
/// One bot's claim on one scanner proposal.
/// </summary>
/// <remarks>
/// A fleet of scanner bots shares a single proposal pool. The claim used to live on the signal itself
/// (<see cref="ScannerSignal.TakenByBotId"/>), which allowed exactly one bot per proposal — with forty
/// bots scanning the same pass, every bot but the first found nothing to do. A claim here is per
/// (signal, bot): the unique index refuses a second claim by the same bot while leaving every other
/// bot free to take the same idea through its own risk envelope. <see cref="ScannerSignal.TakenByBotId"/>
/// is kept as a first-claimer marker for the scanner screen.
/// </remarks>
public sealed class ScannerSignalClaim : BaseEntity
{
    /// <summary>The claimed <see cref="ScannerSignal"/>.</summary>
    public Guid ScannerSignalId { get; init; }

    /// <summary>The bot that claimed it.</summary>
    public Guid BotId { get; init; }

    /// <summary>UTC time of the claim.</summary>
    public DateTime ClaimedAt { get; init; } = DateTime.UtcNow;
}
