import json
from pathlib import Path
import subprocess
import sys
import unittest

BASE = Path(__file__).parent
ARGS = ["--sectors", "examples/sectors.csv", "--as-of-ms", "1735842600000"]


def cli(*args, data=None):
    return subprocess.run([sys.executable, "flowbento.py", *args], cwd=BASE,
                          input=data, capture_output=True, encoding="utf-8")


class TestCLI(unittest.TestCase):
    def test_read_report(self):
        out = cli("--tickers", "examples/tickers.jsonl", *ARGS,
                  "--etf-flows", "examples/etf-flows.csv", "--session", "2025-01-02")
        self.assertEqual(out.returncode, 0, out.stderr)
        report = json.loads(out.stdout)
        self.assertEqual(report["okx_perpetual_activity"]["Chipmakers"]["missing_or_stale"], ["AMD-USDT-SWAP"])
        indices = report["okx_perpetual_activity"]["Indices"]["by_change_pct_24h"]
        self.assertEqual(indices[0]["change_pct_24h"], "2.0000")
        self.assertEqual(len(report["etf_net_flows_reported"]), 1)
        self.assertEqual(report["etf_net_flows_reported"][0]["net_flow_usd"], "-5000")

    def test_stdin_and_stale(self):
        out = cli("--tickers", "-", *ARGS, "--max-age-sec", "30",
                  data=(BASE / "examples/tickers.jsonl").read_text())
        self.assertEqual(out.returncode, 0, out.stderr)
        report = json.loads(out.stdout)
        self.assertEqual(report["okx_perpetual_activity"]["Indices"]["covered"], 0)
        self.assertEqual(report["etf_net_flows_reported"], [])

    def test_require_session_for_flows(self):
        out = cli("--tickers", "examples/tickers.jsonl", *ARGS,
                  "--etf-flows", "examples/etf-flows.csv")
        self.assertEqual(out.returncode, 2)
