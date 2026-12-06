#!/usr/bin/env python3
"""Validate k230.detection.v1 JSON lines captured from K230 serial/stdout.

Usage:
  python k230/kpu_pipeline/host/validate_t16_log.py --file logs/serial.log
  python k230/kpu_pipeline/host/validate_t16_log.py --file log --out report.json

Only lines whose first non-space character is ``{`` are treated as protocol
frames; REPL log lines are ignored.  Exit 0 = at least one valid frame and no
invalid frames; 1 = invalid frame(s); 2 = no frame found.
"""

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))

from pc_host.protocol.k230_detection import validate_message  # noqa: E402


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("--file", required=True)
    parser.add_argument("--out", default=None)
    parser.add_argument("--allow-invalid", action="store_true")
    args = parser.parse_args(argv)

    frames = []
    invalid = []
    for number, raw in enumerate(Path(args.file).read_text(
            encoding="utf-8", errors="replace").splitlines(), 1):
        line = raw.lstrip("\ufeff").strip()
        if not line.startswith("{"):
            continue
        try:
            obj = json.loads(line)
        except Exception as exc:
            invalid.append({"line": number, "error": repr(exc), "raw": line[:160]})
            continue
        result = validate_message(obj, strict=True)
        item = {
            "line": number,
            "ok": result.ok,
            "message_id": obj.get("message_id"),
            "status": (obj.get("result") or {}).get("status"),
            "codes": list(getattr(result, "codes", []) or []),
            "bytes": len(line.encode("utf-8")),
        }
        if result.ok:
            frames.append(item)
        else:
            item["issues"] = [
                {"code": issue.code, "path": issue.path, "message": issue.message}
                for issue in getattr(result, "issues", []) or []
            ]
            invalid.append(item)

    report = {"frames_ok": len(frames), "frames_invalid": len(invalid),
              "frames": frames, "invalid": invalid}
    text = json.dumps(report, indent=2, ensure_ascii=False)
    if args.out:
        Path(args.out).write_text(text + "\n", encoding="utf-8")
    print(text)
    if not frames:
        print("T16_LOG_FAIL: no valid protocol frame")
        return 2
    if invalid and not args.allow_invalid:
        print("T16_LOG_FAIL: %d invalid frame(s)" % len(invalid))
        return 1
    print("T16_LOG_OK: %d frame(s), 0 invalid" % len(frames) if not invalid
          else "T16_LOG_OK: %d frame(s), %d invalid allowed" % (len(frames), len(invalid)))
    return 0


if __name__ == "__main__":
    sys.exit(main())