using System.Globalization;
using System.Net;
using System.Security.Cryptography;
using System.Text;
using System.Text.Json;
using Microsoft.Extensions.Options;
using CryptoSignal.Api.Application.Markers;
using CryptoSignal.Api.Application.Security;
using CryptoSignal.Api.Application.Options;
using CryptoSignal.Api.Application.Trading.Abstractions;
using CryptoSignal.Api.Application.Trading.MarketData;
using CryptoSignal.Api.Application.Trading.Models;
using CryptoSignal.Api.Domain.Enums.Trading;

namespace CryptoSignal.Api.Application.Trading.Brokers;

/// <summary>
/// USDT-margined futures broker for the Binance Futures testnet (<c>testnet.binancefuture.com</c>).
/// </summary>
/// <remarks>
/// <para>
/// Unlike <see cref="BinanceSpotBroker"/>, this adapter can open SHORT positions — a futures contract
/// is borrowed from the venue, not from the account's existing balance. It therefore honours both
/// <see cref="TradeDirection.Short"/> and <see cref="OrderSide.Sell"/> without arithmetic refusal.
/// The short gate lives upstream in the risk engine and in the operating-mode config, never
/// in the adapter: the adapter does what it is told.
/// </para>
/// <para>
/// <b>Leverage is explicit.</b> Before an opening order, the broker sends a set-leverage request
/// for the symbol. That call is idempotent (the venue dedupes on symbol) and is what makes the
/// bot's <c>Leverage</c> setting is auditable at the venue rather than just in the risk
/// snapshot. The leverage request and the order request carry separate client order ids suffixed
/// <c>:leverage</c>, so they never collide in the audit trail.
/// </para>
/// <para>
/// Futures balance reads return the USDT wallet balance from <c>/fapi/v2/balance</c>, not the
/// spot <c>/api/v3/account</c>. An empty or missing USDT entry resolves to zero (a known empty
/// account), which surfaces as a risk denial rather than a venue fault.
/// </para>
/// <para>
/// The order response shape differs from spot: futures returns <c>avgPrice</c>, <c>executedQty</c>,
/// <c>closePosition</c> and a position-side field set rather than the spot fill array. The broker
/// maps these into the same <see cref="BrokerPlacement"/> envelope.
/// </para>
/// </remarks>
public sealed class BinanceFuturesTestnetBroker(
    IHttpClientFactory httpClientFactory,
    IOptions<ExchangeOptions> options,
    ILogger<BinanceFuturesTestnetBroker> logger)
    : IBroker, IProtectiveOrderBroker, IScopedSvcMarker
{
    private readonly IHttpClientFactory _http = httpClientFactory;
    private readonly ExchangeOptions _options = options.Value;
    private readonly ILogger<BinanceFuturesTestnetBroker> _logger = logger;

    /// <inheritdoc/>
    public string Name => "binance-futures-testnet";

    /// <inheritdoc/>
    public MarketVenue Venue => MarketVenue.BinanceFuturesTestnet;

    /// <inheritdoc/>
    public bool Supports(OperatingMode mode, MarketVenue venue) =>
        mode == OperatingMode.Sandbox && venue == Venue;

    /// <inheritdoc/>
    public async Task<BrokerPlacement> PlaceAsync(
        BrokerOrderRequest request,
        VenueCredentials? credentials = null,
        CancellationToken cancellationToken = default)
    {
        var venueCreds = ResolveCredentials(credentials);
        if (venueCreds is not { HasCredentials: true })
            return Rejected(
                $"no API credentials are configured for {Venue}; set Exchange__{Venue}__ApiKey and " +
                $"Exchange__{Venue}__ApiSecret in the server environment");

        if (request.Leverage < 1)
            return Rejected("futures leverage must be at least 1x (use the bot's leverage setting)");

        if (!InstrumentRules.IsOnGrid(request.Quantity, request.Rules.StepSize)
            || request.Quantity < request.Rules.MinQuantity)
            return Rejected("quantity is not on the futures instrument grid");

        // Opening orders carry a position direction; a closing order carries the same direction with the
        // opposite side (the executor's shape). Both are valid here: positionSide names the book and side
        // says add-or-reduce. Refusing the opposite side refused every stop-loss exit on this venue
        // (2026-11-21, FETUSDT).

        // Set leverage is idempotent for the symbol and must succeed before an opening order.
        if (request.Direction is TradeDirection.Long or TradeDirection.Short)
        {
            var (leverageStatus, leverageBody, leverageHash) = await SendRawSignedWithHashAsync(
                HttpMethod.Post, "/fapi/v1/leverage",
                new[]
                {
                    new KeyValuePair<string, string>("symbol", request.Symbol.Trim().ToUpperInvariant()),
                    new KeyValuePair<string, string>("leverage", request.Leverage.ToString(CultureInfo.InvariantCulture)),
                },
                venueCreds, cancellationToken);

            if (leverageStatus != HttpStatusCode.OK)
            {
                var detail = DescribeError(leverageBody, leverageStatus);
                return leverageStatus >= HttpStatusCode.InternalServerError
                    ? Ambiguous($"the leverage request to {Venue} was ambiguous ({leverageStatus}): {detail}", leverageHash, Sha256(leverageBody))
                    : Rejected($"the leverage request to {Venue} was rejected ({leverageStatus}): {detail}", leverageHash, Sha256(leverageBody));
            }
        }

        var parameters = new List<KeyValuePair<string, string>>
        {
            new("symbol", request.Symbol.Trim().ToUpperInvariant()),
            new("side", request.Side == OrderSide.Buy ? "BUY" : "SELL"),
            new("type", MapOrderType(request.Type)),
            new("quantity", BinanceJson.Number(request.Quantity)),
            // Hedge-mode book selector. This adapter trades a Hedged account, where the server rejects
            // `reduceOnly` outright: positionSide + side already express "reduce the SHORT", and the side
            // opposite the position's direction is the close.
            new("positionSide", request.Direction switch
            {
                TradeDirection.Short => "SHORT",
                TradeDirection.Flat => "BOTH",
                _ => "LONG",
            }),
            new("newClientOrderId", request.ClientOrderId),
            new("newOrderRespType", "RESULT"),
        };

        if (request.Type != OrderType.Market)
        {
            var limitPrice = request.LimitPrice
                             ?? throw new InvalidOperationException(
                                 $"A {request.Type} order requires a limit price.");
            parameters.Add(new("price", BinanceJson.Number(limitPrice)));
            parameters.Add(new("timeInForce", MapTimeInForce(request.TimeInForce ?? TimeInForce.GoodTillCancel)));
        }

        // `takeProfit` / `stopLoss` are NOT parameters of /fapi/v1/order: the venue ignores them, so a
        // position opened through this adapter has no resting protection at all (verified 2026-11-22:
        // an open SHORT with `openOrders: []`). Sending them was a comment pretending to be a feature.
        // The bracket is enforced by the executor's exit evaluation until venue-side protective orders
        // are placed explicitly.

        return await SendSignedAsync(
            HttpMethod.Post, "/fapi/v1/order", parameters, venueCreds, request.ClientOrderId, cancellationToken);
    }

    /// <inheritdoc/>
    public async Task<BrokerPlacement> ReconcileAsync(
        string symbol,
        string clientOrderId,
        VenueCredentials? credentials = null,
        CancellationToken cancellationToken = default)
    {
        var venueCreds = ResolveCredentials(credentials);
        if (venueCreds is not { HasCredentials: true })
            return Rejected($"no API credentials are configured for {Venue}; the order cannot be reconciled");

        var parameters = new List<KeyValuePair<string, string>>
        {
            new("symbol", symbol.Trim().ToUpperInvariant()),
            new("origClientOrderId", clientOrderId),
        };
        return await SendSignedAsync(
            HttpMethod.Get, "/fapi/v1/order", parameters, venueCreds, clientOrderId, cancellationToken);
    }

    /// <inheritdoc/>
    public async Task<decimal?> GetAvailableBalanceAsync(
        string quoteAsset,
        VenueCredentials? credentials = null,
        CancellationToken cancellationToken = default)
    {
        var venueCreds = ResolveCredentials(credentials);
        if (venueCreds is not { HasCredentials: true })
            return null;

        try
        {
            // No params needed — the signed query builder appends recvWindow + timestamp automatically.
            var emptyParams = Array.Empty<KeyValuePair<string, string>>();
            var (status, body) = await SendRawSignedAsync(
                HttpMethod.Get, "/fapi/v2/balance", emptyParams, venueCreds, cancellationToken);

            if (status != HttpStatusCode.OK)
            {
                // A silent null here is the failure mode that looks exactly like dead keys from the
                // outside, and the risk engine turns it into "balance unknown". Name the status and a
                // body excerpt (never the signature) so an operator can tell a 401 from a 451 or a
                // rate limit without decrypting anything.
                _logger.LogWarning(
                    "BinanceFuturesTestnet balance read failed | status={Status} | body={Body}",
                    (int)status,
                    body.Length > 240 ? body[..240] : body);
                return null;
            }

            using var document = JsonDocument.Parse(body);
            // /fapi/v2/balance returns a plain array of asset balances (the account
            // object's "assets" shape is /fapi/v2/account). Accept both.
            var assets = document.RootElement.ValueKind == JsonValueKind.Array
                ? document.RootElement
                : document.RootElement.TryGetProperty("assets", out var nested)
                    && nested.ValueKind == JsonValueKind.Array
                    ? nested
                    : default(JsonElement?);

            if (assets is not { } assetList)
                return null;

            foreach (var asset in assetList.EnumerateArray())
            {
                var assetName = asset.TryGetProperty("asset", out var name) ? name.GetString() : null;
                if (!string.Equals(assetName, quoteAsset, StringComparison.OrdinalIgnoreCase))
                    continue;

                if (asset.TryGetProperty("balance", out var balanceElement)
                    && decimal.TryParse(balanceElement.GetString(), NumberStyles.Float, CultureInfo.InvariantCulture, out var balance))
                    return balance;
            }

            // The venue answered and does not list the USDT asset: a real zero, not an unknown.
            return 0m;
        }
        catch (Exception exception) when (exception is not OperationCanceledException)
        {
            _logger.LogWarning(exception, "{Venue} could not be asked for the {Asset} balance", Venue, quoteAsset);
            return null;
        }
    }


    // ── protective orders (the venue holds the bracket) ───────────────────────────

    /// <summary>
    /// Leaves a TAKE_PROFIT_MARKET and a STOP_MARKET resting for the position, both with
    /// <c>closePosition=true</c> so either one closes the whole thing without a quantity.
    /// </summary>
    /// <remarks>
    /// This is what makes the bracket real. Before it, the only exit was a market order fired from the
    /// candle that showed the level had been breached — the fill landed several ticks past the level, and
    /// the same geometry that simulates at 47% wins realized 18% live (2026-11-22).
    /// </remarks>
    public async Task<ProtectiveBracket> PlaceBracketAsync(
        ProtectiveBracketRequest request,
        VenueCredentials? credentials = null,
        CancellationToken cancellationToken = default)
    {
        var venueCreds = ResolveCredentials(credentials);
        if (venueCreds is not { HasCredentials: true })
            return new ProtectiveBracket(false, null, null, "no credentials configured");

        var closeSide = request.Direction == TradeDirection.Long ? "SELL" : "BUY";
        var positionSide = request.Direction == TradeDirection.Long ? "LONG" : "SHORT";
        var stamp = DateTimeOffset.UtcNow.ToUnixTimeMilliseconds();

        // Truncating, not rounding: a stop must never be widened by the grid (see InstrumentRules).
        decimal OnGrid(decimal price) => request.TickSize <= 0m
            ? price
            : decimal.Truncate(price / request.TickSize) * request.TickSize;

        var takeProfitPrice = OnGrid(request.TakeProfitPrice);
        var stopLossPrice = OnGrid(request.StopLossPrice);

        async Task<(string? Id, string? Error)> Send(string type, decimal stopPrice, string prefix)
        {
            // Conditional orders left /fapi/v1/order (it answers -4120 "not supported for this endpoint,
            // use the Algo Order API") and closePosition+limit variants are refused with -4136, so the
            // resting bracket has to be a CONDITIONAL algo order with a triggerPrice. Verified against
            // the live testnet 2026-11-22: /fapi/v1/algoOrder answers with an algoId.
            var parameters = new List<KeyValuePair<string, string>>
            {
                new("algoType", "CONDITIONAL"),
                new("symbol", request.Symbol.Trim().ToUpperInvariant()),
                new("side", closeSide),
                new("positionSide", positionSide),
                new("type", type),
                new("triggerPrice", BinanceJson.Number(stopPrice)),
                new("closePosition", "true"),
                new("workingType", "CONTRACT_PRICE"),
                new("clientAlgoId", $"{prefix}{stamp}"),
            };

            try
            {
                var (status, body) = await SendRawSignedAsync(
                    HttpMethod.Post, "/fapi/v1/algoOrder", parameters, venueCreds, cancellationToken);

                if (status != HttpStatusCode.OK)
                    return (null, $"{(int)status} {DescribeError(body, status)}");

                using var document = JsonDocument.Parse(body);
                return document.RootElement.TryGetProperty("algoId", out var id)
                    ? (id.ToString(), null)
                    : (null, "no algoId in the response");
            }
            catch (Exception exception) when (exception is not OperationCanceledException)
            {
                return (null, exception.Message);
            }
        }

        var takeProfit = await Send("TAKE_PROFIT_MARKET", takeProfitPrice, "cstp");
        var stopLoss = await Send("STOP_MARKET", stopLossPrice, "cssl");

        var placed = takeProfit.Id is not null && stopLoss.Id is not null;
        var detail = placed
            ? $"tp {takeProfit.Id} @ {takeProfitPrice}, sl {stopLoss.Id} @ {stopLossPrice}"
            : $"tp {(takeProfit.Id ?? "FAILED: " + takeProfit.Error)}, sl {(stopLoss.Id ?? "FAILED: " + stopLoss.Error)}";

        if (!placed)
            _logger.LogWarning("Protective bracket for {Symbol} was not fully placed: {Detail}",
                request.Symbol, detail);

        return new ProtectiveBracket(placed, takeProfit.Id, stopLoss.Id, detail);
    }

    /// <inheritdoc/>
    public async Task<VenuePosition?> GetPositionAsync(
        string symbol,
        TradeDirection direction,
        VenueCredentials? credentials = null,
        CancellationToken cancellationToken = default)
    {
        var venueCreds = ResolveCredentials(credentials);
        if (venueCreds is not { HasCredentials: true })
            return null;

        var parameters = new[]
        {
            new KeyValuePair<string, string>("symbol", symbol.Trim().ToUpperInvariant()),
        };

        try
        {
            var (status, body) = await SendRawSignedAsync(
                HttpMethod.Get, "/fapi/v2/positionRisk", parameters, venueCreds, cancellationToken);
            if (status != HttpStatusCode.OK)
                return null;

            using var document = JsonDocument.Parse(body);
            if (document.RootElement.ValueKind != JsonValueKind.Array)
                return null;

            var wanted = direction == TradeDirection.Long ? "LONG" : "SHORT";
            foreach (var row in document.RootElement.EnumerateArray())
            {
                var side = row.TryGetProperty("positionSide", out var sideElement)
                    ? sideElement.GetString()
                    : null;
                if (!string.Equals(side, wanted, StringComparison.OrdinalIgnoreCase))
                    continue;

                var amount = decimal.Parse(
                    row.GetProperty("positionAmt").GetString() ?? "0", CultureInfo.InvariantCulture);
                if (amount == 0m)
                    continue;

                var entry = decimal.Parse(
                    row.GetProperty("entryPrice").GetString() ?? "0", CultureInfo.InvariantCulture);
                return new VenuePosition(Math.Abs(amount), entry);
            }

            return null;
        }
        catch (Exception exception) when (exception is not OperationCanceledException)
        {
            _logger.LogWarning(exception, "Position read for {Symbol} failed", symbol);
            return null;
        }
    }

    /// <inheritdoc/>
    public async Task<VenueCloseReport?> TryReadCloseAsync(
        string symbol,
        TradeDirection direction,
        DateTime openedAtUtc,
        VenueCredentials? credentials = null,
        CancellationToken cancellationToken = default)
    {
        var venueCreds = ResolveCredentials(credentials);
        if (venueCreds is not { HasCredentials: true })
            return null;

        // A minute of slack: the venue's clock and ours disagree by milliseconds, and the opening trade
        // must be included so its commission is part of the round trip.
        var startTime = new DateTimeOffset(DateTime.SpecifyKind(openedAtUtc, DateTimeKind.Utc))
            .AddMinutes(-1).ToUnixTimeMilliseconds();

        var parameters = new[]
        {
            new KeyValuePair<string, string>("symbol", symbol.Trim().ToUpperInvariant()),
            new KeyValuePair<string, string>("startTime", startTime.ToString(CultureInfo.InvariantCulture)),
            new KeyValuePair<string, string>("limit", "100"),
        };

        try
        {
            var (status, body) = await SendRawSignedAsync(
                HttpMethod.Get, "/fapi/v1/userTrades", parameters, venueCreds, cancellationToken);
            if (status != HttpStatusCode.OK)
                return null;

            using var document = JsonDocument.Parse(body);
            if (document.RootElement.ValueKind != JsonValueKind.Array)
                return null;

            var closingSide = direction == TradeDirection.Long ? "SELL" : "BUY";
            decimal closedQty = 0m, closeNotional = 0m, realized = 0m, fees = 0m, peak = 0m;
            long closedAtMs = 0;

            foreach (var trade in document.RootElement.EnumerateArray())
            {
                var side = trade.TryGetProperty("side", out var sideElement) ? sideElement.GetString() : null;
                var qty = decimal.Parse(trade.GetProperty("qty").GetString() ?? "0", CultureInfo.InvariantCulture);
                var price = decimal.Parse(trade.GetProperty("price").GetString() ?? "0", CultureInfo.InvariantCulture);
                var commission = decimal.Parse(
                    trade.GetProperty("commission").GetString() ?? "0", CultureInfo.InvariantCulture);
                var time = trade.GetProperty("time").GetInt64();

                if (Math.Abs(qty) > peak)
                    peak = Math.Abs(qty);

                if (string.Equals(side, closingSide, StringComparison.OrdinalIgnoreCase))
                {
                    closedQty += qty;
                    closeNotional += qty * price;
                    realized += decimal.Parse(
                        trade.TryGetProperty("realizedPnl", out var pnl) ? pnl.GetString() ?? "0" : "0",
                        CultureInfo.InvariantCulture);
                    fees += Math.Abs(commission);
                    closedAtMs = Math.Max(closedAtMs, time);
                }
                else
                {
                    fees += Math.Abs(commission);
                }
            }

            if (closedQty <= 0m || closeNotional <= 0m)
                return null;

            return new VenueCloseReport(
                closeNotional / closedQty,
                realized,
                fees,
                DateTimeOffset.FromUnixTimeMilliseconds(closedAtMs).UtcDateTime);
        }
        catch (Exception exception) when (exception is not OperationCanceledException)
        {
            _logger.LogWarning(exception, "Trade history read for {Symbol} failed", symbol);
            return null;
        }
    }

    /// <inheritdoc/>
    public async Task CancelBracketAsync(
        string symbol,
        VenueCredentials? credentials = null,
        CancellationToken cancellationToken = default)
    {
        var venueCreds = ResolveCredentials(credentials);
        if (venueCreds is not { HasCredentials: true })
            return;

        var parameters = new[]
        {
            new KeyValuePair<string, string>("symbol", symbol.Trim().ToUpperInvariant()),
        };

        try
        {
            // Conditional orders live in their own book now, so the market-side cancel-all does not
            // reach them: read the open algos for the symbol and cancel each one by id.
            var (status, body) = await SendRawSignedAsync(
                HttpMethod.Get, "/fapi/v1/openAlgoOrders", parameters, venueCreds, cancellationToken);
            if (status != HttpStatusCode.OK)
                return;

            using var document = JsonDocument.Parse(body);
            if (document.RootElement.ValueKind != JsonValueKind.Array)
                return;

            foreach (var order in document.RootElement.EnumerateArray())
            {
                if (!order.TryGetProperty("algoId", out var id))
                    continue;

                await SendRawSignedAsync(
                    HttpMethod.Delete, "/fapi/v1/algoOrder",
                    [new KeyValuePair<string, string>("algoId", id.ToString())],
                    venueCreds, cancellationToken);
            }
        }
        catch (Exception exception) when (exception is not OperationCanceledException)
        {
            _logger.LogWarning(exception, "Cancelling the bracket on {Symbol} failed", symbol);
        }
    }

    // ── signed transport ─────────────────────────────────────────────────────────

    /// <summary>Picks the passed-in credentials, falling back to the server's env-var credentials for this venue.</summary>
    private VenueCredentials? ResolveCredentials(VenueCredentials? credentials)
    {
        if (credentials is not null)
            return credentials;

        var venueOptions = _options.For(Venue);
        return venueOptions is { HasCredentials: true }
            ? new VenueCredentials(venueOptions.ApiKey, venueOptions.ApiSecret)
            : null;
    }

    private async Task<BrokerPlacement> SendSignedAsync(
        HttpMethod method,
        string path,
        IReadOnlyList<KeyValuePair<string, string>> parameters,
        VenueCredentials credentials,
        string clientOrderId,
        CancellationToken cancellationToken)
    {
        string body;
        HttpStatusCode status;
        string requestHash;

        try
        {
            (status, body, requestHash) = await SendRawSignedWithHashAsync(
                method, path, parameters, credentials, cancellationToken);
        }
        catch (OperationCanceledException) when (!cancellationToken.IsCancellationRequested)
        {
            return Ambiguous(
                $"the request to {Venue} timed out; {clientOrderId} may or may not exist at the venue and " +
                $"must be reconciled before anything else is placed");
        }
        catch (HttpRequestException exception)
        {
            return Ambiguous(
                $"the request to {Venue} failed in transport ({exception.Message}); {clientOrderId} must be " +
                $"reconciled before anything else is placed");
        }

        var responseHash = Sha256(body);

        if (status == HttpStatusCode.OK)
        {
            var placement = ParseFuturesOrderResponse(body, requestHash, responseHash, clientOrderId);

            // A synchronous RESULT can report a fill with no price at all — both avgPrice and cumQuote
            // come back "0.0000000" — so the parser builds no fill row. Downstream that means no
            // position is written (or a closing position never settles) while the venue is holding the
            // real thing. Only the POST is followed up, so the reconcile GET cannot recurse.
            if (method == HttpMethod.Post
                && placement.Outcome != BrokerOutcome.Rejected
                && placement.Fills.Count == 0
                && placement.FilledQuantity > 0)
            {
                var symbol = parameters.FirstOrDefault(p => p.Key == "symbol").Value;
                if (!string.IsNullOrEmpty(symbol))
                {
                    var priced = await ReconcileAsync(symbol, clientOrderId, credentials, cancellationToken);
                    if (priced.Fills.Count > 0)
                        placement = priced with
                        {
                            RequestHash = requestHash,
                            ResponseHash = responseHash,
                            VenueUpdatedAt = priced.VenueUpdatedAt ?? placement.VenueUpdatedAt,
                        };
                }
            }

            return placement;
        }

        var detail = DescribeError(body, status);

        if ((int)status >= 500)
        {
            return Ambiguous(
                $"{Venue} answered {(int)status}: {detail}. {clientOrderId} must be reconciled before " +
                "anything else is placed.", requestHash, responseHash);
        }

        return Rejected($"{Venue} rejected the order ({(int)status}): {detail}", requestHash, responseHash);
    }

    private async Task<(HttpStatusCode Status, string Body)> SendRawSignedAsync(
        HttpMethod method,
        string path,
        IReadOnlyList<KeyValuePair<string, string>> parameters,
        VenueCredentials credentials,
        CancellationToken cancellationToken)
    {
        var (status, body, _) = await SendRawSignedWithHashAsync(
            method, path, parameters, credentials, cancellationToken);
        return (status, body);
    }

    private async Task<(HttpStatusCode Status, string Body, string RequestHash)> SendRawSignedWithHashAsync(
        HttpMethod method,
        string path,
        IReadOnlyList<KeyValuePair<string, string>> parameters,
        VenueCredentials credentials,
        CancellationToken cancellationToken)
    {
        var client = _http.CreateClient(TradingHttpClients.ForVenue(Venue));
        var timestamp = DateTimeOffset.UtcNow.ToUnixTimeMilliseconds().ToString(CultureInfo.InvariantCulture);
        var query = BuildQuery(parameters, timestamp);
        var signature = Sign(query, credentials.ApiSecret);
        var signedQuery = $"{query}&signature={signature}";

        var requestHash = Sha256($"{method.Method} {path}?{query}");
        using var message = new HttpRequestMessage(method, $"{path}?{signedQuery}");
        message.Headers.Add("X-MBX-APIKEY", credentials.ApiKey);

        try
        {
            using var response = await client.SendAsync(message, cancellationToken);
            var body = await response.Content.ReadAsStringAsync(cancellationToken);
            return (response.StatusCode, body, requestHash);
        }
        catch (OperationCanceledException) when (!cancellationToken.IsCancellationRequested)
        {
            return (HttpStatusCode.RequestTimeout, string.Empty, requestHash);
        }
        catch (HttpRequestException)
        {
            throw;
        }
    }

    private string BuildQuery(IReadOnlyList<KeyValuePair<string, string>> parameters, string timestamp)
    {
        var builder = new StringBuilder();
        foreach (var (key, value) in parameters)
        {
            if (builder.Length > 0)
                builder.Append('&');
            builder.Append(Uri.EscapeDataString(key)).Append('=').Append(Uri.EscapeDataString(value));
        }
        if (builder.Length > 0)
            builder.Append('&');
        builder.Append("recvWindow=").Append(_options.RecvWindowMs.ToString(CultureInfo.InvariantCulture));
        builder.Append("&timestamp=").Append(timestamp);
        return builder.ToString();
    }

    private BrokerPlacement ParseFuturesOrderResponse(string body, string requestHash, string responseHash, string clientOrderId)
    {
        using var document = JsonDocument.Parse(body);
        var root = document.RootElement;

        // Futures order response: orderId, symbol, status, clientOrderId, price, avgPrice,
        // cumQty, executedQty, closePosition, side, positionSide, etc.
        var venueOrderId = root.TryGetProperty("orderId", out var orderIdElement)
            ? orderIdElement.ToString()
            : null;

        var status = MapStatus(root.TryGetProperty("status", out var statusElement)
            ? statusElement.GetString()
            : null);

        var filled = BinanceJson.DecimalOrDefault(root, "executedQty", 0m);
        var avgPrice = root.TryGetProperty("avgPrice", out var avgElement)
            && decimal.TryParse(avgElement.GetString(), NumberStyles.Float, CultureInfo.InvariantCulture, out var avg)
            ? (decimal?)avg
            : null;

        // A synchronous RESULT response can come back with executedQty > 0 and avgPrice still
        // "0.0000000" — the venue has filled the order (cumQuote is populated) but has not aggregated
        // the average yet. Without deriving the price from cumQuote the placement looks accepted but
        // priceless, no synthetic fill is built, and the position row is never written while the venue
        // holds a live position: the bot then believes it is flat and the book diverges (2026-11-21,
        // FETUSDT -4061 follow-up).
        if (filled > 0 && (avgPrice is null || avgPrice <= 0m))
        {
            var cumQuote = BinanceJson.DecimalOrDefault(root, "cumQuote", 0m);
            if (cumQuote > 0)
                avgPrice = cumQuote / filled;
        }

        var fills = new List<BrokerFill>();
        // Futures /fapi v1/order?newOrderRespType=RESULT does not return a fills array;
        // the aggregate quantities are top-level. A single synthetic fill captures the lot.
        if (filled > 0 && avgPrice > 0)
        {
            fills.Add(new BrokerFill(
                VenueTradeId: venueOrderId ?? clientOrderId,
                Price: avgPrice ?? 0m,
                Quantity: filled,
                Fee: 0m,
                FeeAsset: "USDT",
                ExecutedAt: root.TryGetProperty("updateTime", out var updateTime)
                    ? BinanceJson.Timestamp(updateTime, "updateTime")
                    : DateTimeOffset.UtcNow,
                IsMaker: null));
        }

        var outcome = status == ExchangeOrderStatus.Rejected ? BrokerOutcome.Rejected : BrokerOutcome.Accepted;

        return new BrokerPlacement(
            outcome, status, venueOrderId, filled, avgPrice, fills,
            requestHash, responseHash,
            Detail: null,
            VenueUpdatedAt: root.TryGetProperty("updateTime", out var updated)
                ? BinanceJson.Timestamp(updated, "updateTime")
                : null);
    }

    private static string MapOrderType(OrderType type) => type switch
    {
        OrderType.Market => "MARKET",
        OrderType.Limit => "LIMIT",
        OrderType.StopLoss => "STOP_MARKET",
        OrderType.StopLossLimit => "STOP",
        OrderType.TakeProfit => "TAKE_PROFIT_MARKET",
        OrderType.TakeProfitLimit => "TAKE_PROFIT",
        _ => throw new ArgumentOutOfRangeException(nameof(type), type, "Unsupported futures order type."),
    };

    private static string MapTimeInForce(TimeInForce timeInForce) => timeInForce switch
    {
        TimeInForce.GoodTillCancel => "GTC",
        TimeInForce.ImmediateOrCancel => "IOC",
        TimeInForce.FillOrKill => "FOK",
        _ => throw new ArgumentOutOfRangeException(nameof(timeInForce), timeInForce, "Unsupported time in force."),
    };

    private static ExchangeOrderStatus MapStatus(string? status) => status switch
    {
        "NEW" or "PARTIALLY_FILLED" => ExchangeOrderStatus.PartiallyFilled,
        "FILLED" => ExchangeOrderStatus.Filled,
        "CANCELED" => ExchangeOrderStatus.Cancelled,
        "REJECTED" or "EXPIRED" or "EXPIRED_IN_MATCH" => ExchangeOrderStatus.Expired,
        _ => ExchangeOrderStatus.Unknown,
    };

    private static string DescribeError(string body, HttpStatusCode status)
    {
        try
        {
            using var document = JsonDocument.Parse(body);
            var root = document.RootElement;
            var code = root.TryGetProperty("code", out var codeElement) ? codeElement.ToString() : null;
            var message = root.TryGetProperty("msg", out var msgElement) ? msgElement.GetString() : null;
            if (message is not null)
                return code is not null ? $"{message} (code {code})" : message;
        }
        catch (JsonException) { }
        return $"HTTP {(int)status}";
    }

    private static BrokerPlacement Rejected(string detail, string? requestHash = null, string? responseHash = null) =>
        new(BrokerOutcome.Rejected, ExchangeOrderStatus.Rejected, null, 0m, null, [], requestHash, responseHash, detail);

    private static BrokerPlacement Ambiguous(string detail, string? requestHash = null, string? responseHash = null) =>
        new(BrokerOutcome.Ambiguous, ExchangeOrderStatus.Unknown, null, 0m, null, [], requestHash, responseHash, detail);

    private static string Sign(string query, string secret) =>
        Convert.ToHexStringLower(
            HMACSHA256.HashData(Encoding.UTF8.GetBytes(secret), Encoding.UTF8.GetBytes(query)));

    private static string Sha256(string value) =>
        Convert.ToHexStringLower(SHA256.HashData(Encoding.UTF8.GetBytes(value)));
}