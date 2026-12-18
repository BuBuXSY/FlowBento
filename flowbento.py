"""Summarize OKX perpetual activity and sourced ETF flows, separately."""
import argparse
import csv
from datetime import date, datetime, timezone
from decimal import Decimal, InvalidOperation
import json
import re
import sys
from urllib.parse import urlsplit


def decimal(value, min_value=None):
    d = Decimal(str(value))
    if not d.is_finite() or (min_value is not None and d < min_value):
        raise ValueError("invalid numerical value")
    return d


def sectors(path):
    groups = {}
    with open(path, encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f):
            inst = row["inst_id"].strip()
            sector = row["sector"].strip()
            if not sector or not re.fullmatch(r"[A-Z0-9]{1,30}-USDT-SWAP", inst) or inst in groups:
                raise ValueError("invalid or duplicate sector mapping")
            groups[inst] = sector
    if not groups:
        raise ValueError("sector mapping is empty")
    return groups


def snapshots(path, mapping, cutoffs):
    latest = {cutoff: {} for cutoff in cutoffs}
    with (open(path, encoding="utf-8") if path != "-" else _stdin()) as f:
        for line in f:
            if not line.strip():
                continue
            row = json.loads(line)
            if row.get("type") != "ticker":
                continue
            if row.get("schema_version") != 1 or row.get("source") != "OKX":
                raise ValueError("ticker must be MarketBento schema_version=1 / OKX")
            inst, ts = row["inst_id"], int(row["ts_ms"])
            eligible = [rows for cutoff, rows in latest.items() if ts <= cutoff
                        and (inst not in rows or ts > rows[inst]["ts_ms"])]
            if inst not in mapping or not eligible:
                continue
            last = decimal(row["last"], 0)
            opening = decimal(row["open24h"], 0)
            if ts <= 0 or not last or not opening:
                raise ValueError("invalid ticker price or timestamp")
            point = {"inst_id": inst, "ts_ms": ts, "last": str(last),
                     "change_pct_24h": str(((last / opening - 1) * 100).quantize(Decimal("0.0001"))),
                     "volume_contracts_24h": str(decimal(row["volume_contracts_24h"], 0))}
            for rows in eligible:
                rows[inst] = point
    return latest


def fresh(rows, names, cutoff, age_ms):
    return {i: rows[i] for i in names if i in rows and 0 <= cutoff - rows[i]["ts_ms"] <= age_ms}


def breadth(returns, expected):
    moves = list(returns)
    return {"advancing": sum(x > 0 for x in moves), "declining": sum(x < 0 for x in moves),
            "flat": sum(x == 0 for x in moves), "covered": len(moves), "expected": expected}


def report_sector(snapshots_by_time, names, current, previous, age_ms):
    now = fresh(snapshots_by_time[current], names, current, age_ms)
    selected = sorted(now.values(), key=lambda row: (-Decimal(row["change_pct_24h"]), row["inst_id"]))
    report = {"covered": len(now), "expected": len(names), "missing_or_stale": sorted(set(names) - now.keys()),
              "by_change_pct_24h": selected,
              "breadth_24h": breadth((Decimal(row["change_pct_24h"]) for row in selected), len(names))}
    if previous is not None:
        then = fresh(snapshots_by_time[previous], names, previous, age_ms)
        pairs = []
        for inst in sorted(now.keys() & then.keys()):
            early, late = then[inst], now[inst]
            if late["ts_ms"] <= early["ts_ms"]:
                continue
            move = ((Decimal(late["last"]) / Decimal(early["last"]) - 1) * 100).quantize(Decimal("0.0001"))
            pairs.append({"inst_id": inst, "from_ts_ms": early["ts_ms"], "to_ts_ms": late["ts_ms"],
                          "from_last": early["last"], "to_last": late["last"], "change_pct": str(move)})
        pairs.sort(key=lambda row: (-Decimal(row["change_pct"]), row["inst_id"]))
        report["comparison"] = {"previous_as_of_ms": previous, "as_of_ms": current,
                                "breadth": breadth((Decimal(row["change_pct"]) for row in pairs), len(names)),
                                "missing_or_stale_pair": sorted(set(names) - {row["inst_id"] for row in pairs}),
                                "by_change_pct": pairs}
    return report


def flows(path, session):
    result = {}
    if not path:
        return []
    with open(path, encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f):
            session_date = date.fromisoformat(row["date"])
            if session_date != session:
                continue
            symbol = row["ticker"].strip().upper()
            parts = urlsplit(row["source_url"])
            if (not re.fullmatch(r"[A-Z0-9][A-Z0-9.-]{0,14}", symbol) or symbol in result
                    or parts.scheme != "https" or not parts.hostname or parts.username or parts.password):
                raise ValueError("ETF rows must be unique and include a public HTTPS source")
            status = row["status"].strip()
            if status not in ("final", "preliminary"):
                raise ValueError("ETF status must be final or preliminary")
            result[symbol] = {"ticker": symbol, "date": session.isoformat(), "status": status,
                              "net_flow_usd": str(decimal(row["net_flow_usd"])),
                              "source_url": row["source_url"]}
    return [result[s] for s in sorted(result)]


class _stdin:
    def __enter__(self):
        return sys.stdin

    def __exit__(self, *_):
        return False


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--tickers", required=True, help="MarketBento JSONL or - for stdin")
    p.add_argument("--sectors", required=True, help="CSV columns: inst_id,sector")
    p.add_argument("--etf-flows", help="optional CSV: date,ticker,net_flow_usd,status,source_url")
    p.add_argument("--session", type=date.fromisoformat, help="ETF US session date (YYYY-MM-DD)")
    p.add_argument("--as-of-ms", required=True, type=int, help="market snapshot cut-off, UTC Unix ms")
    p.add_argument("--compare-as-of-ms", type=int, help="earlier snapshot cut-off in the same JSONL")
    p.add_argument("--max-age-sec", type=int, default=600)
    args = p.parse_args()
    if (args.etf_flows and not args.session) or args.max_age_sec <= 0 or args.as_of_ms <= 0:
        p.error("ETF input requires --session; age and as-of must be positive")
    if args.compare_as_of_ms is not None and not 0 < args.compare_as_of_ms < args.as_of_ms:
        p.error("--compare-as-of-ms must be positive and before --as-of-ms")
    try:
        mapping = sectors(args.sectors)
        cutoffs = [args.as_of_ms]
        if args.compare_as_of_ms is not None:
            cutoffs.append(args.compare_as_of_ms)
        rows = snapshots(args.tickers, mapping, cutoffs)
        output = {
            sector: report_sector(rows, [i for i, group in mapping.items() if group == sector],
                                  args.as_of_ms, args.compare_as_of_ms, args.max_age_sec * 1000)
            for sector in sorted(set(mapping.values()))
        }
        print(json.dumps({"schema_version": 1, "as_of_utc": datetime.fromtimestamp(
            args.as_of_ms / 1000, timezone.utc).isoformat(), "okx_perpetual_activity": output,
            "etf_net_flows_reported": flows(args.etf_flows, args.session),
            "limitations": ["OKX 24h volume is contract count, not net money flow.",
                            "Contract counts are not comparable across instruments.",
                            "Breadth counts reported returns rounded to 0.0001%, not money flow.",
                            "ETF source/status are declared by input provider, not independently verified.",
                            "An empty ETF list means no rows supplied for that session, not zero net flows."]},
            ensure_ascii=False, indent=2))
    except (OSError, ValueError, TypeError, KeyError, InvalidOperation, OverflowError) as e:
        p.exit(1, f"FlowBento: {e}\n")


if __name__ == "__main__":
    main()
