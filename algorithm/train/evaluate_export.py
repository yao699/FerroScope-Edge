"""Validate, export and measure the T08 YOLO11n baseline.

The test split is only evaluated when ``--with-test`` is passed.  Use val-only
during model selection; run this script with ``--with-test`` exactly once on
the selected checkpoint.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import platform
import statistics
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def as_list(value):
    if value is None:
        return []
    if hasattr(value, "tolist"):
        return value.tolist()
    return list(value)


def metrics_payload(metrics, split: str) -> dict:
    box = metrics.box
    names = metrics.names
    ap50 = as_list(getattr(box, "ap50", []))
    maps = as_list(getattr(box, "maps", []))
    class_index = as_list(getattr(metrics, "ap_class_index", []))
    per_class = []
    for i, idx in enumerate(class_index):
        per_class.append(
            {
                "class_id": int(idx),
                "class": names[int(idx)] if int(idx) in names else str(idx),
                "ap50": float(ap50[i]) if i < len(ap50) else None,
                "map50_95": float(maps[i]) if i < len(maps) else None,
            }
        )
    results = {k: float(v) for k, v in metrics.results_dict.items()}
    return {
        "split": split,
        "images": int(getattr(metrics, "seen", 0) or 0),
        "overall": results,
        "per_class": per_class,
        "speed_ms_per_image": {k: float(v) for k, v in getattr(metrics, "speed", {}).items()},
        "save_dir": str(getattr(metrics, "save_dir", "")),
    }


def bench_onnx(path: Path, runs: int = 50, warmup: int = 10) -> dict:
    import onnxruntime as ort

    sess = ort.InferenceSession(str(path), providers=["CPUExecutionProvider"])
    inp = sess.get_inputs()[0]
    shape = [int(x) if isinstance(x, int) else 1 for x in inp.shape]
    x = np.random.default_rng(20261124).random(shape, dtype=np.float32)
    for _ in range(warmup):
        sess.run(None, {inp.name: x})
    times = []
    for _ in range(runs):
        t0 = time.perf_counter()
        sess.run(None, {inp.name: x})
        times.append((time.perf_counter() - t0) * 1000.0)
    times.sort()
    return {
        "provider": "CPUExecutionProvider",
        "input_name": inp.name,
        "input_shape": shape,
        "output_shapes": [list(o.shape) for o in sess.get_outputs()],
        "runs": runs,
        "warmup": warmup,
        "mean_ms": statistics.fmean(times),
        "p50_ms": times[len(times) // 2],
        "p95_ms": times[min(len(times) - 1, int(len(times) * 0.95))],
        "min_ms": times[0],
        "max_ms": times[-1],
    }


def bench_torch(path: Path, imgsz: int = 320, runs: int = 50, warmup: int = 10) -> dict:
    import torch
    from ultralytics import YOLO

    if not torch.cuda.is_available():
        return {"skipped": "CUDA unavailable"}
    model = YOLO(str(path)).model.to("cuda").eval()
    x = torch.randn(1, 3, imgsz, imgsz, device="cuda")
    with torch.no_grad():
        for _ in range(warmup):
            model(x)
        torch.cuda.synchronize()
        times = []
        for _ in range(runs):
            t0 = time.perf_counter()
            model(x)
            torch.cuda.synchronize()
            times.append((time.perf_counter() - t0) * 1000.0)
    times.sort()
    return {
        "device": torch.cuda.get_device_name(0),
        "runs": runs,
        "warmup": warmup,
        "mean_ms": statistics.fmean(times),
        "p50_ms": times[len(times) // 2],
        "p95_ms": times[min(len(times) - 1, int(len(times) * 0.95))],
    }


def fmt(value) -> str:
    return "—" if value is None else f"{value:.4f}"


def write_markdown(path: Path, data: dict) -> None:
    val = data["val"]
    test = data.get("test")
    export = data["export"]
    lines = [
        "# T08 v1 baseline — YOLO11n @ 320",
        "",
        "> **BASELINE ONLY — 8 张 stain、trigger=false、无 sample_id、非最终验收。**",
        "> 指标只代表当前 68 张图（train 47 / val 14 / test 7），不是最终精度，也不代表产线泛化。",
        "> T47 冻结门仍为 failed/BLOCKED；测试集仅在训练与模型选择完成后评估一次，未参与调参。",
        "",
        "## 1. 训练结论",
        "",
        f"- 训练轮数：{data['meta']['args']['epochs']}（patience {data['meta']['args']['patience']}；实际 best epoch 见 `results.csv`）",
        f"- 模型：YOLO11n 预训练权重，imgsz 320，batch {data['meta']['args']['batch']}，workers 0，seed {data['meta']['args']['seed']}",
        f"- GPU：{data['meta']['gpu']}，torch {data['meta']['torch']} / CUDA {data['meta']['torch_cuda']}，Ultralytics {data['meta']['ultralytics']}",
        f"- 最优权重：`{data['best']}`",
        "",
        "## 2. 数据集",
        "",
        "| split | images | boxes | scratch | dent | crack | stain | good |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for split, s in data["dataset"]["splits"].items():
        lines.append(
            f"| {split} | {s['images']} | {s['boxes']} | {s['scratch']} | {s['dent']} | {s['crack']} | {s['stain']} | {s['good']} |"
        )
    lines += [
        "",
        f"68 unique SHA-256；跨 split 重复哈希 {data['dataset']['cross_split_hash_count']}；"
        "本批无试样/批次 ID，不能排除同试样多角度泄漏。",
        "",
        "## 3. 验证集（val，14 图 / 8 框）",
        "",
        "| class | AP50 | mAP50-95 |",
        "| --- | ---: | ---: |",
    ]
    for row in val["per_class"]:
        lines.append(f"| {row['class']} | {fmt(row['ap50'])} | {fmt(row['map50_95'])} |")
    overall = val["overall"]
    lines += [
        "",
        f"- 总体：P {fmt(overall.get('metrics/precision(B)'))}，R {fmt(overall.get('metrics/recall(B)'))}，"
        f"mAP@0.5 **{fmt(overall.get('metrics/mAP50(B)'))}**，mAP@0.5:0.95 {fmt(overall.get('metrics/mAP50-95(B)'))}",
        f"- val 推理：{val['speed_ms_per_image']}",
        "",
    ]
    if test:
        lines += [
            "## 4. 测试集（test，7 图 / 4 框，仅最终一次性评估）",
            "",
            "| class | AP50 | mAP50-95 |",
            "| --- | ---: | ---: |",
        ]
        for row in test["per_class"]:
            lines.append(f"| {row['class']} | {fmt(row['ap50'])} | {fmt(row['map50_95'])} |")
        to = test["overall"]
        lines += [
            "",
            f"- 总体：P {fmt(to.get('metrics/precision(B)'))}，R {fmt(to.get('metrics/recall(B)'))}，"
            f"mAP@0.5 **{fmt(to.get('metrics/mAP50(B)'))}**，mAP@0.5:0.95 {fmt(to.get('metrics/mAP50-95(B)'))}",
            "- 该结果只作留出集参考，未用于选模型/调参；7 图样本量下波动极大。",
            "",
        ]
    lines += [
        "## 5. 模型与 ONNX",
        "",
        f"- best.pt：{export['best_bytes']} B，SHA-256 `{export['best_sha256']}`",
        f"- last.pt：{export['last_bytes']} B，SHA-256 `{export['last_sha256']}`",
        f"- ONNX：{export['onnx_bytes']} B，SHA-256 `{export['onnx_sha256']}`",
        f"- ONNX opset：{export['opset']}，输入 {export['onnx_latency']['input_shape']}，输出 {export['onnx_latency']['output_shapes']}",
        f"- 参数量（best.pt）：{export['params']:,}",
        "",
        "## 6. PC 推理时延（batch=1，50 次，预热 10 次）",
        "",
        "| backend | mean ms | p50 ms | p95 ms |",
        "| --- | ---: | ---: | ---: |",
        f"| ONNX Runtime CPU | {export['onnx_latency']['mean_ms']:.3f} | {export['onnx_latency']['p50_ms']:.3f} | {export['onnx_latency']['p95_ms']:.3f} |",
    ]
    gpu = export.get("torch_latency", {})
    if "mean_ms" in gpu:
        lines.append(f"| torch CUDA (raw forward) | {gpu['mean_ms']:.3f} | {gpu['p50_ms']:.3f} | {gpu['p95_ms']:.3f} |")
    lines += [
        "",
        "> ONNX Runtime 当前环境只有 CPU EP（onnxruntime 1.32.0）；GPU 数字为 torch raw forward，不含前后处理/NMS。",
        "",
        "## 7. 限制与风险",
        "",
        "- 68 张来自单一批次、手工采集，全部 `trigger=false`；不是 t36 触发采集数据。",
        "- stain 仅 8 张；4 类共 38 个框，30 张 good 为空标签；val/test 每类仅 1–2 个实例，指标置信区间很宽。",
        "- 无试样/批次 ID；`split_group` 逐图，无法排除同一试样不同角度的泄漏。",
        "- 存在强反光带和右下角红点；模型可能学习伪影。`scratch_004` 仍为 uncertain。",
        "- 不能把本结果写成最终验收精度，也不能据此冻结数据集或替代 T47。",
        "",
        "## 8. 复现命令",
        "",
        "```powershell",
        "$py = \"algorithm\\.venv\\Scripts\\python.exe\"",
        "& $py algorithm/train/prepare_dataset.py",
        "& $py algorithm/train/train.py --config algorithm/train/configs/t08_yolo11n_320.yaml",
        "& $py algorithm/train/evaluate_export.py --run-dir algorithm/train/runs/t08_yolo11n_320_e300 --with-test --write-md",
        "```",
        "",
    ]
    path.write_text("\n".join(lines), encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--run-dir", type=Path, required=True)
    parser.add_argument("--with-test", action="store_true")
    parser.add_argument("--skip-export", action="store_true")
    parser.add_argument("--write-md", action="store_true")
    parser.add_argument("--out-md", type=Path, default=None)
    args = parser.parse_args()

    root = args.root.resolve()
    run_dir = (args.run_dir if args.run_dir.is_absolute() else root / args.run_dir).resolve()
    meta = json.loads((run_dir / "run_meta.json").read_text(encoding="utf-8"))
    best = run_dir / "weights/best.pt"
    last = run_dir / "weights/last.pt"
    data = meta["data"]
    imgsz = int(meta["args"]["imgsz"])
    batch = int(meta["args"]["batch"])

    import torch
    import ultralytics
    from ultralytics import YOLO

    model = YOLO(str(best))
    val = model.val(
        data=data,
        split="val",
        imgsz=imgsz,
        batch=batch,
        device=meta["args"].get("device", "0"),
        workers=0,
        plots=True,
        project=str(run_dir / "eval"),
        name="val_final",
        exist_ok=True,
        verbose=True,
    )
    payload = {"val": metrics_payload(val, "val")}
    (run_dir / "metrics_val.json").write_text(json.dumps(payload["val"], indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    if args.with_test:
        test = YOLO(str(best)).val(
            data=data,
            split="test",
            imgsz=imgsz,
            batch=batch,
            device=meta["args"].get("device", "0"),
            workers=0,
            plots=True,
            project=str(run_dir / "eval"),
            name="test_final",
            exist_ok=True,
            verbose=True,
        )
        payload["test"] = metrics_payload(test, "test")
        (run_dir / "metrics_test.json").write_text(json.dumps(payload["test"], indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    export_info = {
        "best": str(best),
        "last": str(last),
        "best_bytes": best.stat().st_size,
        "last_bytes": last.stat().st_size,
        "best_sha256": sha256_file(best),
        "last_sha256": sha256_file(last),
        "params": sum(p.numel() for p in model.model.parameters()),
    }

    if not args.skip_export:
        export_path = Path(model.export(format="onnx", imgsz=imgsz, opset=12, simplify=True, dynamic=False, device=meta["args"].get("device", "0")))
        import onnx
        import onnxruntime as ort

        onnx_model = onnx.load(str(export_path))
        export_info["opset"] = [(o.domain or "ai.onnx", o.version) for o in onnx_model.opset_import]
        out_dir = root / "algorithm/train/exports"
        out_dir.mkdir(parents=True, exist_ok=True)
        final_onnx = out_dir / "t08_yolo11n_320.onnx"
        if final_onnx.exists():
            final_onnx.unlink()
        final_onnx.write_bytes(Path(export_path).read_bytes())
        export_info["onnx_path"] = str(final_onnx)
        export_info["onnx_bytes"] = final_onnx.stat().st_size
        export_info["onnx_sha256"] = sha256_file(final_onnx)
        export_info["onnx_providers"] = ort.get_available_providers()
        export_info["onnx_latency"] = bench_onnx(final_onnx)
        export_info["torch_latency"] = bench_torch(best, imgsz)

    payload["export"] = export_info
    payload["meta"] = {
        k: meta[k]
        for k in ("started_at", "finished_at", "python", "platform", "torch", "torch_cuda", "gpu", "ultralytics", "args", "command")
    }
    payload["dataset"] = json.loads((Path(data).parent / "dataset_summary.json").read_text(encoding="utf-8"))
    payload["best"] = str(best)
    payload["generated_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    (run_dir / "metrics_all.json").write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    if args.write_md:
        out_md = args.out_md or (root / "algorithm/train/metrics.md")
        write_markdown(out_md, payload)
        print(f"wrote {out_md}")

    overall = payload["val"]["overall"]
    print(
        json.dumps(
            {
                "val_mAP50": overall.get("metrics/mAP50(B)"),
                "val_mAP50_95": overall.get("metrics/mAP50-95(B)"),
                "test_mAP50": payload.get("test", {}).get("overall", {}).get("metrics/mAP50(B)") if args.with_test else None,
                "onnx": export_info.get("onnx_path"),
                "onnx_sha256": export_info.get("onnx_sha256"),
            },
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())