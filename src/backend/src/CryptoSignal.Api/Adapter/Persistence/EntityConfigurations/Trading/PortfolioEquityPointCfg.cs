using CryptoSignal.Api.Domain.Models.Trading;
using CryptoSignal.Infra.Base.DB;
using Microsoft.EntityFrameworkCore;
using Microsoft.EntityFrameworkCore.Metadata.Builders;

namespace CryptoSignal.Api.Adapter.Persistence.EntityConfigurations.Trading;

public sealed class PortfolioEquityPointCfg : BaseEntityTypeConfiguration<PortfolioEquityPoint>
{
    public override void Configure(EntityTypeBuilder<PortfolioEquityPoint> builder)
    {
        base.Configure(builder);

        builder.HasKey(x => x.Id);
        builder.Property(x => x.Id)
            .ValueGeneratedOnAdd()
            .HasValueGenerator<GuidV7ValueGenerator>();

        builder.HasIndex(x => x.At).HasDatabaseName("IX_PortfolioEquityPoints_At");
    }
}
