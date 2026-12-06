"""serial_ingest 单元测试（离线；fake transport，无真实串口）。

覆盖：合法 ok / no_detection、非法 JSON、缺字段、半行、粘包、断线重连（PermissionError /
ClearCommError）、factory 构造失败退避、断线半帧丢弃计数、超长残行、超长完整行 V017、
混合文本日志回放、headless CLI。
"""

from __future__ import annotations

import io
import json
import sys
import tempfile
import time
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from pc_host.app import serial_ingest as si  # noqa: E402

DATA_DIR = Path(__file__).resolve().parent / "data"
OK_FRAME = (DATA_DIR / "t16_frame_ok.jsonl").read_bytes().strip()
NO_DET_FRAME = (DATA_DIR / "t16_frame_no_detection.jsonl").read_bytes().strip()


def read_jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


class FrameProcessingTests(unittest.TestCase):
    def test_valid_ok_frame_written_with_raw_and_received_at(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "frames.jsonl"
            processor = si.FrameProcessor(out)
            record = processor.process(OK_FRAME)
            processor.close()
            self.assertTrue(record.valid)
            self.assertEqual(processor.stats.valid, 1)
            rows = read_jsonl(out)
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0]["message"]["schema"], "k230.detection.v1")
            self.assertEqual(rows[0]["message"]["result"]["status"], "ok")
            self.assertTrue(rows[0]["received_at"])
            self.assertIn("trigger_id", rows[0]["raw"])
            display = si.frame_row(record)
            self.assertEqual(display["class"], "crack")
            self.assertAlmostEqual(display["score"], 0.5)
            self.assertEqual(display["trigger_id"], 3)

    def test_valid_no_detection_frame(self):
        with tempfile.TemporaryDirectory() as tmp:
            processor = si.FrameProcessor(Path(tmp) / "f.jsonl")
            record = processor.process(NO_DET_FRAME)
            processor.close()
            self.assertTrue(record.valid)
            display = si.frame_row(record)
            self.assertEqual(display["status"], "no_detection")
            self.assertEqual(display["class"], "-")
            self.assertEqual(display["trigger_id"], 1)

    def test_invalid_json_counted_and_continues(self):
        with tempfile.TemporaryDirectory() as tmp:
            invalid_log = Path(tmp) / "invalid.jsonl"
            processor = si.FrameProcessor(Path(tmp) / "f.jsonl", invalid_path=invalid_log)
            bad = processor.process(b"deprecated function")
            good = processor.process(OK_FRAME)
            processor.close()
            self.assertFalse(bad.valid)
            self.assertIn("V000_JSON_INVALID", bad.codes)
            self.assertTrue(good.valid)
            self.assertEqual(processor.stats.valid, 1)
            self.assertEqual(processor.stats.invalid, 1)
            self.assertEqual(processor.stats.invalid_reasons["V000_JSON_INVALID"], 1)
            rows = read_jsonl(invalid_log)
            self.assertEqual(rows[0]["codes"], ["V000_JSON_INVALID"])

    def test_missing_field_is_invalid(self):
        msg = json.loads(OK_FRAME)
        del msg["capture"]["trigger_id"]
        with tempfile.TemporaryDirectory() as tmp:
            processor = si.FrameProcessor(Path(tmp) / "f.jsonl")
            record = processor.process(json.dumps(msg).encode("utf-8"))
            processor.close()
            self.assertFalse(record.valid)
            self.assertIn("V003_FIELD_MISSING", record.codes)
            self.assertEqual(processor.stats.valid, 0)


class SplitterTests(unittest.TestCase):
    def test_half_line_across_chunks(self):
        half = len(OK_FRAME) // 2
        with tempfile.TemporaryDirectory() as tmp:
            processor = si.FrameProcessor(Path(tmp) / "f.jsonl")
            si.run_ingest(lambda: si.FakeTransport([OK_FRAME[:half], OK_FRAME[half:]]), processor,
                          sleep=lambda _s: None)
            processor.close()
            self.assertEqual(processor.stats.valid, 1)
            self.assertEqual(processor.stats.invalid, 0)

    def test_sticky_packets_in_one_chunk(self):
        with tempfile.TemporaryDirectory() as tmp:
            processor = si.FrameProcessor(Path(tmp) / "f.jsonl")
            si.run_ingest(lambda: si.FakeTransport([OK_FRAME + b"\n" + NO_DET_FRAME + b"\n"]), processor,
                          sleep=lambda _s: None)
            processor.close()
            self.assertEqual(processor.stats.valid, 2)
            rows = read_jsonl(Path(tmp) / "f.jsonl")
            self.assertEqual({r["message"]["result"]["status"] for r in rows}, {"ok", "no_detection"})

    def test_oversize_partial_line_dropped(self):
        splitter = si.FrameSplitter(max_buffer=1024)
        self.assertEqual(splitter.feed(b"x" * 2048), [])
        self.assertEqual(splitter.dropped_oversize, 1)
        self.assertEqual(splitter.feed(b"\n" + b"ok\n"), [b"ok"])


class ReconnectTests(unittest.TestCase):
    def _run_with_factory(self, factory, out, sleeps):
        processor = si.FrameProcessor(out)
        si.run_ingest(factory, processor, sleep=sleeps.append,
                      log=lambda _m: None)
        processor.close()
        return processor

    def test_permission_error_reconnects_without_losing_frames(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "f.jsonl"
            sleeps: list[float] = []
            transports = [
                si.FakeTransport([OK_FRAME + b"\n", PermissionError(13, "Access is denied")]),
                si.FakeTransport([NO_DET_FRAME + b"\n"]),
            ]
            calls = {"n": 0}

            def factory():
                transport = transports[calls["n"]]
                calls["n"] += 1
                return transport

            processor = self._run_with_factory(factory, out, sleeps)
            self.assertEqual(processor.stats.valid, 2)
            self.assertEqual(processor.stats.reconnects, 1)
            self.assertEqual(processor.stats.disconnects, 1)
            self.assertEqual(sleeps, [0.5])
            self.assertEqual(len(read_jsonl(out)), 2)

    def test_clearcomm_error_reconnects(self):
        with tempfile.TemporaryDirectory() as tmp:
            sleeps: list[float] = []
            transports = [
                si.FakeTransport([si.ClearCommError("ClearCommError: device not found")]),
                si.FakeTransport([OK_FRAME + b"\n"]),
            ]
            calls = {"n": 0}

            def factory():
                transport = transports[calls["n"]]
                calls["n"] += 1
                return transport

            processor = self._run_with_factory(factory, Path(tmp) / "f.jsonl", sleeps)
            self.assertEqual(processor.stats.reconnects, 1)
            self.assertEqual(processor.stats.valid, 1)
            self.assertEqual(sleeps, [0.5])

    def test_two_disconnects_use_backoff_sequence(self):
        with tempfile.TemporaryDirectory() as tmp:
            sleeps: list[float] = []
            transports = [
                si.FakeTransport([PermissionError(13), OK_FRAME + b"\n"]),
                si.FakeTransport([OSError("device gone"), NO_DET_FRAME + b"\n"]),
                si.FakeTransport([OK_FRAME + b"\n"]),
            ]
            calls = {"n": 0}

            def factory():
                transport = transports[calls["n"]]
                calls["n"] += 1
                return transport

            processor = self._run_with_factory(factory, Path(tmp) / "f.jsonl", sleeps)
            self.assertEqual(processor.stats.disconnects, 2)
            self.assertEqual(processor.stats.reconnects, 2)
            self.assertEqual(sleeps, [0.5, 1.0])
            # 每次断线后旧 transport 关闭，断线前未读到的块不会继续读；重连后的新连接提供数据
            self.assertEqual(processor.stats.valid, 1)


class ReplayAndCliTests(unittest.TestCase):
    def test_replay_mixed_text_log(self):
        with tempfile.TemporaryDirectory() as tmp:
            log = Path(tmp) / "mixed.log"
            log.write_bytes(b"find sensor ov5647_csi2\n" + OK_FRAME + b"\nT16_BOARD_DONE\n")
            processor = si.replay_file(log, Path(tmp) / "f.jsonl", log=lambda _m: None)
            self.assertEqual(processor.stats.valid, 1)
            self.assertEqual(processor.stats.invalid, 2)
            self.assertIn("V000_JSON_INVALID", processor.stats.invalid_reasons)

    def test_cli_headless_replay(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "f.jsonl"
            stdout = io.StringIO()
            with redirect_stdout(stdout), redirect_stderr(io.StringIO()):
                code = si.main(["--replay", str(DATA_DIR / "t16_frame_ok.jsonl"),
                                "--out", str(out), "--headless"])
            self.assertEqual(code, 0)
            text = stdout.getvalue()
            self.assertIn("valid=True", text)
            self.assertIn('"valid": 1', text)
            self.assertIn('"mode": "OFFLINE/REPLAY"', text)

    def test_cli_requires_source(self):
        with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as ctx:
            si.main(["--headless"])
        self.assertEqual(ctx.exception.code, 2)


class FactoryAndPartialTests(unittest.TestCase):
    """t59：factory 构造失败走同一退避循环；断线丢弃半帧并计数。"""

    def test_factory_failures_use_same_backoff_and_recover(self):
        with tempfile.TemporaryDirectory() as tmp:
            sleeps: list[float] = []
            calls = {"n": 0}

            def factory():
                calls["n"] += 1
                if calls["n"] <= 2:
                    raise PermissionError(13, "port busy")
                return si.FakeTransport([OK_FRAME + b"\n"])

            processor = si.FrameProcessor(Path(tmp) / "f.jsonl")
            si.run_ingest(factory, processor, sleep=sleeps.append, log=lambda _m: None)
            processor.close()
            self.assertEqual(processor.stats.disconnects, 2)
            self.assertEqual(processor.stats.reconnects, 1)
            self.assertEqual(sleeps, [0.5, 1.0])
            self.assertEqual(processor.stats.valid, 1)

    def test_partial_frame_dropped_on_disconnect_and_counted(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "f.jsonl"
            transports = [
                si.FakeTransport([OK_FRAME[:20], PermissionError(13, "gone")]),
                si.FakeTransport([NO_DET_FRAME + b"\n"]),
            ]
            calls = {"n": 0}

            def factory():
                transport = transports[calls["n"]]
                calls["n"] += 1
                return transport

            processor = si.FrameProcessor(out)
            si.run_ingest(factory, processor, sleep=lambda _s: None, log=lambda _m: None)
            processor.close()
            self.assertEqual(processor.stats.partial_dropped, 1)
            self.assertEqual(processor.stats.partial_bytes_dropped, 20)
            self.assertEqual(processor.stats.valid, 1)
            self.assertEqual(processor.stats.invalid, 0)
            rows = read_jsonl(out)
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0]["message"]["result"]["status"], "no_detection")

    def test_oversize_valid_json_line_rejected_without_write(self):
        padded = OK_FRAME + b" " * (si.MAX_FRAME_BYTES + 100)
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "f.jsonl"
            processor = si.FrameProcessor(out)
            record = processor.process(padded)
            processor.close()
            self.assertFalse(record.valid)
            self.assertIn("V017_STREAM_LINE_INVALID", record.codes)
            self.assertEqual(processor.stats.invalid, 1)
            self.assertEqual(processor.stats.valid, 0)
            self.assertEqual(processor.stats.invalid_reasons["V017_STREAM_LINE_INVALID"], 1)
            self.assertFalse(out.exists() and out.stat().st_size > 0)

    def test_oversize_complete_line_dropped_by_splitter(self):
        splitter = si.FrameSplitter(max_buffer=1024)
        self.assertEqual(splitter.feed(b"y" * 2048 + b"\n" + b"ok\n"), [b"ok"])
        self.assertEqual(splitter.dropped_oversize, 1)


class DependencyAndFrameLimitTests(unittest.TestCase):
    """t63：依赖缺失不重连、精确 20,480 B 帧经 run_ingest/replay_file 被 V017 拒绝。"""

    def test_factory_dependency_error_propagates_without_backoff(self):
        sleeps: list[float] = []

        def factory():
            raise si.DependencyError("pyserial 未安装")

        processor = si.FrameProcessor(None)
        with self.assertRaises(si.DependencyError):
            si.run_ingest(factory, processor, sleep=sleeps.append, log=lambda _m: None)
        self.assertEqual(sleeps, [])
        self.assertEqual(processor.stats.disconnects, 0)

    def test_missing_pyserial_exits_2_quickly_without_retry(self):
        with tempfile.TemporaryDirectory() as tmp:
            with mock.patch.object(si, "RealSerialTransport",
                                   side_effect=si.DependencyError("pyserial 未安装")):
                started = time.monotonic()
                stderr = io.StringIO()
                with redirect_stderr(stderr):
                    code = si.main(["--port", "COM1", "--headless", "--out", str(Path(tmp) / "f.jsonl")])
                elapsed = time.monotonic() - started
            self.assertEqual(code, 2)
            self.assertLess(elapsed, 2.0, "依赖错误不应进入 0.5/1/2/5 s 退避")
            self.assertIn("依赖/配置错误", stderr.getvalue())

    def test_exact_20480_byte_valid_json_via_run_ingest(self):
        payload = OK_FRAME + b" " * (20_480 - len(OK_FRAME))
        self.assertEqual(len(payload), 20_480)
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "f.jsonl"
            processor = si.FrameProcessor(out)
            si.run_ingest(lambda: si.FakeTransport([payload + b"\n"]), processor,
                          sleep=lambda _s: None, log=lambda _m: None)
            processor.close()
            self.assertEqual(processor.stats.valid, 0)
            self.assertEqual(processor.stats.invalid, 1)
            self.assertEqual(processor.stats.invalid_reasons["V017_STREAM_LINE_INVALID"], 1)
            self.assertFalse(out.exists() and out.stat().st_size > 0)

    def test_exact_20480_byte_valid_json_via_replay_file(self):
        payload = OK_FRAME + b" " * (20_480 - len(OK_FRAME))
        with tempfile.TemporaryDirectory() as tmp:
            log = Path(tmp) / "oversize.log"
            log.write_bytes(payload + b"\n")
            out = Path(tmp) / "f.jsonl"
            processor = si.replay_file(log, out, log=lambda _m: None)
            processor.close()
            self.assertEqual(processor.stats.valid, 0)
            self.assertEqual(processor.stats.invalid, 1)
            self.assertEqual(processor.stats.invalid_reasons["V017_STREAM_LINE_INVALID"], 1)
            self.assertFalse(out.exists() and out.stat().st_size > 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)