using CryptoSignal.Infra.Base.Entity;

namespace CryptoSignal.Api.Domain.Models.Trading;

/// <summary>What the portfolio bots had earned at one moment, measured at live prices. Never back-filled.</summary>
public class PortfolioEquityPoint : BaseEntity
{
    /// <summary>When it was measured, UTC.</summary>
    public DateTime At { get; set; }

    /// <summary>Open and closed P&amp;L since the portfolio started, after recorded fees.</summary>
    public decimal NetPnl { get; set; }

    /// <summary>Bitcoin's price on the same venue at the same moment.</summary>
    public decimal BtcPrice { get; set; }
}
