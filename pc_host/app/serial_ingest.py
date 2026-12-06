"""K230 v1 检测帧的串口/回放接入层（OFFLINE / REPLAY ONLY）。

能力边界（必须如实标注）：
- 支持**文件回放**（--replay）与**脚本化 fake transport**：解析、校验、JSONL 落盘、统计、重连模拟全部可离线验证。
- 真实串口（--port）代码路径已实现，但**未在真实 K230 / USB CDC 上验证**；pyserial 未锁定依赖。
- 不接相机、不做推理、不伪造实时数据；UI 标题固定写 REPLAY。

模块结构：
- ``FrameSplitter``：字节流 → 完整行（处理半行/粘包，超长缓冲丢弃并计数）。
- ``FrameProcessor``：UTF-8 解码 → ``validate_json`` → 合法帧写 JSONL（raw + received_at + message），非法帧计数+原因。
- ``FakeTransport`` / ``RealSerialTransport``：读接口统一为 ``read(size, timeout) -> bytes``。
- ``run_ingest``：读循环 + 断线退避重连（0.5/1/2/5 s），单次断线不退出、不丢已写记录。
- CLI：``python -m pc_host.app.serial_ingest --replay <log> --out <jsonl> --headless``。
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Callable, Iterable, Iterator, Protocol

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:  # 允许 `python pc_host/app/serial_ingest.py` 直接运行
    sys.path.insert(0, str(REPO_ROOT))

from pc_host.protocol.k230_detection import MAX_FRAME_BYTES, validate_json  # noqa: E402

try:  # pyserial 为可选依赖：未安装时仅 --port 路径不可用，离线回放不受影响
    import serial as _pyserial

    ClearCommError: type[BaseException] = getattr(_pyserial, "ClearCommError", _pyserial.SerialException)
except ImportError:  # pragma: no cover - 由导入分支决定
    _pyserial = None

    class ClearCommError(Exception):  # type: ignore[no-redef]
        """pyserial 缺失时的占位异常，便于测试注入同名错误。"""


# 串口读/关闭可恢复错误：断线、USB 拔出、权限被占、设备消失（含 pyserial SerialException/OSError）
TRANSPORT_ERRORS: tuple[type[BaseException], ...] = (ClearCommError, PermissionError, OSError)


class DependencyError(RuntimeError):
    """依赖缺失/配置错误（如 pyserial 未安装）：不可重连，CLI 立即 exit 2。"""


# 只有可恢复的传输错误才进入 0.5/1/2/5 s 退避；DependencyError/ConfigError 直接上抛
DISCONNECT_ERRORS: tuple[type[BaseException], ...] = TRANSPORT_ERRORS
DEFAULT_RECONNECT_DELAYS = (0.5, 1.0, 2.0, 5.0)
MAX_LINE_BUFFER = 65536
READ_SIZE = 4096


def _now_iso() -> str:
    return datetime.now().astimezone().isoformat(timespec="milliseconds")


class FrameSplitter:
    """把任意切分的字节块还原成完整行；空行跳过；超过 MAX_LINE_BUFFER 的残行被丢弃并计数。"""

    def __init__(self, max_buffer: int = MAX_LINE_BUFFER) -> None:
        self._buf = bytearray()
        self.max_buffer = max_buffer
        self.dropped_oversize = 0

    def feed(self, chunk: bytes) -> list[bytes]:
        self._buf.extend(chunk)
        lines: list[bytes] = []
        while True:
            idx = self._buf.find(b"\n")
            if idx < 0:
                break
            line = bytes(self._buf[:idx])
            del self._buf[: idx + 1]
            if line.endswith(b"\r"):
                line = line[:-1]
            if not line.strip():
                continue
            if len(line) > self.max_buffer:
                # 完整行同样执行上限检查：过长的“行”不作为帧交给校验器
                self.dropped_oversize += 1
                continue
            lines.append(line)
        if len(self._buf) > self.max_buffer:
            # 不完整且超长：丢弃残行（下一行从新缓冲开始），避免内存无限增长
            self._buf.clear()
            self.dropped_oversize += 1
        return lines

    def discard_partial(self) -> int:
        """断线时丢弃未完成缓冲，返回丢弃的字节数（供统计，避免半帧拼接进下一连接）。"""
        dropped = len(self._buf)
        self._buf.clear()
        return dropped

    def flush(self) -> list[bytes]:
        """流结束时把无换行结尾的残行交给校验（日志文件常无末尾换行）。"""
        if not self._buf:
            return []
        line = bytes(self._buf)
        self._buf.clear()
        line = line.rstrip(b"\r")
        return [line] if line.strip() else []


@dataclass
class IngestStats:
    valid: int = 0
    invalid: int = 0
    reconnects: int = 0
    disconnects: int = 0
    bytes_read: int = 0
    oversize_dropped: int = 0
    partial_dropped: int = 0
    partial_bytes_dropped: int = 0
    started_at: str = field(default_factory=_now_iso)
    finished_at: str = ""
    invalid_reasons: Counter = field(default_factory=Counter)

    def as_dict(self) -> dict:
        return {
            "valid": self.valid,
            "invalid": self.invalid,
            "reconnects": self.reconnects,
            "disconnects": self.disconnects,
            "bytes_read": self.bytes_read,
            "oversize_dropped": self.oversize_dropped,
            "partial_dropped": self.partial_dropped,
            "partial_bytes_dropped": self.partial_bytes_dropped,
            "invalid_reasons": dict(sorted(self.invalid_reasons.items())),
            "started_at": self.started_at,
            "finished_at": self.finished_at or _now_iso(),
            "mode": "OFFLINE/REPLAY",
        }


@dataclass
class Record:
    received_at: str
    raw: str
    valid: bool
    message: dict | None
    codes: list[str]
    issues: list[dict]


class FrameProcessor:
    """逐行校验并把合法帧追加写入 JSONL（写入失败向上抛，由调用方决定）。"""

    def __init__(
        self,
        out_path: Path | str | None,
        invalid_path: Path | str | None = None,
        clock: Callable[[], str] = _now_iso,
    ) -> None:
        self.out_path = Path(out_path) if out_path else None
        self.invalid_path = Path(invalid_path) if invalid_path else None
        self.clock = clock
        self.stats = IngestStats()
        self.frames: list[Record] = []
        self._out = None
        self._invalid = None
        if self.out_path:
            self.out_path.parent.mkdir(parents=True, exist_ok=True)
            self._out = self.out_path.open("a", encoding="utf-8", newline="\n")
        if self.invalid_path:
            self.invalid_path.parent.mkdir(parents=True, exist_ok=True)
            self._invalid = self.invalid_path.open("a", encoding="utf-8", newline="\n")

    def close(self) -> None:
        for handle in (self._out, self._invalid):
            if handle:
                handle.close()
        self._out = self._invalid = None
        self.stats.finished_at = self.clock()

    def __enter__(self) -> "FrameProcessor":
        return self

    def __exit__(self, *exc) -> None:
        self.close()

    def process(self, raw: bytes) -> Record:
        received_at = self.clock()
        if len(raw) > MAX_FRAME_BYTES:
            # 帧级上限：合法 JSON 但超过协议单行上限也必须拒绝（V017），且绝不写入 JSONL
            text = raw[:256].decode("utf-8", errors="replace")
            issue = {
                "code": "V017_STREAM_LINE_INVALID",
                "path": "$",
                "message": f"frame exceeds MAX_FRAME_BYTES={MAX_FRAME_BYTES} (got {len(raw)})",
            }
            self.stats.invalid += 1
            self.stats.invalid_reasons["V017_STREAM_LINE_INVALID"] += 1
            record = Record(received_at, text, False, None, ["V017_STREAM_LINE_INVALID"], [issue])
            self.frames.append(record)
            if self._invalid:
                self._invalid.write(json.dumps(
                    {"received_at": received_at, "raw": text, "codes": ["V017_STREAM_LINE_INVALID"],
                     "issues": [issue], "bytes": len(raw)},
                    ensure_ascii=False,
                ) + "\n")
                self._invalid.flush()
            return record
        text = raw.decode("utf-8", errors="replace").strip()
        result = validate_json(text)
        if result.ok and result.data is not None:
            record = Record(received_at, text, True, result.data, [], [])
            self.stats.valid += 1
            self.frames.append(record)
            if self._out:
                self._out.write(json.dumps(
                    {"received_at": received_at, "raw": text, "message": result.data},
                    ensure_ascii=False,
                ) + "\n")
                self._out.flush()
            return record
        issues = [{"code": i.code, "path": i.path, "message": i.message} for i in result.issues]
        codes = [i.code for i in result.issues]
        self.stats.invalid += 1
        for code in codes:
            self.stats.invalid_reasons[code] += 1
        record = Record(received_at, text, False, None, codes, issues)
        self.frames.append(record)
        if self._invalid:
            self._invalid.write(json.dumps(
                {"received_at": received_at, "raw": text, "codes": codes, "issues": issues},
                ensure_ascii=False,
            ) + "\n")
            self._invalid.flush()
        return record


class FakeTransport:
    """脚本化传输：按顺序返回字节块；元素为异常实例时在 read() 中抛出（模拟断线）。"""

    def __init__(self, chunks: Iterable[bytes | BaseException], name: str = "fake") -> None:
        self._chunks = list(chunks)
        self.name = name
        self.closed = False

    def read(self, size: int, timeout: float) -> bytes:
        if not self._chunks:
            return b""
        item = self._chunks.pop(0)
        if isinstance(item, BaseException):
            raise item
        return bytes(item)

    def close(self) -> None:
        self.closed = True


class RealSerialTransport:
    """真实串口（pyserial）。**未在真实硬件上验证**；pyserial 未安装时构造直接报错。"""

    def __init__(self, port: str, baud: int = 115200, timeout: float = 0.2) -> None:
        if _pyserial is None:
            raise DependencyError("pyserial 未安装：真实串口路径不可用；请用 --replay 做离线验证或先锁定依赖")
        self.name = f"serial:{port}@{baud}"
        self._serial = _pyserial.Serial(port=port, baudrate=baud, timeout=timeout)

    def read(self, size: int, timeout: float) -> bytes:
        self._serial.timeout = timeout
        return self._serial.read(size) or b""

    def close(self) -> None:
        try:
            self._serial.close()
        except Exception:  # noqa: BLE001 - 关闭失败不应掩盖原始断线
            pass


class SerialLike(Protocol):
    name: str

    def read(self, size: int, timeout: float) -> bytes: ...

    def close(self) -> None: ...


def _drop_partial(splitter: "FrameSplitter", stats: "IngestStats",
                  emit: Callable[[str], None]) -> None:
    dropped = splitter.discard_partial()
    if dropped:
        stats.partial_dropped += 1
        stats.partial_bytes_dropped += dropped
        emit(f"PARTIAL_DROPPED bytes={dropped}")


def run_ingest(
    transport_factory: Callable[[], SerialLike],
    processor: FrameProcessor,
    *,
    max_frames: int | None = None,
    read_size: int = READ_SIZE,
    read_timeout: float = 0.2,
    reconnect_delays: tuple[float, ...] = DEFAULT_RECONNECT_DELAYS,
    sleep: Callable[[float], None] = time.sleep,
    idle_polls_before_exit: int = 3,
    log: Callable[[str], None] | None = None,
) -> IngestStats:
    """读循环：解析→校验→落盘；读/关闭错误触发退避重连，单次断线不退出。"""
    splitter = FrameSplitter()
    transport: SerialLike | None = None
    failures = 0
    idle_polls = 0
    stats = processor.stats
    emit = log or (lambda msg: print(msg, file=sys.stderr))
    try:
        while True:
            if transport is None:
                try:
                    transport = transport_factory()
                except DISCONNECT_ERRORS as exc:
                    # 构造失败（端口被占/设备消失/pyserial 缺失）与 read() 失败同等对待：计断线、退避、重试
                    failures += 1
                    stats.disconnects += 1
                    emit(f"DISCONNECT construct {type(exc).__name__}: {exc}")
                    _drop_partial(splitter, stats, emit)
                    delay = reconnect_delays[min(failures - 1, len(reconnect_delays) - 1)]
                    emit(f"RECONNECT_WAIT {delay:.1f}s")
                    sleep(delay)
                    continue
                if failures:
                    stats.reconnects += 1
                    emit(f"RECONNECT ok attempt={failures} transport={getattr(transport, 'name', '?')}")
            try:
                chunk = transport.read(read_size, read_timeout)
            except TRANSPORT_ERRORS as exc:
                failures += 1
                stats.disconnects += 1
                emit(f"DISCONNECT {type(exc).__name__}: {exc}")
                try:
                    transport.close()
                finally:
                    transport = None
                _drop_partial(splitter, stats, emit)
                delay = reconnect_delays[min(failures - 1, len(reconnect_delays) - 1)]
                emit(f"RECONNECT_WAIT {delay:.1f}s")
                sleep(delay)
                continue
            if not chunk:
                idle_polls += 1
                if idle_polls >= idle_polls_before_exit:
                    for raw in splitter.flush():
                        processor.process(raw)
                    return stats
                continue
            idle_polls = 0
            failures = 0
            stats.bytes_read += len(chunk)
            for raw in splitter.feed(chunk):
                processor.process(raw)
                if max_frames is not None and len(processor.frames) >= max_frames:
                    stats.oversize_dropped = splitter.dropped_oversize
                    return stats
    finally:
        stats.oversize_dropped = splitter.dropped_oversize
        if transport is not None:
            transport.close()


def replay_file(
    path: Path | str,
    out_path: Path | str | None,
    *,
    invalid_path: Path | str | None = None,
    max_frames: int | None = None,
    chunk_size: int = 1024,
    log: Callable[[str], None] | None = None,
) -> FrameProcessor:
    """把日志文件按块喂给 fake transport（块边界会切出半行，用于验证拼接）。"""
    data = Path(path).read_bytes()
    chunks = [data[i : i + chunk_size] for i in range(0, len(data), chunk_size)] or [b""]
    processor = FrameProcessor(out_path, invalid_path)
    run_ingest(lambda: FakeTransport(chunks, name=f"replay:{Path(path).name}"), processor,
               max_frames=max_frames, log=log)
    processor.close()
    return processor


def frame_row(record: Record) -> dict:
    """UI/headless 共用的展示行：类别、分数、trigger_id、时间戳、状态。"""
    msg = record.message or {}
    dets = msg.get("detections") or []
    result = msg.get("result") or {}
    capture = msg.get("capture") or {}
    labels = ",".join(d.get("label", "?") for d in dets) if dets else "-"
    return {
        "received_at": record.received_at,
        "status": result.get("status", "-"),
        "class": labels,
        "score": result.get("max_score"),
        "trigger_id": capture.get("trigger_id"),
        "trigger_timestamp": capture.get("trigger_timestamp"),
        "message_id": msg.get("message_id", "-"),
        "valid": record.valid,
    }


def format_headless(processor: FrameProcessor) -> str:
    lines = []
    for i, record in enumerate(processor.frames, start=1):
        if record.valid:
            row = frame_row(record)
            lines.append(
                f"FRAME {i} valid=True status={row['status']} class={row['class']} "
                f"score={row['score']} trigger_id={row['trigger_id']} "
                f"trigger_timestamp={row['trigger_timestamp']} message_id={row['message_id']}"
            )
        else:
            lines.append(f"FRAME {i} valid=False codes={','.join(record.codes)} raw={record.raw[:80]!r}")
    lines.append("SUMMARY " + json.dumps(processor.stats.as_dict(), ensure_ascii=False))
    return "\n".join(lines)


def launch_replay_ui(processor: FrameProcessor, *, smoke_ms: int | None = None) -> None:
    """Tkinter 回放查看器（REPLAY ONLY）：显示类别/分数/trigger_id/时间戳。"""
    import tkinter as tk
    from tkinter import ttk

    root = tk.Tk()
    root.title("K230 上位机 — REPLAY (OFFLINE, NOT LIVE)")
    root.geometry("980x460")
    top = tk.Frame(root)
    top.pack(fill="x", padx=8, pady=6)
    tk.Label(top, text="REPLAY ONLY — 回放日志，非实时采集，未接相机/串口", fg="#b00020",
             font=("Segoe UI", 10, "bold")).pack(side="left")
    tk.Label(top, text=f"frames={len(processor.frames)} valid={processor.stats.valid} "
                       f"invalid={processor.stats.invalid}", fg="#333").pack(side="right")

    cols = ("received_at", "status", "class", "score", "trigger_id", "trigger_timestamp", "message_id")
    tree = ttk.Treeview(root, columns=cols, show="headings", height=14)
    headings = {
        "received_at": "received_at", "status": "status", "class": "class", "score": "score",
        "trigger_id": "trigger_id", "trigger_timestamp": "trigger_timestamp", "message_id": "message_id",
    }
    widths = {"received_at": 200, "status": 90, "class": 100, "score": 70, "trigger_id": 70,
              "trigger_timestamp": 210, "message_id": 190}
    for col in cols:
        tree.heading(col, text=headings[col])
        tree.column(col, width=widths[col], anchor="w")
    for record in processor.frames:
        if not record.valid:
            continue
        row = frame_row(record)
        tree.insert("", "end", values=(
            row["received_at"], row["status"], row["class"],
            "" if row["score"] is None else f"{row['score']:.3f}",
            "" if row["trigger_id"] is None else row["trigger_id"],
            row["trigger_timestamp"] or "", row["message_id"],
        ))
    tree.pack(fill="both", expand=True, padx=8, pady=(0, 8))
    bottom = tk.Frame(root)
    bottom.pack(fill="x", padx=8, pady=(0, 8))
    tk.Label(bottom, text=json.dumps(processor.stats.as_dict(), ensure_ascii=False), fg="#555").pack(side="left")
    tk.Button(bottom, text="关闭 (Esc)", command=root.destroy).pack(side="right")
    root.bind("<Escape>", lambda _e: root.destroy())
    if smoke_ms is not None:
        root.after(smoke_ms, root.destroy)
    root.mainloop()


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="K230 v1 检测帧串口/回放接入（OFFLINE/REPLAY ONLY）")
    src = p.add_mutually_exclusive_group(required=True)
    src.add_argument("--replay", metavar="LOG", help="回放日志文件（真实串口抓取或 T16 证据）")
    src.add_argument("--port", metavar="COMn", help="真实串口（未验证路径；需要 pyserial）")
    p.add_argument("--baud", type=int, default=115200)
    p.add_argument("--out", default=str(REPO_ROOT / "pc_host" / "samples" / "t56_replay.jsonl"),
                   help="合法帧 JSONL 输出路径（追加写）")
    p.add_argument("--invalid-log", default=None, help="可选：非法行明细 JSONL")
    p.add_argument("--headless", action="store_true", help="不弹窗，只打印帧摘要与统计")
    p.add_argument("--smoke-ui", action="store_true", help="构建 UI 后自动关闭（需桌面）")
    p.add_argument("--smoke-ms", type=int, default=800)
    p.add_argument("--max-frames", type=int, default=None)
    p.add_argument("--read-timeout", type=float, default=0.2)
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        if args.replay:
            processor = replay_file(args.replay, args.out, invalid_path=args.invalid_log,
                                    max_frames=args.max_frames)
        else:
            processor = FrameProcessor(args.out, args.invalid_log)
            try:
                run_ingest(lambda: RealSerialTransport(args.port, args.baud, args.read_timeout), processor,
                           max_frames=args.max_frames, read_timeout=args.read_timeout)
            finally:
                processor.close()
    except DependencyError as exc:  # 依赖缺失/配置错误：不重试、不 sleep，立即 exit 2
        print(f"ERROR 依赖/配置错误（不重试）: {exc}", file=sys.stderr)
        return 2
    except RuntimeError as exc:
        print(f"ERROR {exc}", file=sys.stderr)
        return 2
    except TRANSPORT_ERRORS as exc:  # 重连耗尽后仍失败（真实串口路径）
        print(f"ERROR 串口不可用: {exc}", file=sys.stderr)
        return 2

    if args.headless:
        print(format_headless(processor))
        return 0
    launch_replay_ui(processor, smoke_ms=args.smoke_ms if args.smoke_ui else None)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())