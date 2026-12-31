using CryptoSignal.Api.Domain.Models.Trading;
using CryptoSignal.Infra.Base.DB;
using Microsoft.EntityFrameworkCore;
using Microsoft.EntityFrameworkCore.Metadata.Builders;

namespace CryptoSignal.Api.Adapter.Persistence.EntityConfigurations.Trading;

/// <summary>
/// Configuration for <see cref="ScannerSignalClaim"/> — the per-bot claim on a scanner proposal.
/// </summary>
/// <remarks>
/// The unique index over (ScannerSignalId, BotId) is the schema half of the claim: two ticks of the
/// same bot racing for one proposal both reach the insert, and the index refuses the loser. It does
/// not stop a second bot from claiming the same proposal — that is the point of the fleet.
/// </remarks>
public sealed class ScannerSignalClaimCfg : BaseEntityTypeConfiguration<ScannerSignalClaim>
{
    public override void Configure(EntityTypeBuilder<ScannerSignalClaim> builder)
    {
        base.Configure(builder);

        builder.HasKey(x => x.Id);
        builder.Property(x => x.Id)
            .ValueGeneratedOnAdd()
            .HasValueGenerator<GuidV7ValueGenerator>();

        builder.HasOne<ScannerSignal>()
            .WithMany()
            .HasForeignKey(x => x.ScannerSignalId)
            .OnDelete(DeleteBehavior.Restrict);

        builder.HasOne<TradingBot>()
            .WithMany()
            .HasForeignKey(x => x.BotId)
            .OnDelete(DeleteBehavior.Restrict);

        builder.HasIndex(x => new { x.ScannerSignalId, x.BotId })
            .IsUnique()
            .HasDatabaseName("UX_ScannerSignalClaims_Signal_Bot");

        builder.HasIndex(x => new { x.BotId, x.ClaimedAt })
            .HasDatabaseName("IX_ScannerSignalClaims_Bot_ClaimedAt");
    }
}
