import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from broadband_log import (
    append_log,
    read_log,
    report_html,
    summarize,
    summary_text,
)

ROWS = [
    {"timestamp": "2026-12-20T09:00:00+08:00", "download_mbps": 290.0,
     "upload_mbps": 42.0, "latency_ms": 18.0, "jitter_ms": 2.0,
     "loss_pct": 0.0, "dns_ms": 12.0, "note": "有线"},
    {"timestamp": "2026-12-20T20:00:00+08:00", "download_mbps": 150.0,
     "upload_mbps": 38.0, "latency_ms": 35.0, "jitter_ms": 7.0,
     "loss_pct": 6.7, "dns_ms": 22.0, "note": "晚高峰"},
    {"timestamp": "2026-12-21T21:00:00+08:00", "download_mbps": 170.0,
     "upload_mbps": 39.0, "latency_ms": 32.0, "jitter_ms": 6.0,
     "loss_pct": 0.0, "dns_ms": 20.0, "note": "晚高峰"},
]


class TestBroadbandLog(unittest.TestCase):
    def test_summarize_evening_vs_offpeak(self):
        s = summarize(ROWS, plan=300)
        self.assertEqual(s["count"], 3)
        self.assertEqual(s["evening_median"], 160.0)
        self.assertEqual(s["offpeak_median"], 290.0)
        self.assertEqual(s["below_plan_pct"], 66.7)

    def test_log_roundtrip(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "log.csv"
            for row in ROWS:
                append_log(path, row)
            loaded = read_log(path)
            self.assertEqual(len(loaded), 3)
            self.assertEqual(loaded[0]["download_mbps"], 290.0)
            self.assertEqual(loaded[1]["note"], "晚高峰")

    def test_report_html(self):
        html = report_html(ROWS, plan=300)
        self.assertIn("家庭宽带日志报告", html)
        self.assertIn("晚高峰", html)
        self.assertIn("<svg", html)
        self.assertNotIn("公网 IP。</p>\n<p>", html)  # sanity: single disclaimer

    def test_empty_summary(self):
        self.assertIn("空", summary_text([]))


if __name__ == "__main__":
    unittest.main()
