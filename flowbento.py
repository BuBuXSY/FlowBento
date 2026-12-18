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


def snapshot(path, mapping, as_of_ms):
    latest = {}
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
            if inst not in mapping or ts > as_of_ms or (inst in latest and ts <= latest[inst]["ts_ms"]):
                continue
            last = decimal(row["last"], 0)
            opening = decimal(row["open24h"], 0)
            if ts <= 0 or not last or not opening:
                raise ValueError("invalid ticker price or timestamp")
            latest[inst] = {"inst_id": inst, "ts_ms": ts, "last": str(last),
                            "change_pct_24h": str(((last / opening - 1) * 100).quantize(Decimal("0.0001"))),
                            "volume_contracts_24h": str(decimal(row["volume_contracts_24h"], 0))}
    return latest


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
    p.add_argument("--max-age-sec", type=int, default=600)
    args = p.parse_args()
    if (args.etf_flows and not args.session) or args.max_age_sec <= 0 or args.as_of_ms <= 0:
        p.error("ETF input requires --session; age and as-of must be positive")
    try:
        mapping = sectors(args.sectors)
        # Ignore future ticks before picking each instrument's latest point.
        rows = snapshot(args.tickers, mapping, args.as_of_ms)
        output = {}
        for sector in sorted(set(mapping.values())):
            names = sorted(i for i, group in mapping.items() if group == sector)
            selected = [rows[i] for i in names if i in rows
                        and 0 <= args.as_of_ms - rows[i]["ts_ms"] <= args.max_age_sec * 1000]
            missing = sorted(set(names) - {row["inst_id"] for row in selected})
            selected.sort(key=lambda row: (-Decimal(row["change_pct_24h"]), row["inst_id"]))
            output[sector] = {"covered": len(selected), "expected": len(names),
                              "missing_or_stale": missing, "by_change_pct_24h": selected}
        print(json.dumps({"schema_version": 1, "as_of_utc": datetime.fromtimestamp(
            args.as_of_ms / 1000, timezone.utc).isoformat(), "okx_perpetual_activity": output,
            "etf_net_flows_reported": flows(args.etf_flows, args.session),
            "limitations": ["OKX 24h volume is contract count, not net money flow.",
                            "Contract counts are not comparable across instruments.",
                            "ETF source/status are declared by input provider, not independently verified.",
                            "An empty ETF list means no rows supplied for that session, not zero net flows."]},
            ensure_ascii=False, indent=2))
    except (OSError, ValueError, TypeError, KeyError, InvalidOperation, OverflowError) as e:
        p.exit(1, f"FlowBento: {e}\n")


if __name__ == "__main__":
    main()
