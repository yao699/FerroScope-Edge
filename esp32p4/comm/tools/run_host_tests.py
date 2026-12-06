"""Run the host-side bridge tests and write a UTF-8 (no BOM) evidence log.

Usage (from the repository root):

    python esp32p4/comm/tools/run_host_tests.py \
        --log esp32p4/comm/docs/evidence/08_host_bridge_tests.txt

The log records the exact command, Python version, per-test result and the
overall exit code so the evidence can be audited without re-running it.
"""

from __future__ import annotations

import argparse
import io
import platform
import sys
import time
import unittest
from pathlib import Path

TOOLS_DIR = Path(__file__).resolve().parent
REPO_ROOT = TOOLS_DIR.parents[2]
DEFAULT_LOG = REPO_ROOT / "esp32p4" / "comm" / "docs" / "evidence" / "08_host_bridge_tests.txt"

if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--log", type=Path, default=DEFAULT_LOG)
    args = parser.parse_args()

    suite = unittest.defaultTestLoader.loadTestsFromName(
        "esp32p4.comm.tools.test_bridge_protocol"
    )
    stream = io.StringIO()
    started = time.strftime("%Y-%m-%d %H:%M:%S%z")
    started_perf = time.perf_counter()
    result = unittest.TextTestRunner(stream=stream, verbosity=2).run(suite)
    elapsed = time.perf_counter() - started_perf
    exit_code = 0 if result.wasSuccessful() else 1

    lines = [
        "T19 host-side bridge protocol tests",
        f"STARTED={started}",
        f"COMMAND={sys.executable} -m unittest esp32p4.comm.tools.test_bridge_protocol -v",
        f"PYTHON={sys.version.replace(chr(10), ' ')}",
        f"PLATFORM={platform.platform()}",
        f"CWD={Path.cwd()}",
        "",
        stream.getvalue().rstrip(),
        "",
        f"TESTS_RUN={result.testsRun}",
        f"FAILURES={len(result.failures)}",
        f"ERRORS={len(result.errors)}",
        f"EXIT_CODE={exit_code}",
        f"ELAPSED_S={elapsed:.3f}",
        "SCOPE=host frame codec, ACK/retry/duplicate model and fixture only; "
        "no P4/C5 UART or MQTT traffic",
    ]
    args.log.parent.mkdir(parents=True, exist_ok=True)
    args.log.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    print("\n".join(lines))
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())