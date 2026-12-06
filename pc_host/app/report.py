"""Generate a Markdown run summary for the PC host mainline.

Usage:
    python pc_host/app/report.py --out docs/pc/reports/host_summary.md
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from pc_host.app.alerts import AlertEngine  # noqa: E402
from pc_host.app.host import HostStore  # noqa: E402
from pc_host.app.source_events import SourceEventLog  # noqa: E402


STATUS_ZH = {"ok": "检测到", "no_detection": "未检测到", "invalid": "无效"}
LABEL_ZH = {"scratch": "划痕", "dent": "凹坑", "crack": "裂纹", "stain": "污渍"}
KIND_ZH = {
    "NO_DETECTION": "连续未检测到",
    "LOW_CONFIDENCE": "低置信度",
    "SOURCE_STALE": "数据源超时",
    "SOURCE_RECOVERED": "数据源恢复",
}
SEV_ZH = {"info": "提示", "warning": "警告", "error": "错误", "critical": "严重"}
STATE_ZH = {
    "CONNECTED": "已连接", "CONNECTING": "连接中", "DISCONNECTED": "已断开",
    "OPEN": "已打开", "IDLE": "空闲", "ERROR": "错误", "STALE": "超时",
}


def _zh_status(value: object) -> str:
    return STATUS_ZH.get(str(value), str(value))


def _zh_labels(value: object) -> str:
    text = str(value or "")
    if not text or text == "-":
        return "-"
    return "、".join(LABEL_ZH.get(x, x) for x in text.split(","))


def _zh_dict(data: dict, mapping: dict[str, str]) -> dict:
    return {mapping.get(str(k), str(k)): v for k, v in data.items()}


def _zh_label_dict(data: dict) -> dict:
    out: dict[str, int] = {}
    for key, value in data.items():
        for raw in str(key).split(","):
            label = LABEL_ZH.get(raw.strip(), raw.strip())
            out[label] = out.get(label, 0) + int(value)
    return out


def _zh_detail(value: object) -> str:
    text = str(value or "")
    text = re.sub(r"(\d+) consecutive frames with no detection", r"\1 帧连续未检测到", text)
    text = re.sub(r"(\d+) consecutive frames with max_score < ([\d.]+)",
                  r"\1 帧连续低于分数 \2", text)
    text = re.sub(r"no valid frame for >= (\d+)s", r"连续 \1 秒无有效帧", text)
    text = text.replace("valid frame received after stale interval", "数据源恢复，收到有效帧")
    return text


def _counts(rows: list[dict], key: str) -> dict[str, int]:
    return dict(Counter(str(r.get(key, "")) for r in rows))


def build_report(
    store: HostStore,
    alerts: AlertEngine,
    events: SourceEventLog,
    *,
    recent_frames: int = 10,
    recent_alerts: int = 20,
    recent_events: int = 20,
) -> str:
    summary = store.summary()
    frames = store.recent(limit=recent_frames)
    alert_rows = alerts.recent(limit=recent_alerts)
    event_rows = events.recent(limit=recent_events)
    lines = [
        "# PC 上位机运行摘要",
        "",
        f"- 生成时间：`{datetime.now().astimezone().isoformat(timespec='seconds')}`",
        f"- 数据库：`{store.db_path}`",
        f"- 告警文件：`{alerts.path}`",
        f"- 来源事件：`{events.path}`",
        "",
        "## 帧统计",
        "",
        f"- 总帧数：**{summary['total']}**",
        f"- 有效帧：**{summary['valid']}**",
        f"- 无效帧：**{summary['invalid']}**",
        f"- 重复投递：**{summary.get('duplicates', 0)}**",
        f"- 状态分布：`{json.dumps(_zh_dict(summary['status'], STATUS_ZH), ensure_ascii=False)}`",
        f"- 类别分布：`{json.dumps(_zh_label_dict(summary['labels']), ensure_ascii=False)}`",
        f"- 延迟：`{json.dumps(summary.get('latency', {}), ensure_ascii=False)}`",
        "",
        "## 最近帧",
        "",
    ]
    if frames:
        lines += ["| 时间 | 状态 | 类别 | 分数 | 推理(ms) | 模型 | 帧编号 |",
                  "|---|---|---|---|---|---|---|"]
        for r in frames:
            lines.append(
                f"| {r['received_at']} | {_zh_status(r['status'])} | {_zh_labels(r['labels'])} | "
                f"{r['max_score']} | {r['inference_ms']} | {r['model'] or '-'} | {r['message_id']} |"
            )
    else:
        lines.append("（无）")

    lines += ["", "## 告警", "", f"- 总数（最近 {recent_alerts} 条）：**{len(alert_rows)}**"]
    if alert_rows:
        lines += ["", "| 时间 | 类型 | 级别 | 详情 |", "|---|---|---|---|"]
        for a in alert_rows:
            lines.append(
                f"| {a.get('at', '')} | {KIND_ZH.get(str(a.get('kind', '')), a.get('kind', ''))} | "
                f"{SEV_ZH.get(str(a.get('severity', '')), a.get('severity', ''))} | "
                f"{_zh_detail(a.get('detail', ''))} |"
            )
        lines += ["", f"- 分类计数：`{json.dumps(_counts(alert_rows, 'kind'), ensure_ascii=False)}`"]
    else:
        lines.append("（无）")

    lines += ["", "## 来源事件", "", f"- 总数（最近 {recent_events} 条）：**{len(event_rows)}**"]
    if event_rows:
        lines += ["", "| 时间 | 数据源 | 状态 | 详情 |", "|---|---|---|---|"]
        for e in event_rows:
            lines.append(
                f"| {e.get('at', '')} | {e.get('source', '')} | "
                f"{STATE_ZH.get(str(e.get('state', '')), e.get('state', ''))} | "
                f"{e.get('detail', '')} |"
            )
        lines += ["", f"- 状态计数：`{json.dumps(_counts(event_rows, 'state'), ensure_ascii=False)}`"]
    else:
        lines.append("（无）")
    lines.append("")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Generate a Markdown PC-host run summary")
    p.add_argument("--db", default="pc_host/storage/host.db")
    p.add_argument("--alerts", default="pc_host/storage/alerts.jsonl")
    p.add_argument("--source-events", default="pc_host/storage/source_events.jsonl")
    p.add_argument("--out", default="docs/pc/reports/host_summary.md")
    args = p.parse_args(argv)

    store = HostStore(args.db)
    try:
        text = build_report(store, AlertEngine(args.alerts), SourceEventLog(args.source_events))
    finally:
        store.close()
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(text, encoding="utf-8")
    print(f"REPORT_WRITTEN {out} bytes={out.stat().st_size}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())