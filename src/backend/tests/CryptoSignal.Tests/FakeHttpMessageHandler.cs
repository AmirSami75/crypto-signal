using System.Net;
using System.Text;

namespace CryptoSignal.Tests;

/// <summary>
/// Captures outgoing <see cref="HttpRequestMessage"/>s and returns scripted responses keyed by the request
/// path (ignoring query string). Lets unit tests assert on the signed query the broker actually sent.
/// </summary>
public sealed class FakeHttpMessageHandler : HttpMessageHandler
{
    private readonly object _gate = new();
    private readonly List<HttpRequestMessage> _requests = [];

    /// <summary>Path (without query) -> response body + status.</summary>
    private readonly Dictionary<string, (HttpStatusCode Status, string Body)> _responses = new(
        StringComparer.OrdinalIgnoreCase);

    /// <summary>Method + path -> queued responses consumed one per request, then falling back to <see cref="_responses"/>.</summary>
    private readonly Dictionary<string, Queue<(HttpStatusCode Status, string Body)>> _responseSequences = new(
        StringComparer.OrdinalIgnoreCase);

    public IReadOnlyList<HttpRequestMessage> Requests
    {
        get
        {
            lock (_gate)
            {
                return _requests.ToList();
            }
        }
    }

    public void Respond(string path, HttpStatusCode status, string body) =>
        _responses[path] = (status, body);

    /// <summary>Script one method on a path, for handlers that answer the same path differently
    /// (POST /fapi/v1/order vs the GET reconcile of the same order).</summary>
    public void Respond(string method, string path, HttpStatusCode status, string body) =>
        _responses[$"{method.ToUpperInvariant()} {path}"] = (status, body);

    /// <summary>Script a sequence for one method+path; each request dequeues the next response.</summary>
    public void RespondSequence(
        string method, string path, params (HttpStatusCode Status, string Body)[] responses)
    {
        lock (_gate)
        {
            _responseSequences[$"{method.ToUpperInvariant()} {path}"] = new Queue<(HttpStatusCode, string)>(responses);
        }
    }

    /// <summary>Make the next/the only send throw, to simulate transport timeouts/connection failures.</summary>
    public void Throw(Exception exception) => _throw = exception;

    private Exception? _throw;

    protected override Task<HttpResponseMessage> SendAsync(
        HttpRequestMessage request,
        CancellationToken cancellationToken)
    {
        lock (_gate)
        {
            _requests.Add(request);
        }

        if (_throw is { } ex)
            return Task.FromException<HttpResponseMessage>(ex);

        var path = request.RequestUri!.AbsolutePath;
        var methodKey = $"{request.Method.Method.ToUpperInvariant()} {path}";
        var (status, body) = Dequeue(methodKey)
            ?? (_responses.TryGetValue(methodKey, out var scriptedByMethod)
                ? scriptedByMethod
                : _responses.TryGetValue(path, out var r)
                    ? r
                    : (HttpStatusCode.NotFound, "{\"code\":-1,\"msg\":\"no scripted response\"}"));

        var response = new HttpResponseMessage(status)
        {
            Content = new StringContent(body, Encoding.UTF8, "application/json"),
        };
        return Task.FromResult(response);
    }

    private (HttpStatusCode Status, string Body)? Dequeue(string methodKey)
    {
        lock (_gate)
        {
            return _responseSequences.TryGetValue(methodKey, out var queue) && queue.Count > 0
                ? queue.Dequeue()
                : null;
        }
    }
}
