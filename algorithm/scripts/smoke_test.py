#!/usr/bin/env python3
"""Environment and toolchain smoke test for the algorithm training workspace.

Steps
-----
1. interpreter / venv baseline
2. import + version check of every locked dependency
3. CPU / CUDA device check with a real matmul parity test
4. determinism check (torch + numpy seeded runs)
5. torch -> ONNX -> ONNX Runtime numeric parity on a tiny detector head
6. Ultralytics YOLO config -> ONNX export (CPU) + ONNX Runtime load
7. data toolchain: synthetic COCO -> YOLO -> validate -> COCO round trip,
   plus negative cases proving the validator rejects broken datasets

Usage::

    python algorithm/scripts/smoke_test.py
    python algorithm/scripts/smoke_test.py --skip-ultralytics   # offline / CPU-only CI
    python algorithm/scripts/smoke_test.py --report algorithm/artifacts/smoke_test_report.json
"""

from __future__ import annotations

import argparse
import json
import os
import platform
import shutil
import sys
import tempfile
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Callable, Sequence

SCRIPTS_DIR = Path(__file__).resolve().parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

RESULT_PASS = "pass"
RESULT_FAIL = "fail"
RESULT_SKIP = "skip"


@dataclass
class Step:
    name: str
    status: str = RESULT_PASS
    duration_s: float = 0.0
    detail: str = ""
    metrics: dict[str, Any] = field(default_factory=dict)


class Runner:
    def __init__(self) -> None:
        self.steps: list[Step] = []

    def run(self, name: str, function: Callable[[], tuple[str, dict[str, Any]]]) -> Step:
        print(f"\n== {name} ==", flush=True)
        started = time.perf_counter()
        step = Step(name=name)
        try:
            detail, metrics = function()
            step.detail = detail
            step.metrics = metrics
        except Exception as exc:  # noqa: BLE001 - report every failure, never abort the suite
            step.status = RESULT_FAIL
            step.detail = f"{type(exc).__name__}: {exc}"
            print(f"FAIL: {step.detail}", flush=True)
        step.duration_s = round(time.perf_counter() - started, 3)
        print(f"{step.status.upper()} ({step.duration_s:.2f}s): {step.detail}", flush=True)
        self.steps.append(step)
        return step


# --------------------------------------------------------------------------- #
# steps
# --------------------------------------------------------------------------- #
def step_environment() -> tuple[str, dict[str, Any]]:
    import numpy

    metrics = {
        "python": sys.version.split()[0],
        "executable": sys.executable,
        "prefix": sys.prefix,
        "in_venv": sys.prefix != sys.base_prefix,
        "platform": platform.platform(),
        "machine": platform.machine(),
        "cpu_count": os.cpu_count(),
        "numpy": numpy.__version__,
    }
    detail = (f"Python {metrics['python']} | venv={metrics['in_venv']} | "
              f"{platform.system()} {platform.release()} | cpu={metrics['cpu_count']}")
    if not metrics["in_venv"]:
        raise RuntimeError("not running inside a virtual environment; activate algorithm/.venv first")
    return detail, metrics


def step_imports() -> tuple[str, dict[str, Any]]:
    import cv2
    import numpy
    import onnx
    import onnxruntime
    import PIL
    import torch
    import torchvision
    import ultralytics
    import yaml

    versions = {
        "torch": torch.__version__,
        "torchvision": torchvision.__version__,
        "ultralytics": ultralytics.__version__,
        "opencv-python": cv2.__version__,
        "numpy": numpy.__version__,
        "onnx": onnx.__version__,
        "onnxruntime": onnxruntime.__version__,
        "pillow": PIL.__version__,
        "pyyaml": yaml.__version__,
        "python": sys.version.split()[0],
        "cuda_runtime": torch.version.cuda,
        "cudnn": str(torch.backends.cudnn.version()),
    }
    detail = " | ".join(f"{key}={value}" for key, value in versions.items())
    return detail, versions


def step_devices() -> tuple[str, dict[str, Any]]:
    import torch

    metrics: dict[str, Any] = {
        "cuda_available": torch.cuda.is_available(),
        "device_count": torch.cuda.device_count(),
        "torch_cuda": torch.version.cuda,
    }
    size = 1024
    cpu_a = torch.randn(size, size, dtype=torch.float32)
    cpu_b = torch.randn(size, size, dtype=torch.float32)

    def timed_matmul(a: Any, b: Any, device: str, iterations: int) -> tuple[float, Any]:
        left, right = a.to(device), b.to(device)
        for _ in range(3):  # warm up allocator / cuBLAS handles
            left @ right
        if device == "cuda":
            torch.cuda.synchronize()
        started = time.perf_counter()
        result = left @ right
        for _ in range(iterations - 1):
            result = left @ right
        if device == "cuda":
            torch.cuda.synchronize()
        return (time.perf_counter() - started) * 1000 / iterations, result

    metrics["cpu_matmul_ms"], cpu_result = timed_matmul(cpu_a, cpu_b, "cpu", 3)

    if not torch.cuda.is_available():
        metrics["mode"] = "cpu-only"
        return f"no CUDA device: CPU fallback path active (matmul {metrics['cpu_matmul_ms']:.2f} ms)", metrics

    properties = torch.cuda.get_device_properties(0)
    metrics.update(
        {
            "mode": "cuda",
            "gpu_name": properties.name,
            "gpu_total_memory_gib": round(properties.total_memory / 1024 ** 3, 2),
            "compute_capability": f"{properties.major}.{properties.minor}",
        }
    )
    metrics["gpu_matmul_ms"], gpu_result = timed_matmul(cpu_a, cpu_b, "cuda", 10)
    reference = cpu_result.double()
    actual = gpu_result.double().cpu()
    max_error = float((reference - actual).abs().max())
    metrics["max_abs_error"] = max_error
    if max_error > 1e-2:
        raise RuntimeError(f"CUDA matmul mismatch, max abs error {max_error}")
    return (
        f"CUDA OK: {properties.name} {properties.total_memory / 1024 ** 3:.1f} GiB, "
        f"sm_{properties.major}{properties.minor}, matmul gpu={metrics['gpu_matmul_ms']:.2f} ms "
        f"vs cpu={metrics['cpu_matmul_ms']:.2f} ms, max_err={max_error:.2e}"
    ), metrics


def step_determinism() -> tuple[str, dict[str, Any]]:
    import numpy as np
    import torch

    def sample() -> tuple[Any, Any]:
        torch.manual_seed(20261124)
        np.random.seed(20261124)
        return torch.rand(8, 8), np.random.rand(8, 8)

    torch_a, np_a = sample()
    torch_b, np_b = sample()
    if not torch.equal(torch_a, torch_b):
        raise RuntimeError("torch RNG is not reproducible with a fixed seed")
    if not np.array_equal(np_a, np_b):
        raise RuntimeError("numpy RNG is not reproducible with a fixed seed")
    return "torch/numpy produce identical values for seed 20261124", {"seed": 20261124}


def step_onnx_roundtrip(workdir: Path) -> tuple[str, dict[str, Any]]:
    import numpy as np
    import onnx
    import onnxruntime as ort
    import torch
    from torch import nn

    class TinyDetector(nn.Module):
        def __init__(self) -> None:
            super().__init__()
            self.features = nn.Sequential(
                nn.Conv2d(3, 8, 3, stride=2, padding=1), nn.ReLU(),
                nn.Conv2d(8, 16, 3, stride=2, padding=1), nn.ReLU(),
                nn.AdaptiveAvgPool2d(1),
            )
            self.boxes = nn.Linear(16, 4)
            self.logits = nn.Linear(16, 3)

        def forward(self, image: torch.Tensor) -> tuple[torch.Tensor, torch.Tensor]:
            feature = self.features(image).flatten(1)
            return torch.sigmoid(self.boxes(feature)), self.logits(feature)

    torch.manual_seed(0)
    model = TinyDetector().eval()
    example = torch.rand(1, 3, 64, 64)
    onnx_path = workdir / "tiny_detector.onnx"
    torch.onnx.export(
        model,
        (example,),
        onnx_path,
        input_names=["images"],
        output_names=["boxes", "logits"],
        opset_version=12,
        do_constant_folding=True,
        dynamic_axes={"images": {0: "batch"}},
    )
    proto = onnx.load(onnx_path)
    onnx.checker.check_model(proto)
    session = ort.InferenceSession(str(onnx_path), providers=["CPUExecutionProvider"])
    with torch.no_grad():
        reference_boxes, reference_logits = model(example)
    boxes, logits = session.run(None, {"images": example.numpy()})
    box_error = float(np.abs(boxes - reference_boxes.numpy()).max())
    logit_error = float(np.abs(logits - reference_logits.numpy()).max())
    if max(box_error, logit_error) > 1e-4:
        raise RuntimeError(f"ONNX parity failed: boxes {box_error:.2e}, logits {logit_error:.2e}")
    metrics = {
        "opset": proto.opset_import[0].version,
        "size_kib": round(onnx_path.stat().st_size / 1024, 1),
        "max_abs_error": max(box_error, logit_error),
        "providers": session.get_providers(),
    }
    return (
        f"tiny detector opset {metrics['opset']} exported ({metrics['size_kib']} KiB), "
        f"ORT parity max_err={metrics['max_abs_error']:.2e}"
    ), metrics


def step_ultralytics_export(workdir: Path, imgsz: int) -> tuple[str, dict[str, Any]]:
    import onnx
    import onnxruntime as ort
    from ultralytics import YOLO

    # Work from a scratch directory so any auto-downloaded *.pt / exported *.onnx
    # never lands inside the repository. CPU export keeps the step fast and
    # deterministic and avoids the AMP-check download on CUDA machines.
    scratch = workdir / "ultralytics"
    scratch.mkdir(parents=True, exist_ok=True)
    previous = Path.cwd()
    os.chdir(scratch)
    try:
        model = YOLO("yolo11n.yaml")
        export_path = Path(model.export(format="onnx", imgsz=imgsz, opset=12,
                                        simplify=False, device="cpu", amp=False, verbose=False))
        proto = onnx.load(export_path)
        onnx.checker.check_model(proto)
        session = ort.InferenceSession(str(export_path), providers=["CPUExecutionProvider"])
        shape = session.get_inputs()[0].shape
        output_shape = session.get_outputs()[0].shape
        size_mib = export_path.stat().st_size / 1024 ** 2
        metrics = {
            "imgsz": imgsz,
            "opset": proto.opset_import[0].version,
            "size_mib": round(size_mib, 2),
            "input_shape": str(shape),
            "output_shape": str(output_shape),
        }
        return (
            f"YOLO11n(yaml) exported to ONNX opset {metrics['opset']} @ {imgsz}px, "
            f"{size_mib:.1f} MiB, ORT loads input {shape} -> output {output_shape}"
        ), metrics
    finally:
        os.chdir(previous)


def step_data_toolchain(workdir: Path) -> tuple[str, dict[str, Any]]:
    import numpy as np
    from PIL import Image

    from convert_annotations import coco_to_yolo, voc_to_yolo, yolo_to_coco
    from validate_dataset import validate

    root = workdir / "datatools"
    images = root / "coco_images"
    images.mkdir(parents=True, exist_ok=True)

    class_names = ["crack", "scratch"]
    coco = {
        "images": [
            {"id": 1, "file_name": "img_001.png", "width": 64, "height": 48},
            {"id": 2, "file_name": "img_002.png", "width": 64, "height": 48},
            {"id": 3, "file_name": "img_003.png", "width": 64, "height": 48},
        ],
        "categories": [
            {"id": 7, "name": "crack"},
            {"id": 9, "name": "scratch"},
        ],
        "annotations": [
            {"id": 1, "image_id": 1, "category_id": 7, "bbox": [10, 8, 20, 12]},
            {"id": 2, "image_id": 1, "category_id": 9, "bbox": [32, 20, 16, 16]},
            {"id": 3, "image_id": 2, "category_id": 7, "bbox": [4, 4, 8, 8]},
            # degenerate box must be skipped, not crash
            {"id": 4, "image_id": 2, "category_id": 7, "bbox": [5, 5, 0, 10]},
        ],
    }
    for record in coco["images"]:
        pixels = np.zeros((record["height"], record["width"], 3), dtype=np.uint8)
        pixels[..., 1] = record["id"] * 40
        Image.fromarray(pixels).save(images / record["file_name"])
    coco_path = root / "instances.json"
    coco_path.write_text(json.dumps(coco), encoding="utf-8")

    converted = root / "converted"
    report = coco_to_yolo(coco_path, converted, images, class_names, copy_images="copy")
    if report["boxes"] != 3 or report["skipped"].get("degenerate_box") != 1:
        raise RuntimeError(f"unexpected COCO conversion report: {report}")

    stats = validate(
        images_dir=converted / "images",
        labels_dir=converted / "labels",
        class_names=class_names,
    )
    if stats["error_count"]:
        raise RuntimeError(f"validator rejected a clean dataset: {stats['errors']}")

    roundtrip_path = root / "roundtrip.json"
    yolo_to_coco(converted / "images", converted / "labels", roundtrip_path, class_names)
    roundtrip = json.loads(roundtrip_path.read_text(encoding="utf-8"))
    original_names = {category["id"]: category["name"] for category in coco["categories"]}
    original = {
        (annotation["image_id"], original_names[annotation["category_id"]]): annotation["bbox"]
        for annotation in coco["annotations"]
        if annotation["bbox"][2] > 0 and annotation["bbox"][3] > 0
    }
    max_box_error = 0.0
    for annotation in roundtrip["annotations"]:
        key = (annotation["image_id"],
               roundtrip["categories"][annotation["category_id"] - 1]["name"])
        if key not in original:
            raise RuntimeError(f"round-trip produced an unexpected annotation {key}")
        expected = original[key]
        max_box_error = max(
            max_box_error,
            max(abs(a - b) for a, b in zip(annotation["bbox"], expected)),
        )
    if max_box_error > 0.01:
        raise RuntimeError(f"round-trip box error too large: {max_box_error}")

    # VOC path: same two boxes, xml round trip
    voc_dir = root / "voc"
    voc_dir.mkdir(parents=True, exist_ok=True)
    (voc_dir / "img_001.xml").write_text(
        """<annotation><filename>img_001.png</filename>
        <size><width>64</width><height>48</height><depth>3</depth></size>
        <object><name>crack</name><bndbox><xmin>10</xmin><ymin>8</ymin><xmax>30</xmax><ymax>20</ymax></bndbox></object>
        <object><name>scratch</name><bndbox><xmin>32</xmin><ymin>20</ymin><xmax>48</xmax><ymax>36</ymax></bndbox></object>
        </annotation>""",
        encoding="utf-8",
    )
    voc_out = root / "voc_converted"
    voc_report = voc_to_yolo(voc_dir, voc_out, images, class_names, copy_images="copy")
    if voc_report["boxes"] != 2:
        raise RuntimeError(f"unexpected VOC conversion report: {voc_report}")

    # Negative cases: the validator must catch class overflow, missing labels,
    # malformed boxes and train/val leakage.
    broken = root / "broken"
    for split in ("train", "val"):
        (broken / "images" / split).mkdir(parents=True, exist_ok=True)
        (broken / "labels" / split).mkdir(parents=True, exist_ok=True)
    shutil.copy2(images / "img_001.png", broken / "images" / "train" / "a.png")
    shutil.copy2(images / "img_001.png", broken / "images" / "val" / "a.png")
    (broken / "labels" / "train" / "a.txt").write_text(
        "9 0.500000 0.500000 0.250000 0.250000\n"
        "0 0.500000 0.500000 1.400000 0.200000\n",
        encoding="utf-8",
    )
    (broken / "labels" / "val" / "a.txt").write_text("", encoding="utf-8")
    shutil.copy2(images / "img_002.png", broken / "images" / "train" / "b.png")
    broken_stats = validate(root=broken, splits=["train", "val"], class_names=class_names)
    codes = {item["code"] for item in broken_stats["errors"]}
    expected_codes = {"class_out_of_range", "label_missing", "split_leakage", "box_size"}
    missing = expected_codes - codes
    if missing:
        raise RuntimeError(f"validator missed expected error codes {sorted(missing)}; got {sorted(codes)}")

    metrics = {
        "coco_boxes": report["boxes"],
        "degenerate_skipped": report["skipped"]["degenerate_box"],
        "voc_boxes": voc_report["boxes"],
        "roundtrip_max_box_error_px": round(max_box_error, 4),
        "clean_errors": stats["error_count"],
        "negative_case_codes": sorted(codes),
    }
    return (
        f"COCO->YOLO {report['boxes']} boxes, VOC->YOLO {voc_report['boxes']} boxes, "
        f"round-trip err={max_box_error:.4f} px, validator caught {sorted(codes)}"
    ), metrics


# --------------------------------------------------------------------------- #
# main
# --------------------------------------------------------------------------- #
def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--skip-onnx", action="store_true", help="skip torch/ORT parity step")
    parser.add_argument("--skip-ultralytics", action="store_true", help="skip YOLO ONNX export step")
    parser.add_argument("--imgsz", type=int, default=320, help="export size for the YOLO check")
    parser.add_argument("--report", type=Path, help="write a JSON report to this path")
    args = parser.parse_args(argv)

    runner = Runner()
    workdir = Path(tempfile.mkdtemp(prefix="iv_smoke_"))
    started = time.time()
    try:
        runner.run("environment", step_environment)
        runner.run("imports", step_imports)
        runner.run("devices", step_devices)
        runner.run("determinism", step_determinism)
        if args.skip_onnx:
            runner.steps.append(Step("onnx_roundtrip", RESULT_SKIP, 0.0, "skipped by --skip-onnx"))
        else:
            runner.run("onnx_roundtrip", lambda: step_onnx_roundtrip(workdir))
        if args.skip_ultralytics:
            runner.steps.append(Step("ultralytics_export", RESULT_SKIP, 0.0, "skipped by --skip-ultralytics"))
        else:
            runner.run("ultralytics_export", lambda: step_ultralytics_export(workdir, args.imgsz))
        runner.run("data_toolchain", lambda: step_data_toolchain(workdir))
    finally:
        shutil.rmtree(workdir, ignore_errors=True)

    failed = [step for step in runner.steps if step.status == RESULT_FAIL]
    skipped = [step for step in runner.steps if step.status == RESULT_SKIP]
    payload = {
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "duration_s": round(time.time() - started, 2),
        "overall": RESULT_FAIL if failed else RESULT_PASS,
        "steps": [asdict(step) for step in runner.steps],
    }
    print("\n== summary ==")
    for step in runner.steps:
        print(f"{step.status:<5}{step.name:<20}{step.duration_s:>8.2f}s  {step.detail[:120]}")
    print(f"\noverall: {payload['overall'].upper()} "
          f"({len(runner.steps) - len(failed) - len(skipped)} passed, "
          f"{len(failed)} failed, {len(skipped)} skipped)")
    if args.report:
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"report written: {args.report}")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())