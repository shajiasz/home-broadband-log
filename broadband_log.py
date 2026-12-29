#!/usr/bin/env python3
"""家庭宽带日志 — record your home broadband quality over time.

Measures download/upload throughput, latency, jitter, packet loss and
DNS response time, appends one row to a CSV log, and can turn the log
into a one-page HTML report (overall stats, evening-peak vs off-peak
comparison, chart). Useful for understanding your own network and for
showing concrete numbers when you talk to your ISP's support.

只测自己家的网络，间隔合理，不自动投诉。报告不包含账号、地址或公网 IP。

No third-party dependencies. Usage:
    python3 broadband_log.py measure                 # one measurement
    python3 broadband_log.py measure --plan 300      # note your plan (Mbps)
    python3 broadband_log.py watch --every 30        # every 30 minutes
    python3 broadband_log.py report --plan 300       # HTML report
    python3 broadband_log.py summary                 # text summary
"""

from __future__ import annotations

import argparse
import csv
import socket
import statistics
import sys
import time
import urllib.request
from datetime import datetime
from pathlib import Path

FIELDS = ["timestamp", "download_mbps", "upload_mbps", "latency_ms",
          "jitter_ms", "loss_pct", "dns_ms", "note"]
DOWN_URL = "https://speed.cloudflare.com/__down?bytes={n}"
UP_URL = "https://speed.cloudflare.com/__up"
LATENCY_TARGETS = [("223.5.5.5", 53), ("119.29.29.29", 53), ("1.1.1.1", 443)]
EVENING = range(19, 24)  # 19:00-23:59, typical evening peak


# ---------- measurement ----------

def measure_dns(host: str = "www.baidu.com") -> float | None:
    start = time.perf_counter()
    try:
        socket.gethostbyname(host)
    except OSError:
        return None
    return round((time.perf_counter() - start) * 1000, 1)


def measure_latency(rounds: int = 5) -> tuple[float | None, float | None, float]:
    """TCP-connect timing to a few public resolvers. Returns
    (avg_ms, jitter_ms, loss_pct)."""
    samples: list[float] = []
    attempts = 0
    for _ in range(rounds):
        for host, port in LATENCY_TARGETS:
            attempts += 1
            start = time.perf_counter()
            try:
                with socket.create_connection((host, port), timeout=3):
                    samples.append((time.perf_counter() - start) * 1000)
            except OSError:
                pass
    if not samples:
        return None, None, 100.0
    jitter = statistics.pstdev(samples) if len(samples) > 1 else 0.0
    loss = 100 * (attempts - len(samples)) / attempts
    return round(statistics.mean(samples), 1), round(jitter, 1), round(loss, 1)


def measure_download(nbytes: int = 10_000_000, url: str | None = None) -> float | None:
    req = urllib.request.Request(url or DOWN_URL.format(n=nbytes),
                                 headers={"User-Agent": "home-broadband-log"})
    start = time.perf_counter()
    got = 0
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            while True:
                chunk = resp.read(262144)
                if not chunk:
                    break
                got += len(chunk)
    except OSError:
        return None
    elapsed = time.perf_counter() - start
    if elapsed <= 0 or got == 0:
        return None
    return round(got * 8 / elapsed / 1_000_000, 1)


def measure_upload(nbytes: int = 2_000_000) -> float | None:
    data = b"0" * nbytes
    req = urllib.request.Request(
        UP_URL, data=data, method="POST",
        headers={"User-Agent": "home-broadband-log",
                 "Content-Type": "application/octet-stream"})
    start = time.perf_counter()
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            resp.read()
    except OSError:
        return None
    elapsed = time.perf_counter() - start
    return round(nbytes * 8 / elapsed / 1_000_000, 1) if elapsed > 0 else None


def measure_once(note: str = "", do_upload: bool = True,
                 down_bytes: int = 10_000_000) -> dict:
    latency, jitter, loss = measure_latency()
    return {
        "timestamp": datetime.now().astimezone().isoformat(timespec="seconds"),
        "download_mbps": measure_download(down_bytes),
        "upload_mbps": measure_upload() if do_upload else None,
        "latency_ms": latency,
        "jitter_ms": jitter,
        "loss_pct": loss,
        "dns_ms": measure_dns(),
        "note": note,
    }


# ---------- log file ----------

def append_log(path: Path, row: dict) -> None:
    exists = path.exists()
    with open(path, "a", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=FIELDS)
        if not exists:
            writer.writeheader()
        writer.writerow({k: ("" if row.get(k) is None else row[k]) for k in FIELDS})


def read_log(path: Path) -> list[dict]:
    if not path.exists():
        return []
    rows = []
    with open(path, newline="", encoding="utf-8") as fh:
        for raw in csv.DictReader(fh):
            row = {"timestamp": raw.get("timestamp", ""), "note": raw.get("note", "")}
            for key in FIELDS[1:-1]:
                try:
                    row[key] = float(raw[key]) if raw.get(key) else None
                except ValueError:
                    row[key] = None
            rows.append(row)
    return rows


# ---------- analysis ----------

def _vals(rows: list[dict], key: str) -> list[float]:
    return [r[key] for r in rows if r.get(key) is not None]


def _hour(row: dict) -> int | None:
    try:
        return datetime.fromisoformat(row["timestamp"]).hour
    except (ValueError, KeyError):
        return None


def summarize(rows: list[dict], plan: float | None = None) -> dict:
    down = _vals(rows, "download_mbps")
    evening = [r["download_mbps"] for r in rows
               if r.get("download_mbps") is not None and _hour(r) in EVENING]
    offpeak = [r["download_mbps"] for r in rows
               if r.get("download_mbps") is not None and _hour(r) not in EVENING]
    def med(xs): return round(statistics.median(xs), 1) if xs else None
    result = {
        "count": len(rows),
        "download_median": med(down),
        "download_min": min(down) if down else None,
        "download_max": max(down) if down else None,
        "evening_median": med(evening),
        "offpeak_median": med(offpeak),
        "evening_count": len(evening),
        "latency_median": med(_vals(rows, "latency_ms")),
        "loss_max": max(_vals(rows, "loss_pct"), default=None),
    }
    if plan and down:
        result["below_plan_pct"] = round(
            100 * sum(1 for v in down if v < plan * 0.8) / len(down), 1)
        result["plan"] = plan
    return result


def summary_text(rows: list[dict], plan: float | None = None) -> str:
    s = summarize(rows, plan)
    if not s["count"]:
        return "日志还是空的，先运行 measure 测一次。"
    lines = [
        f"共 {s['count']} 次测量",
        f"下载速度中位数 {s['download_median']} Mbps"
        f"（最低 {s['download_min']}，最高 {s['download_max']}）",
    ]
    if s["evening_median"] is not None and s["offpeak_median"] is not None:
        lines.append(
            f"晚高峰（19–24 点，{s['evening_count']} 次）中位数 "
            f"{s['evening_median']} Mbps，非高峰 {s['offpeak_median']} Mbps")
    if s["latency_median"] is not None:
        lines.append(f"延迟中位数 {s['latency_median']} ms，最大丢包 {s['loss_max']}%")
    if plan:
        lines.append(f"低于套餐速度 80%（{plan * 0.8:.0f} Mbps）的测量占 "
                     f"{s.get('below_plan_pct', 0)}%")
    return "\n".join(lines)


def report_html(rows: list[dict], plan: float | None = None) -> str:
    s = summarize(rows, plan)
    points = [(r["timestamp"], r["download_mbps"]) for r in rows
              if r.get("download_mbps") is not None]
    chart = ""
    if len(points) >= 2:
        vmax = max(v for _, v in points) * 1.1 or 1
        w, h = 720, 200
        coords = " ".join(
            f"{i * w / (len(points) - 1):.1f},{h - v / vmax * h:.1f}"
            for i, (_, v) in enumerate(points))
        chart = (f'<svg viewBox="0 0 {w} {h}" style="width:100%;background:#f7f7f7">'
                 f'<polyline points="{coords}" fill="none" stroke="#2563eb" '
                 f'stroke-width="2"/></svg>'
                 f'<p style="color:#666">下载速度（Mbps），最高刻度约 {vmax:.0f}</p>')
    table_rows = "".join(
        f"<tr><td>{r['timestamp']}</td><td>{r.get('download_mbps') or ''}</td>"
        f"<td>{r.get('upload_mbps') or ''}</td><td>{r.get('latency_ms') or ''}</td>"
        f"<td>{r.get('loss_pct') if r.get('loss_pct') is not None else ''}</td>"
        f"<td>{r.get('note', '')}</td></tr>"
        for r in rows[-30:])
    summary = summary_text(rows, plan).replace("\n", "<br>")
    return f"""<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="utf-8">
<title>家庭宽带日志报告</title>
<style>body{{font-family:system-ui,sans-serif;max-width:760px;margin:24px auto;
padding:0 16px;line-height:1.7}}table{{border-collapse:collapse;width:100%}}
td,th{{border:1px solid #ddd;padding:6px 8px;text-align:left;font-size:14px}}</style>
</head><body>
<h1>家庭宽带日志报告</h1>
<p>{summary}</p>
{chart}
<h2>最近记录</h2>
<table><tr><th>时间</th><th>下载 Mbps</th><th>上传 Mbps</th>
<th>延迟 ms</th><th>丢包 %</th><th>备注</th></tr>{table_rows}</table>
<p style="color:#666">说明：测速结果受测试方式（有线/WiFi）、家中同时上网设备、
测速服务器距离等影响，单次结果不代表运营商承诺值；长期记录的趋势更有参考价值。
本报告不包含账号、地址或公网 IP。</p>
</body></html>"""


# ---------- CLI ----------

def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--log", default="broadband-log.csv", help="CSV log path")
    sub = parser.add_subparsers(dest="cmd", required=True)
    p_measure = sub.add_parser("measure", help="measure once and append to log")
    p_measure.add_argument("--note", default="", help="e.g. 有线 / WiFi 5G / 晚高峰")
    p_measure.add_argument("--no-upload", action="store_true")
    p_watch = sub.add_parser("watch", help="measure repeatedly")
    p_watch.add_argument("--every", type=int, default=30, help="minutes (min 5)")
    p_watch.add_argument("--note", default="")
    p_report = sub.add_parser("report", help="write HTML report")
    p_report.add_argument("--plan", type=float, help="your plan speed in Mbps")
    p_report.add_argument("--out", default="broadband-report.html")
    p_summary = sub.add_parser("summary", help="print text summary")
    p_summary.add_argument("--plan", type=float)
    args = parser.parse_args(argv)
    log_path = Path(args.log)

    if args.cmd == "measure":
        row = measure_once(args.note, do_upload=not args.no_upload)
        append_log(log_path, row)
        print(row)
        print(f"已记录到 {log_path}")
    elif args.cmd == "watch":
        every = max(args.every, 5)
        print(f"每 {every} 分钟测一次，Ctrl+C 停止。日志：{log_path}")
        try:
            while True:
                row = measure_once(args.note)
                append_log(log_path, row)
                print(row["timestamp"], "下载", row["download_mbps"],
                      "Mbps 延迟", row["latency_ms"], "ms", flush=True)
                time.sleep(every * 60)
        except KeyboardInterrupt:
            print("\n已停止。")
    elif args.cmd == "report":
        rows = read_log(log_path)
        Path(args.out).write_text(report_html(rows, args.plan), encoding="utf-8")
        print(summary_text(rows, args.plan))
        print(f"报告已写入 {args.out}")
    elif args.cmd == "summary":
        print(summary_text(read_log(log_path), args.plan))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
