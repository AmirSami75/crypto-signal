#!/usr/bin/env python3
"""Live fleet scorecard for the crypto-signal sandbox bots.

Reads closed positions from the Postgres container via `docker exec` + `psql`
(standard library only) and prints / writes a markdown + JSON snapshot. Every
section is computed from the same closed-trade predicate (Status = 2), so the
figures are internally consistent and can be used as a frozen baseline.
"""

import argparse
import json
import shutil
import subprocess
import sys
from datetime import datetime, timezone

CONTAINER = "crypto-signal-db-1"
DB_USER = "crypto_signal"
DB_NAME = "crypto_signal"

DIRECTION_NAMES = {1: "Long", 2: "Short", 3: "Flat"}
CLOSE_REASON_NAMES = {
    1: "TakeProfitTouched",
    2: "StopLossTouched",
    3: "MaxHoldingPeriodsReached",
    4: "DirectionReversed",
    5: "Manual",
    6: "KillSwitch",
    7: "BotFaulted",
}

CLOSED = 'p."Status" = 2'


class QueryError(RuntimeError):
    pass


def run_sql(sql):
    """Run a read-only SQL query inside the Postgres container, return rows."""
    if shutil.which("docker") is None:
        raise QueryError("docker executable not found on PATH")
    cmd = [
        "docker", "exec", "-i", CONTAINER,
        "psql", "-U", DB_USER, "-d", DB_NAME,
        "-A", "-t", "-F", "|", "-v", "ON_ERROR_STOP=1", "-c", sql,
    ]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
    except FileNotFoundError as exc:
        raise QueryError(f"docker not available: {exc}") from exc
    except subprocess.TimeoutExpired as exc:
        raise QueryError("psql query timed out after 120s") from exc
    if proc.returncode != 0:
        detail = (proc.stderr or proc.stdout or "").strip()
        raise QueryError(f"psql failed (exit {proc.returncode}): {detail}")
    rows = []
    for line in proc.stdout.splitlines():
        if not line.strip():
            continue
        rows.append([None if v == "" else v for v in line.split("|")])
    return rows


def num(value, default=0.0):
    if value is None:
        return default
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def opt_num(value):
    if value is None:
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def pct(wins, n):
    return (wins / n * 100.0) if n else 0.0


def fetch_overall():
    sql = f"""
        SELECT
            count(*),
            count(*) FILTER (WHERE p."RealizedPnl" > 0),
            count(*) FILTER (WHERE p."RealizedPnl" < 0),
            count(*) FILTER (WHERE p."RealizedPnl" = 0 OR p."RealizedPnl" IS NULL),
            coalesce(sum(p."RealizedPnl"), 0),
            coalesce(avg(p."RealizedPnl"), 0),
            coalesce(avg(p."RealizedPnl") FILTER (WHERE p."RealizedPnl" > 0), 0),
            coalesce(avg(p."RealizedPnl") FILTER (WHERE p."RealizedPnl" < 0), 0),
            coalesce(sum(p."FeesPaid"), 0),
            coalesce(avg(p."BarsHeld"), 0),
            count(*) FILTER (WHERE p."RealizedPnl" > 0),
            count(*) - count(*) FILTER (WHERE p."RealizedPnl" > 0)
        FROM "BotPositions" p
        WHERE {CLOSED}
    """
    row = run_sql(sql)[0]
    total = int(num(row[0]))
    wins = int(num(row[1]))
    losses = int(num(row[2]))
    zeros = int(num(row[3]))
    sum_pnl = num(row[4])
    mean_pnl = num(row[5])
    mean_win = num(row[6])
    mean_loss = num(row[7])
    fees = num(row[8])
    bars = num(row[9])
    win_count_check = int(num(row[10]))
    nonwin_count = int(num(row[11]))
    loss_denom = abs(mean_loss)
    ratio = (mean_win / loss_denom) if loss_denom > 0 else None
    return {
        "closed_count": total,
        "wins": wins,
        "losses": losses,
        "zeros": zeros,
        "win_rate_pct": pct(wins, total),
        "sum_realized_pnl": sum_pnl,
        "mean_realized_pnl": mean_pnl,
        "mean_win": mean_win,
        "mean_loss": mean_loss,
        "win_loss_ratio": ratio,
        "total_fees": fees,
        "mean_bars_held": bars,
        "consistency": {
            "wins_plus_losses": wins + losses + zeros,
            "total": total,
            "balanced": (wins + losses + zeros) == total
            and win_count_check == wins
            and nonwin_count == losses + zeros,
            "win_rate_recomputed_pct": pct(wins, total),
        },
    }


def fetch_grouped(dimension):
    sql = f"""
        SELECT
            coalesce(p."{dimension}"::text, 'NULL'),
            count(*),
            count(*) FILTER (WHERE p."RealizedPnl" > 0),
            coalesce(sum(p."RealizedPnl"), 0),
            coalesce(avg(p."RealizedPnl"), 0)
        FROM "BotPositions" p
        WHERE {CLOSED}
        GROUP BY p."{dimension}"
        ORDER BY p."{dimension}"
    """
    out = []
    for row in run_sql(sql):
        raw = row[0]
        code = int(raw) if raw is not None and raw.lstrip("-").isdigit() else raw
        if raw == "NULL":
            code = None
        n = int(num(row[1]))
        wins = int(num(row[2]))
        out.append({
            "code": code,
            "name": (DIRECTION_NAMES.get(code) if dimension == "Direction"
                     else CLOSE_REASON_NAMES.get(code)) if code is not None else "NULL",
            "count": n,
            "wins": wins,
            "win_rate_pct": pct(wins, n),
            "sum_realized_pnl": num(row[3]),
            "mean_realized_pnl": num(row[4]),
        })
    return out


def fetch_last_days():
    sql = f"""
        WITH closed AS (
            SELECT
                (p."ClosedAt" AT TIME ZONE 'UTC')::date AS day,
                p."RealizedPnl" AS pnl
            FROM "BotPositions" p
            WHERE {CLOSED}
        ), anchor AS (
            SELECT max(day) AS d FROM closed
        )
        SELECT
            to_char(c.day, 'YYYY-MM-DD'),
            count(*),
            count(*) FILTER (WHERE c.pnl > 0),
            coalesce(sum(c.pnl), 0)
        FROM closed c, anchor a
        WHERE a.d IS NOT NULL
          AND c.day > a.d - INTERVAL '12 days'
          AND c.day <= a.d
        GROUP BY c.day
        ORDER BY c.day
    """
    rows = []
    for row in run_sql(sql):
        n = int(num(row[1]))
        wins = int(num(row[2]))
        rows.append({
            "date": row[0],
            "count": n,
            "wins": wins,
            "win_rate_pct": pct(wins, n),
            "sum_realized_pnl": num(row[3]),
        })
    return rows


def fetch_by_bot():
    sql = f"""
        SELECT
            b."Name",
            coalesce(b."TakeProfitAtrMultiple"::text, ''),
            coalesce(b."StopLossAtrMultiple"::text, ''),
            count(*),
            count(*) FILTER (WHERE p."RealizedPnl" > 0),
            coalesce(sum(p."RealizedPnl"), 0)
        FROM "BotPositions" p
        JOIN "TradingBots" b ON b."Id" = p."BotId"
        WHERE {CLOSED}
        GROUP BY b."Id", b."Name", b."TakeProfitAtrMultiple", b."StopLossAtrMultiple"
        HAVING count(*) >= 5
        ORDER BY coalesce(sum(p."RealizedPnl"), 0) ASC, b."Name" ASC
    """
    out = []
    for row in run_sql(sql):
        n = int(num(row[3]))
        wins = int(num(row[4]))
        out.append({
            "bot_name": row[0],
            "tp_atr_multiple": opt_num(row[1]),
            "sl_atr_multiple": opt_num(row[2]),
            "count": n,
            "wins": wins,
            "win_rate_pct": pct(wins, n),
            "sum_realized_pnl": num(row[5]),
        })
    return out


def fetch_r_quality():
    # R denominator uses the bracket's own risk distance (entry notional *
    # |bracket price - average entry| / average entry), so a 1R win/loss is
    # the intended bracket, not the actual fill excursion.
    sql = f"""
        WITH base AS (
            SELECT
                p."RealizedPnl" AS pnl,
                CASE
                    WHEN p."EntryNotional" IS NULL OR p."AverageEntryPrice" IS NULL
                         OR p."AverageEntryPrice" = 0 THEN NULL
                    ELSE p."EntryNotional" * abs(p."TakeProfitPrice" - p."AverageEntryPrice")
                         / p."AverageEntryPrice"
                END AS risk_win,
                CASE
                    WHEN p."EntryNotional" IS NULL OR p."AverageEntryPrice" IS NULL
                         OR p."AverageEntryPrice" = 0 THEN NULL
                    ELSE p."EntryNotional" * abs(p."StopLossPrice" - p."AverageEntryPrice")
                         / p."AverageEntryPrice"
                END AS risk_loss
            FROM "BotPositions" p
            WHERE {CLOSED}
        )
        SELECT
            count(*) FILTER (WHERE pnl > 0 AND risk_win IS NOT NULL AND risk_win > 0),
            coalesce(avg(pnl / NULLIF(risk_win, 0))
                     FILTER (WHERE pnl > 0 AND risk_win IS NOT NULL AND risk_win > 0), 0),
            count(*) FILTER (WHERE pnl < 0 AND risk_loss IS NOT NULL AND risk_loss > 0),
            coalesce(avg(pnl / NULLIF(risk_loss, 0))
                     FILTER (WHERE pnl < 0 AND risk_loss IS NOT NULL AND risk_loss > 0), 0),
            count(*) FILTER (WHERE pnl > 0 AND (risk_win IS NULL OR risk_win <= 0)),
            count(*) FILTER (WHERE pnl < 0 AND (risk_loss IS NULL OR risk_loss <= 0))
        FROM base
    """
    row = run_sql(sql)[0]
    return {
        "wins_with_r": int(num(row[0])),
        "mean_win_R": num(row[1]),
        "losses_with_r": int(num(row[2])),
        "mean_loss_R": num(row[3]),
        "wins_skipped_guard": int(num(row[4])),
        "losses_skipped_guard": int(num(row[5])),
    }


def fetch_confidence_buckets():
    sql = f"""
        SELECT
            floor(sd."Confidence" * 20.0)::int AS bucket,
            count(*),
            count(*) FILTER (WHERE p."RealizedPnl" > 0),
            coalesce(avg(p."RealizedPnl"), 0)
        FROM "BotPositions" p
        JOIN "OrderIntents" oi ON oi."Id" = p."OpenedByOrderIntentId"
        JOIN "StrategyDecisions" sd ON sd."Id" = oi."StrategyDecisionId"
        WHERE {CLOSED} AND sd."Confidence" IS NOT NULL
        GROUP BY 1
        ORDER BY 1
    """
    out = []
    for row in run_sql(sql):
        idx = int(num(row[0]))
        n = int(num(row[1]))
        wins = int(num(row[2]))
        out.append({
            "bucket": f"{idx * 0.05:.2f}-{(idx + 1) * 0.05:.2f}",
            "bucket_low": round(idx * 0.05, 2),
            "bucket_high": round((idx + 1) * 0.05, 2),
            "count": n,
            "wins": wins,
            "win_rate_pct": pct(wins, n),
            "mean_realized_pnl": num(row[3]),
        })
    return out


def fetch_date_range():
    sql = f"""
        SELECT
            to_char(min((p."ClosedAt" AT TIME ZONE 'UTC')::date), 'YYYY-MM-DD'),
            to_char(max((p."ClosedAt" AT TIME ZONE 'UTC')::date), 'YYYY-MM-DD')
        FROM "BotPositions" p
        WHERE {CLOSED}
    """
    row = run_sql(sql)[0]
    return {"first_closed_date_utc": row[0], "last_closed_date_utc": row[1]}


def fmt(value, digits=4):
    if value is None:
        return "n/a"
    if isinstance(value, float):
        return f"{value:.{digits}f}"
    return str(value)


def fmt_pct(value):
    return f"{value:.2f}%"


def fmt_opt(value, digits=2):
    return "n/a" if value is None else f"{value:.{digits}f}"


def render_markdown(data):
    lines = []
    lines.append("# Fleet Scorecard Baseline")
    lines.append("")
    lines.append(f"- Captured at: {data['generated_at_utc']} (UTC)")
    lines.append(
        "- Date note: snapshot captured on "
        f"{data['generated_at_utc'][:10]} UTC; closed trades span "
        f"{data['date_range']['first_closed_date_utc']} to "
        f"{data['date_range']['last_closed_date_utc']} UTC. The last-12-days "
        "section is anchored on the latest ClosedAt date in UTC rather than wall "
        "clock, so a frozen baseline is reproducible."
    )
    lines.append("")
    o = data["overall"]
    lines.append("## 1. Overall (closed trades, Status = 2)")
    lines.append("")
    lines.append("| Metric | Value |")
    lines.append("|---|---|")
    lines.append(f"| Closed count | {o['closed_count']} |")
    lines.append(f"| Wins (> 0) | {o['wins']} |")
    lines.append(f"| Losses (< 0) | {o['losses']} |")
    lines.append(f"| Zero PnL | {o['zeros']} |")
    lines.append(f"| Win rate | {fmt_pct(o['win_rate_pct'])} |")
    lines.append(f"| Sum RealizedPnl (USDT) | {fmt(o['sum_realized_pnl'])} |")
    lines.append(f"| Mean RealizedPnl (USDT) | {fmt(o['mean_realized_pnl'])} |")
    lines.append(f"| Mean win (USDT) | {fmt(o['mean_win'])} |")
    lines.append(f"| Mean loss (USDT) | {fmt(o['mean_loss'])} |")
    lines.append(
        f"| Realised win/loss ratio (|mean win| / |mean loss|) | "
        f"{fmt(o['win_loss_ratio'])} |"
    )
    lines.append(f"| Total fees (USDT) | {fmt(o['total_fees'])} |")
    lines.append(f"| Mean BarsHeld | {fmt(o['mean_bars_held'], 2)} |")
    c = o["consistency"]
    lines.append("")
    lines.append(
        "Consistency check: wins + losses + zero = "
        f"{o['wins']} + {o['losses']} + {o['zeros']} = {c['wins_plus_losses']} "
        f"vs total {c['total']} -> {'OK' if c['balanced'] else 'MISMATCH'}; "
        f"win rate recomputed {fmt_pct(c['win_rate_recomputed_pct'])}."
    )
    lines.append("")

    def grouped_table(title, rows, label):
        lines.append(title)
        lines.append("")
        lines.append(f"| {label} | Count | Wins | Win rate | Sum PnL (USDT) | Mean PnL (USDT) |")
        lines.append("|---|---|---|---|---|---|")
        for r in rows:
            code = "NULL" if r["code"] is None else r["code"]
            name = r["name"] or "Unknown"
            lines.append(
                f"| {code} ({name}) | {r['count']} | {r['wins']} | "
                f"{fmt_pct(r['win_rate_pct'])} | {fmt(r['sum_realized_pnl'])} | "
                f"{fmt(r['mean_realized_pnl'])} |"
            )
        lines.append("")

    grouped_table("## 2. By Direction", data["by_direction"], "Direction")
    grouped_table("## 3. By CloseReason", data["by_close_reason"], "CloseReason")

    lines.append("## 4. Last 12 days by ClosedAt date (UTC)")
    lines.append("")
    lines.append("| Date (UTC) | Count | Wins | Win rate | Sum PnL (USDT) |")
    lines.append("|---|---|---|---|---|")
    for r in data["last_12_days"]:
        lines.append(
            f"| {r['date']} | {r['count']} | {r['wins']} | "
            f"{fmt_pct(r['win_rate_pct'])} | {fmt(r['sum_realized_pnl'])} |"
        )
    lines.append("")

    lines.append("## 5. By bot (at least 5 closed trades, worst PnL first)")
    lines.append("")
    lines.append("| Bot | TP ATR | SL ATR | N | Win rate | Sum PnL (USDT) |")
    lines.append("|---|---|---|---|---|---|")
    for r in data["by_bot"]:
        lines.append(
            f"| {r['bot_name']} | {fmt_opt(r['tp_atr_multiple'])} | "
            f"{fmt_opt(r['sl_atr_multiple'])} | {r['count']} | "
            f"{fmt_pct(r['win_rate_pct'])} | {fmt(r['sum_realized_pnl'])} |"
        )
    lines.append("")

    lines.append("## 6. Realised R-quality of the bracket")
    lines.append("")
    r = data["r_quality"]
    lines.append("| Metric | Value |")
    lines.append("|---|---|")
    lines.append(f"| Wins with valid R denominator | {r['wins_with_r']} |")
    lines.append(f"| Mean win R | {fmt(r['mean_win_R'])} |")
    lines.append(f"| Losses with valid R denominator | {r['losses_with_r']} |")
    lines.append(f"| Mean loss R | {fmt(r['mean_loss_R'])} |")
    lines.append(f"| Wins skipped by guard | {r['wins_skipped_guard']} |")
    lines.append(f"| Losses skipped by guard | {r['losses_skipped_guard']} |")
    lines.append("")

    lines.append("## 7. Confidence buckets (0.05 wide, via OrderIntents -> StrategyDecisions)")
    lines.append("")
    lines.append("| Confidence bucket | Count | Wins | Win rate | Mean PnL (USDT) |")
    lines.append("|---|---|---|---|---|")
    for r in data["confidence_buckets"]:
        lines.append(
            f"| {r['bucket']} | {r['count']} | {r['wins']} | "
            f"{fmt_pct(r['win_rate_pct'])} | {fmt(r['mean_realized_pnl'])} |"
        )
    lines.append("")
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(
        description="Compute the live bot-fleet scorecard from Postgres."
    )
    parser.add_argument("--out", help="Write markdown snapshot to this path")
    parser.add_argument("--json", dest="json_path", help="Write machine-readable JSON to this path")
    args = parser.parse_args()

    try:
        overall = fetch_overall()
        data = {
            "generated_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S"),
            "source": f"docker exec {CONTAINER} psql -U {DB_USER} -d {DB_NAME}",
            "date_range": fetch_date_range(),
            "overall": overall,
            "by_direction": fetch_grouped("Direction"),
            "by_close_reason": fetch_grouped("CloseReason"),
            "last_12_days": fetch_last_days(),
            "by_bot": fetch_by_bot(),
            "r_quality": fetch_r_quality(),
            "confidence_buckets": fetch_confidence_buckets(),
        }
    except QueryError as exc:
        print(f"error: could not read fleet data: {exc}", file=sys.stderr)
        return 1

    if not data["overall"]["consistency"]["balanced"]:
        print("error: wins + losses + zero does not equal total closed count", file=sys.stderr)
        return 2

    markdown = render_markdown(data)
    print(markdown)

    if args.out:
        with open(args.out, "w", encoding="utf-8") as fh:
            fh.write(markdown)
    if args.json_path:
        with open(args.json_path, "w", encoding="utf-8") as fh:
            json.dump(data, fh, indent=2, sort_keys=True)
            fh.write("\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
