"""Pre-demo checks for the PC host mainline.

Checks are intentionally side-effect-free except for a short-lived probe file in
the database directory.  The tool never opens the production DB, never publishes
MQTT messages, and never resets a serial port.
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import shutil
import socket
import sys
import tempfile
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def _tcp_check(host: str, port: int, timeout: float = 1.5) -> dict:
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return {"name": "broker_tcp", "ok": True,
                    "detail": f"{host}:{port} reachable", "critical": True}
    except OSError as exc:
        return {"name": "broker_tcp", "ok": False,
                "detail": f"{host}:{port} unreachable: {exc}", "critical": True}


def _module_check(module: str) -> dict:
    found = importlib.util.find_spec(module) is not None
    return {"name": f"python_module:{module}", "ok": found,
            "detail": "installed" if found else "missing", "critical": True}


def _writable_check(path: Path) -> dict:
    parent = path.parent
    try:
        parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=parent, prefix=".host_probe_", delete=True) as fh:
            fh.write(b"ok")
            fh.flush()
        return {"name": "db_dir_writable", "ok": True,
                "detail": str(parent), "critical": True}
    except OSError as exc:
        return {"name": "db_dir_writable", "ok": False,
                "detail": f"{parent}: {exc}", "critical": True}


def _disk_check(path: Path, min_free_mb: int = 200) -> dict:
    try:
        free_mb = shutil.disk_usage(path).free // (1024 * 1024)
        ok = free_mb >= min_free_mb
        return {"name": "disk_free", "ok": ok,
                "detail": f"{free_mb} MB free (need >= {min_free_mb} MB)",
                "critical": True}
    except OSError as exc:
        return {"name": "disk_free", "ok": False, "detail": str(exc), "critical": True}


def _serial_check(expected: str | None) -> dict:
    try:
        from serial.tools import list_ports
        ports = sorted(p.device for p in list_ports.comports())
    except Exception as exc:  # pragma: no cover - driver-dependent
        return {"name": "serial_ports", "ok": False,
                "detail": f"pyserial unavailable: {exc}", "critical": False}
    if expected:
        ok = expected in ports
        return {"name": "serial_port", "ok": ok,
                "detail": f"{expected} {'found' if ok else 'not found'}; ports={ports}",
                "critical": True}
    return {"name": "serial_ports", "ok": True,
            "detail": f"ports={ports}", "critical": False}


def collect(broker_host: str = "127.0.0.1", broker_port: int = 1883,
            db: str = "pc_host/storage/host.db", serial_port: str | None = None) -> dict:
    db_path = Path(db)
    checks = [
        _module_check("serial"),
        _module_check("paho.mqtt.client"),
        _writable_check(db_path),
        _disk_check(db_path.parent),
        _tcp_check(broker_host, broker_port),
    ]
    if serial_port:
        checks.append(_serial_check(serial_port))
    ok = all(c["ok"] for c in checks if c.get("critical"))
    return {
        "ok": ok,
        "generated_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "checks": checks,
    }


def render_markdown(report: dict) -> str:
    lines = ["# PC Host 演示自检", "",
             f"- 时间：`{report['generated_at']}`",
             f"- 结果：**{'PASS' if report['ok'] else 'FAIL'}**", "",
             "| check | ok | critical | detail |", "|---|---|---|---|"]
    for c in report["checks"]:
        lines.append(
            f"| {c['name']} | {'YES' if c['ok'] else 'NO'} | "
            f"{'YES' if c.get('critical') else 'no'} | {c['detail']} |"
        )
    lines.append("")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="PC host pre-demo checks")
    p.add_argument("--broker", default="127.0.0.1")
    p.add_argument("--port", type=int, default=1883)
    p.add_argument("--db", default="pc_host/storage/host.db")
    p.add_argument("--serial", default=None)
    p.add_argument("--out", default=None, help="optional Markdown output path")
    p.add_argument("--json", action="store_true")
    args = p.parse_args(argv)
    report = collect(args.broker, args.port, args.db, args.serial)
    text = render_markdown(report)
    if args.out:
        out = Path(args.out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(text, encoding="utf-8")
        print(f"PREFLIGHT_REPORT {out} bytes={out.stat().st_size}")
    print(json.dumps(report, ensure_ascii=False) if args.json else text)
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())