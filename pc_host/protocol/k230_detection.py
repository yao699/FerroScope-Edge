"""k230.detection.v1 协议校验器（仅标准库）。

K230（CanMV）单次触发检测结果的统一 JSON 协议，供 Python 上位机与通信桥使用。
结构契约见 ``pc_host/protocol/schema.json``，字段语义与传输约定见
``docs/integration/protocol.md``。P4/C5 不产生视觉结果（D-006），本协议只覆盖
K230 → 上位机（或 K230 → C5 MQTT 转发）。

用法::

    python -m pc_host.protocol.k230_detection --file result.json
    python -m pc_host.protocol.k230_detection --file t13_run1.json --legacy
    python -m pc_host.protocol.k230_detection --file result.json --json

或作为库::

    from pc_host.protocol.k230_detection import validate_json, adapt_t13
    result = validate_json(text)
    if not result.ok:
        print(result.codes, result.issues)

设计原则：零第三方依赖、无硬件可跑、不修改输入、错误码稳定可机读。
"""

from __future__ import annotations

import argparse
import json
import math
import re
import sys
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Iterable, Iterator, Mapping, Sequence

SCHEMA_ID = "k230.detection.v1"
SCHEMA_VERSION = "1.0"

STATUSES = ("ok", "no_detection", "timeout", "error")
TRIGGER_SOURCES = ("gpio", "software")
BBOX_SPACES = ("roi", "model")
QUANTIZATIONS = ("uint8", "int8", "float32")

TOP_LEVEL_REQUIRED = (
    "schema",
    "message_id",
    "device",
    "model",
    "capture",
    "timing_ms",
    "result",
    "detections",
    "error",
)

# 协议/校验错误码（V 前缀，PC 侧产生，非设备运行错误）
VALIDATION_CODES = {
    "V000_JSON_INVALID": "负载不是合法 JSON（含行尾多余字符）",
    "V001_SCHEMA_MISSING": "缺少 schema 字段",
    "V002_SCHEMA_UNSUPPORTED": "schema 不是 k230.detection.v1",
    "V003_FIELD_MISSING": "必填字段缺失（含 status 相关条件的字段）",
    "V004_FIELD_TYPE": "字段类型错误",
    "V005_ENUM_INVALID": "枚举值不在允许集合内",
    "V006_RANGE_INVALID": "数值越界（置信度/延迟/计数/阈值等）",
    "V007_TIMESTAMP_INVALID": "trigger_timestamp 不是 RFC 3339（必须带时区偏移）",
    "V008_BBOX_INVALID": "bbox 非法（宽高非正、坐标空间不支持、超出 ROI/模型输入）",
    "V009_CLASS_UNKNOWN": "class_id 超出 model.class_names 范围",
    "V010_CLASS_LABEL_MISMATCH": "label 与 model.class_names[class_id] 不一致",
    "V011_COUNT_MISMATCH": "result.count / max_score / is_defect 与 detections 不一致",
    "V012_NON_FINITE": "出现 NaN/Inf 数值",
    "V013_STATUS_INCONSISTENT": "status 与 error/detections/触发字段组合不合法",
    "V014_IMAGE_HASH_INVALID": "image_sha256 不是 64 位小写十六进制",
    "V015_TRIGGER_ID_INVALID": "trigger_id 必须为正整数（无触发时为 null）",
    "V016_TIMING_INVALID": "timing_ms 必须是有限的非负数",
    "V017_STREAM_LINE_INVALID": "串口/MQTT 帧超过大小上限",
    "V018_UNKNOWN_FIELD": "严格模式下出现未知字段",
}

# 设备侧运行错误码（写入 error.code；上位机据此分类统计）
RUNTIME_ERROR_CODES = {
    "K230_TRIGGER_TIMEOUT": "等待光电触发超时（未接线或产品未到位）",
    "K230_DEBOUNCE_REJECT": "触发被去抖逻辑拒绝",
    "K230_CAMERA_FAIL": "摄像头采集失败",
    "K230_MODEL_LOAD_FAIL": "kmodel 加载失败",
    "K230_INFERENCE_FAIL": "KPU 推理/后处理失败",
    "K230_STORAGE_FAIL": "SD 卡/文件写入失败",
    "K230_USB_WRITE_FAIL": "USB CDC 写出失败",
    "K230_UNKNOWN": "未分类设备错误",
}

MAX_FRAME_BYTES = 16 * 1024
MAX_DETECTIONS = 1000
BBOX_TOLERANCE_PX = 1.0
CONF_TOLERANCE = 1e-6
MAX_SCORE_TOLERANCE = 1e-4

_TIMESTAMP_RE = re.compile(
    r"^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2}):(\d{2})(?:\.(\d{1,6}))?(Z|[+-](\d{2}):(\d{2}))$"
)
_MESSAGE_ID_RE = re.compile(r"^[A-Za-z0-9._:-]{1,80}$")
_DEVICE_ID_RE = re.compile(r"^[A-Za-z0-9._-]{1,64}$")
_LABEL_RE = re.compile(r"^[a-z][a-z0-9_]{0,31}$")
_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")


@dataclass(frozen=True)
class Issue:
    """单条校验问题。"""

    code: str
    path: str
    message: str

    def as_dict(self) -> dict[str, str]:
        return {"code": self.code, "path": self.path, "message": self.message}

    def __str__(self) -> str:
        return f"{self.code} {self.path}: {self.message}"


@dataclass
class ValidationResult:
    """校验结果。``data`` 为输入对象本身（不修改）；解析失败时为 None。"""

    data: Any
    issues: list[Issue]

    @property
    def ok(self) -> bool:
        return not self.issues

    @property
    def codes(self) -> list[str]:
        return [issue.code for issue in self.issues]

    def raise_for_errors(self) -> None:
        if not self.ok:
            raise ProtocolError(self.issues)

    def as_dict(self) -> dict[str, Any]:
        return {
            "ok": self.ok,
            "issues": [issue.as_dict() for issue in self.issues],
        }


class ProtocolError(ValueError):
    """校验失败；携带结构化 issues。"""

    def __init__(self, issues: Sequence[Issue]):
        self.issues = list(issues)
        super().__init__("; ".join(str(issue) for issue in self.issues))


class _Collector:
    def __init__(self) -> None:
        self.issues: list[Issue] = []

    def add(self, code: str, path: str, message: str) -> None:
        self.issues.append(Issue(code=code, path=path, message=message))

    def extend(self, other: TheCollector) -> None:
        self.issues.extend(other.issues)


TheCollector = _Collector


def validate_message(message: Any, *, strict: bool = True) -> ValidationResult:
    """校验一条 k230.detection.v1 消息对象（dict）。返回结果，不抛异常。"""
    c = _Collector()
    if not isinstance(message, Mapping):
        c.add("V004_FIELD_TYPE", "$", "消息必须是 JSON 对象")
        return ValidationResult(data=None, issues=c.issues)

    obj = message
    _check_required_keys(c, obj, TOP_LEVEL_REQUIRED, "$")
    if strict:
        _check_unknown_keys(c, obj, set(TOP_LEVEL_REQUIRED), "$")

    schema = obj.get("schema")
    if schema is None:
        c.add("V001_SCHEMA_MISSING", "$.schema", "缺少 schema")
    elif schema != SCHEMA_ID:
        c.add("V002_SCHEMA_UNSUPPORTED", "$.schema", f"仅支持 {SCHEMA_ID}，收到 {schema!r}")

    _check_message_id(c, obj)
    device = _as_mapping(c, obj, "device", "$.device", strict, {"device_id", "board", "firmware", "run_id"})
    model = _as_mapping(c, obj, "model", "$.model", strict, {"name", "version", "class_names", "input_size", "quantization"})
    capture = _as_mapping(c, obj, "capture", "$.capture", strict, {
        "trigger_source", "trigger_id", "trigger_timestamp", "clock_synced",
        "capture_latency_ms", "conf_threshold", "nms_iou", "image_sha256",
        "image_bytes", "image_path", "roi",
    })
    timing = _as_mapping(c, obj, "timing_ms", "$.timing_ms", strict, None)
    result = _as_mapping(c, obj, "result", "$.result", strict, {"status", "count", "max_score", "is_defect"})
    error = obj.get("error")
    detections = obj.get("detections")

    class_names = _check_model(c, model if model is not None else {})
    _check_device(c, device if device is not None else {})
    status = _check_result(c, result if result is not None else {})
    det_list = _check_detections(c, detections, class_names, model if model is not None else {}, capture if capture is not None else {})
    _check_capture(c, capture if capture is not None else {}, status)
    _check_timing(c, timing if timing is not None else {})
    _check_error_consistency(c, status, error, det_list, result if result is not None else {})
    return ValidationResult(data=obj, issues=c.issues)


def validate_json(text: str | bytes, *, strict: bool = True) -> ValidationResult:
    """解析并校验一条 JSON 文本（串口一行为一条）。"""
    try:
        if isinstance(text, bytes):
            text = text.decode("utf-8-sig")
        obj = json.loads(text.lstrip("\ufeff"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        return ValidationResult(data=None, issues=[Issue("V000_JSON_INVALID", "$", f"JSON 解析失败: {exc}")])
    return validate_message(obj, strict=strict)


def validate_lines(lines: Iterable[str], *, strict: bool = True) -> list[tuple[int, ValidationResult]]:
    """逐行校验串口/MQTT 帧；空行跳过。返回 (行号, 结果) 列表。"""
    out: list[tuple[int, ValidationResult]] = []
    for lineno, raw in enumerate(lines, start=1):
        line = raw.rstrip("\r\n")
        if not line.strip():
            continue
        if len(raw.encode("utf-8")) > MAX_FRAME_BYTES:
            out.append((lineno, ValidationResult(
                data=None, issues=[Issue("V017_STREAM_LINE_INVALID", f"line {lineno}", f"帧超过 {MAX_FRAME_BYTES} 字节")])))
            continue
        out.append((lineno, validate_json(line.strip(), strict=strict)))
    return out


def validate_file(path: str | Path, *, legacy: bool = False, strict: bool = True) -> ValidationResult:
    """读取文件并校验；``legacy=True`` 时先经 T13 扁平格式适配。"""
    p = Path(path)
    try:
        raw = p.read_text(encoding="utf-8-sig")
    except OSError as exc:
        return ValidationResult(data=None, issues=[Issue("V000_JSON_INVALID", str(p), f"读取失败: {exc}")])
    try:
        obj = json.loads(raw.lstrip("\ufeff"))
    except json.JSONDecodeError as exc:
        return ValidationResult(data=None, issues=[Issue("V000_JSON_INVALID", str(p), f"JSON 解析失败: {exc}")])
    if legacy:
        obj = adapt_t13(obj)
    return validate_message(obj, strict=strict)


def adapt_t13(payload: Mapping[str, Any]) -> dict[str, Any]:
    """把 T13 扁平结果（k230/kpu_pipeline 实际输出）适配为 k230.detection.v1。

    仅用于历史证据/回放；新固件应直接输出 v1 格式。适配是显式、可追溯的：
    - trigger_source: software_bench → software
    - trigger_timestamp: 板端本地时间（无时区）按 +00:00 标注，clock_synced=false
    - bbox 保持 [x, y, w, h] 像素，bbox_space=roi
    - status: ok/timeout/error 直映；其他（init/triggered）→ error/K230_UNKNOWN
    """
    if not isinstance(payload, Mapping):
        raise TypeError("T13 payload 必须是 JSON 对象")

    status = str(payload.get("status") or "error")
    run_id = str(payload.get("run_id") or "unknown")[:48]
    source = str(payload.get("trigger_source") or "software")
    trigger_source = "gpio" if source == "gpio" else "software"
    trigger_id = payload.get("trigger_id")
    if status != "ok":
        trigger_id = None

    timings = payload.get("timings_ms") if isinstance(payload.get("timings_ms"), Mapping) else {}
    latency = _finite_or_none(timings.get("trigger_to_capture"))
    if status != "ok":
        latency = None

    ts_raw = payload.get("trigger_timestamp")
    trigger_timestamp = None
    clock_synced = False
    if status == "ok" and isinstance(ts_raw, str) and ts_raw.strip():
        trigger_timestamp = _canonicalize_board_time(ts_raw)
        year = trigger_timestamp[:4] if trigger_timestamp else ""
        clock_synced = year.isdigit() and int(year) >= 2026

    sha = payload.get("image_sha256")
    image_bytes = payload.get("image_bytes")
    if status != "ok":
        sha = None
        image_bytes = None

    roi = payload.get("roi")
    if not _is_int_pair(roi):
        roi = [400, 300]

    labels = payload.get("labels")
    if not (isinstance(labels, list) and labels and all(isinstance(x, str) for x in labels)):
        labels = ["scratch", "dent", "crack", "stain"]

    kmodel = str(payload.get("kmodel") or "")
    model_name = Path(kmodel).stem if kmodel else "yolo11n-k230"
    quantization = "uint8" if "uint8" in kmodel else "float32"

    detections: list[dict[str, Any]] = []
    for det in payload.get("detections") or []:
        if not isinstance(det, Mapping):
            continue
        class_id = det.get("class_id")
        label = det.get("label")
        if not isinstance(class_id, int) or not isinstance(label, str):
            continue
        detections.append({
            "class_id": class_id,
            "label": label,
            "score": float(det.get("score") or 0.0),
            "bbox": [
                float(det.get("x") or 0.0),
                float(det.get("y") or 0.0),
                float(det.get("w") or 0.0),
                float(det.get("h") or 0.0),
            ],
            "bbox_space": "roi",
        })

    v1_status = status if status in ("ok", "timeout", "error") else "error"
    if v1_status == "ok" and not detections:
        v1_status = "no_detection"
    count = len(detections)
    max_score = max((d["score"] for d in detections), default=None)
    error_obj = None
    if v1_status == "timeout":
        error_obj = {"code": "K230_TRIGGER_TIMEOUT", "message": str(payload.get("error") or "no trigger event")}
    elif v1_status == "error":
        error_obj = {"code": "K230_UNKNOWN", "message": str(payload.get("error") or "device error")[:200]}

    timing_ms = {"inference": 0.0, "total": 0.0}
    for key, value in (timings or {}).items():
        number = _finite_or_none(value)
        if number is not None:
            timing_ms[str(key)] = number

    capture: dict[str, Any] = {
        "trigger_source": trigger_source,
        "trigger_id": int(trigger_id) if isinstance(trigger_id, int) and trigger_id > 0 else None,
        "trigger_timestamp": trigger_timestamp,
        "clock_synced": clock_synced,
        "capture_latency_ms": latency,
        "image_sha256": sha if isinstance(sha, str) and _SHA256_RE.match(sha) else None,
        "image_bytes": int(image_bytes) if isinstance(image_bytes, int) and image_bytes > 0 else None,
        "roi": [int(roi[0]), int(roi[1])],
    }
    if payload.get("image_path"):
        capture["image_path"] = str(payload["image_path"])[:160]
    if isinstance(payload.get("conf"), (int, float)):
        capture["conf_threshold"] = float(payload["conf"])
    if isinstance(payload.get("nms"), (int, float)):
        capture["nms_iou"] = float(payload["nms"])

    return {
        "schema": SCHEMA_ID,
        "message_id": f"legacy:{run_id}"[:80],
        "device": {
            "device_id": "k230-lp4-01",
            "board": str(payload.get("board") or "01Studio CanMV-K230-LP4-V3.0")[:64],
            "run_id": run_id,
        },
        "model": {
            "name": model_name[:64],
            "version": "t08-v1",
            "class_names": labels,
            "input_size": [int(payload["model_input"][0]), int(payload["model_input"][1])]
            if _is_int_pair(payload.get("model_input")) else [320, 320],
            "quantization": quantization,
        },
        "capture": capture,
        "timing_ms": timing_ms,
        "result": {
            "status": v1_status,
            "count": count,
            "max_score": max_score,
            "is_defect": v1_status == "ok" and count > 0,
        },
        "detections": detections,
        "error": error_obj,
    }


# --------------------------------------------------------------------------- #
# 内部校验步骤
# --------------------------------------------------------------------------- #

def _check_required_keys(c: _Collector, obj: Mapping[str, Any], keys: Sequence[str], base: str) -> None:
    for key in keys:
        if key not in obj:
            c.add("V003_FIELD_MISSING", f"{base}.{key}" if base != "$" else f"$.{key}", "必填字段缺失")


def _check_unknown_keys(c: _Collector, obj: Mapping[str, Any], allowed: set[str], base: str) -> None:
    for key in obj:
        if key not in allowed:
            c.add("V018_UNKNOWN_FIELD", f"{base}.{key}", "未知字段（strict=true）")


def _as_mapping(
    c: _Collector,
    obj: Mapping[str, Any],
    key: str,
    path: str,
    strict: bool,
    allowed: set[str] | None,
) -> Mapping[str, Any] | None:
    value = obj.get(key)
    if not isinstance(value, Mapping):
        if key in obj:
            c.add("V004_FIELD_TYPE", path, "必须是 JSON 对象")
        return None
    if strict and allowed is not None:
        _check_unknown_keys(c, value, allowed, path)
    return value


def _check_message_id(c: _Collector, obj: Mapping[str, Any]) -> None:
    value = obj.get("message_id")
    if not isinstance(value, str):
        if "message_id" in obj:
            c.add("V004_FIELD_TYPE", "$.message_id", "必须是字符串")
        return
    if not _MESSAGE_ID_RE.match(value):
        c.add("V006_RANGE_INVALID", "$.message_id", "只允许字母数字及 . _ : -，长度 1..80")


def _check_device(c: _Collector, device: Mapping[str, Any]) -> None:
    if "device_id" not in device:
        c.add("V003_FIELD_MISSING", "$.device.device_id", "必填字段缺失")
        return
    device_id = device.get("device_id")
    if not isinstance(device_id, str):
        if "device_id" in device:
            c.add("V004_FIELD_TYPE", "$.device.device_id", "必须是字符串")
        return
    if not _DEVICE_ID_RE.match(device_id):
        c.add("V006_RANGE_INVALID", "$.device.device_id", "只允许字母数字及 . _ -，长度 1..64")


def _check_model(c: _Collector, model: Mapping[str, Any]) -> list[str]:
    if "class_names" not in model:
        c.add("V003_FIELD_MISSING", "$.model.class_names", "必填字段缺失")
        return []
    class_names = model.get("class_names")
    if not isinstance(class_names, list) or not class_names:
        c.add("V004_FIELD_TYPE", "$.model.class_names", "必须是非空字符串数组")
        return []
    clean: list[str] = []
    for i, name in enumerate(class_names):
        if not isinstance(name, str) or not _LABEL_RE.match(name):
            c.add("V004_FIELD_TYPE", f"$.model.class_names[{i}]", "类别名必须匹配 ^[a-z][a-z0-9_]{0,31}$")
            continue
        clean.append(name)
    if len(set(class_names)) != len(class_names):
        c.add("V006_RANGE_INVALID", "$.model.class_names", "类别名重复")
    size = model.get("input_size")
    if size is not None and not _is_int_pair(size):
        c.add("V004_FIELD_TYPE", "$.model.input_size", "必须是两个正整数")
    quant = model.get("quantization")
    if quant is not None and quant not in QUANTIZATIONS:
        c.add("V005_ENUM_INVALID", "$.model.quantization", f"允许 {QUANTIZATIONS}")
    return clean


def _check_result(c: _Collector, result: Mapping[str, Any]) -> str | None:
    for key in ("status", "count", "is_defect"):
        if key not in result:
            c.add("V003_FIELD_MISSING", f"$.result.{key}", "必填字段缺失")
    status = result.get("status")
    if status is None:
        return None
    if status not in STATUSES:
        c.add("V005_ENUM_INVALID", "$.result.status", f"允许 {STATUSES}")
        return None
    count = result.get("count")
    if not isinstance(count, int) or isinstance(count, bool):
        if "count" in result:
            c.add("V004_FIELD_TYPE", "$.result.count", "必须是整数")
    elif count < 0 or count > MAX_DETECTIONS:
        c.add("V006_RANGE_INVALID", "$.result.count", f"必须在 0..{MAX_DETECTIONS}")
    is_defect = result.get("is_defect")
    if not isinstance(is_defect, bool) and "is_defect" in result:
        c.add("V004_FIELD_TYPE", "$.result.is_defect", "必须是布尔值")
    max_score = result.get("max_score")
    if max_score is not None:
        if not _is_number(max_score):
            c.add("V004_FIELD_TYPE", "$.result.max_score", "必须是数字或 null")
        elif not (0.0 <= max_score <= 1.0):
            c.add("V006_RANGE_INVALID", "$.result.max_score", "必须在 0..1")
    return status


def _check_detections(
    c: _Collector,
    detections: Any,
    class_names: Sequence[str],
    model: Mapping[str, Any],
    capture: Mapping[str, Any],
) -> list[Mapping[str, Any]]:
    if not isinstance(detections, list):
        if detections is not None:
            c.add("V004_FIELD_TYPE", "$.detections", "必须是数组")
        return []
    if len(detections) > MAX_DETECTIONS:
        c.add("V006_RANGE_INVALID", "$.detections", f"最多 {MAX_DETECTIONS} 条")
    roi = capture.get("roi")
    roi_pair = (int(roi[0]), int(roi[1])) if _is_int_pair(roi) else (400, 300)
    input_size = model.get("input_size")
    model_pair = (int(input_size[0]), int(input_size[1])) if _is_int_pair(input_size) else None
    conf = capture.get("conf_threshold")

    clean: list[Mapping[str, Any]] = []
    for i, det in enumerate(detections):
        path = f"$.detections[{i}]"
        if not isinstance(det, Mapping):
            c.add("V004_FIELD_TYPE", path, "必须是对象")
            continue
        clean.append(det)
        for key in ("class_id", "label", "score", "bbox"):
            if key not in det:
                c.add("V003_FIELD_MISSING", f"{path}.{key}", "必填字段缺失")
        class_id = det.get("class_id")
        if not isinstance(class_id, int) or isinstance(class_id, bool):
            if "class_id" in det:
                c.add("V004_FIELD_TYPE", f"{path}.class_id", "必须是整数")
            class_id = None
        else:
            if not (0 <= class_id < len(class_names)):
                c.add("V009_CLASS_UNKNOWN", f"{path}.class_id", f"越界（有效 0..{len(class_names) - 1}）")
                class_id = None
        label = det.get("label")
        if not isinstance(label, str):
            if "label" in det:
                c.add("V004_FIELD_TYPE", f"{path}.label", "必须是字符串")
        elif not _LABEL_RE.match(label):
            c.add("V004_FIELD_TYPE", f"{path}.label", "类别名格式非法")
        elif class_id is not None and class_names[class_id] != label:
            c.add("V010_CLASS_LABEL_MISMATCH", f"{path}.label", f"应为 {class_names[class_id]!r}")
        score = det.get("score")
        if not _is_number(score):
            if "score" in det:
                c.add("V004_FIELD_TYPE", f"{path}.score", "必须是数字")
        else:
            if not math.isfinite(score):
                c.add("V012_NON_FINITE", f"{path}.score", "score 不是有限数")
            elif not (0.0 <= score <= 1.0):
                c.add("V006_RANGE_INVALID", f"{path}.score", "必须在 0..1")
            elif conf is not None and _is_number(conf) and score < float(conf) - CONF_TOLERANCE:
                c.add("V006_RANGE_INVALID", f"{path}.score", f"低于 conf_threshold={conf}")
        bbox = det.get("bbox")
        if not _is_num_quad(bbox):
            if "bbox" in det:
                c.add("V004_FIELD_TYPE", f"{path}.bbox", "必须是 4 个非负数 [x,y,w,h]")
        else:
            x, y, w, h = (float(v) for v in bbox)
            if not all(math.isfinite(v) for v in (x, y, w, h)):
                c.add("V012_NON_FINITE", f"{path}.bbox", "bbox 含 NaN/Inf")
            space = det.get("bbox_space", "roi")
            if space not in BBOX_SPACES:
                c.add("V005_ENUM_INVALID", f"{path}.bbox_space", f"允许 {BBOX_SPACES}")
            elif w <= 0 or h <= 0:
                c.add("V008_BBOX_INVALID", f"{path}.bbox", "宽高必须为正")
            else:
                limit_x, limit_y = roi_pair
                if space == "model":
                    if model_pair is None:
                        c.add("V008_BBOX_INVALID", f"{path}.bbox_space", "bbox_space=model 需要 model.input_size")
                    else:
                        limit_x, limit_y = model_pair
                if x > limit_x + BBOX_TOLERANCE_PX or y > limit_y + BBOX_TOLERANCE_PX:
                    c.add("V008_BBOX_INVALID", f"{path}.bbox", f"左上角超出 {space} 边界 {limit_x}x{limit_y}")
                elif x + w > limit_x + BBOX_TOLERANCE_PX or y + h > limit_y + BBOX_TOLERANCE_PX:
                    c.add("V008_BBOX_INVALID", f"{path}.bbox", f"右下角超出 {space} 边界 {limit_x}x{limit_y}")
    return clean


def _check_capture(c: _Collector, capture: Mapping[str, Any], status: str | None) -> None:
    if "trigger_source" not in capture:
        c.add("V003_FIELD_MISSING", "$.capture.trigger_source", "必填字段缺失")
    source = capture.get("trigger_source")
    if source is not None and source not in TRIGGER_SOURCES:
        c.add("V005_ENUM_INVALID", "$.capture.trigger_source", f"允许 {TRIGGER_SOURCES}")
    trigger_id = capture.get("trigger_id")
    if trigger_id is not None:
        if not isinstance(trigger_id, int) or isinstance(trigger_id, bool) or trigger_id < 1:
            c.add("V015_TRIGGER_ID_INVALID", "$.capture.trigger_id", "必须是正整数或 null")

    captured = status in ("ok", "no_detection")
    if captured:
        if not isinstance(trigger_id, int) or isinstance(trigger_id, bool) or trigger_id < 1:
            c.add("V003_FIELD_MISSING", "$.capture.trigger_id", "已采集消息必须有 trigger_id")
        latency = capture.get("capture_latency_ms")
        if not _is_number(latency):
            c.add("V003_FIELD_MISSING", "$.capture.capture_latency_ms", "已采集消息必须有延迟")
        elif not (0.0 <= latency <= 60000.0):
            c.add("V006_RANGE_INVALID", "$.capture.capture_latency_ms", "必须在 0..60000")
        sha = capture.get("image_sha256")
        if not isinstance(sha, str) or not _SHA256_RE.match(sha):
            c.add("V014_IMAGE_HASH_INVALID", "$.capture.image_sha256", "必须是 64 位小写十六进制")
        size = capture.get("image_bytes")
        if not isinstance(size, int) or isinstance(size, bool) or size < 1:
            c.add("V003_FIELD_MISSING", "$.capture.image_bytes", "已采集消息必须有 image_bytes")
        ts = capture.get("trigger_timestamp")
        if not isinstance(ts, str) or not _valid_rfc3339(ts):
            c.add("V007_TIMESTAMP_INVALID", "$.capture.trigger_timestamp", "已采集消息必须有 RFC 3339 时间戳")
    else:
        if trigger_id is not None:
            c.add("V013_STATUS_INCONSISTENT", "$.capture.trigger_id", f"status={status} 时 trigger_id 应为 null")
        for key in ("trigger_timestamp", "capture_latency_ms", "image_sha256", "image_bytes"):
            if capture.get(key) is not None:
                c.add("V013_STATUS_INCONSISTENT", f"$.capture.{key}", f"status={status} 时应为 null")
        if isinstance(capture.get("trigger_timestamp"), str):
            c.add("V007_TIMESTAMP_INVALID", "$.capture.trigger_timestamp", "未采集消息不应带时间戳")

    roi = capture.get("roi")
    if not _is_int_pair(roi):
        c.add("V003_FIELD_MISSING", "$.capture.roi", "roi 必须是 [w,h] 两个正整数")
    conf = capture.get("conf_threshold")
    if conf is not None:
        if not _is_number(conf) or not (0.0 <= conf <= 1.0):
            c.add("V006_RANGE_INVALID", "$.capture.conf_threshold", "必须在 0..1")
    iou = capture.get("nms_iou")
    if iou is not None:
        if not _is_number(iou) or not (0.0 <= iou <= 1.0):
            c.add("V006_RANGE_INVALID", "$.capture.nms_iou", "必须在 0..1")
    if "clock_synced" in capture and not isinstance(capture["clock_synced"], bool):
        c.add("V004_FIELD_TYPE", "$.capture.clock_synced", "必须是布尔值")


def _check_timing(c: _Collector, timing: Mapping[str, Any]) -> None:
    for key in ("inference", "total"):
        if key not in timing:
            c.add("V003_FIELD_MISSING", f"$.timing_ms.{key}", "必填字段缺失")
    for key, value in timing.items():
        if not _is_number(value):
            c.add("V004_FIELD_TYPE", f"$.timing_ms.{key}", "必须是数字")
        elif not math.isfinite(value):
            c.add("V012_NON_FINITE", f"$.timing_ms.{key}", "不是有限数")
        elif value < 0:
            c.add("V016_TIMING_INVALID", f"$.timing_ms.{key}", "不能为负")


def _check_error_consistency(
    c: _Collector,
    status: str | None,
    error: Any,
    detections: Sequence[Mapping[str, Any]],
    result: Mapping[str, Any],
) -> None:
    count = len(detections)
    if status == "ok" and count < 1:
        c.add("V013_STATUS_INCONSISTENT", "$.result.status", "status=ok 但 detections 为空；无缺陷应使用 no_detection")
    if status in ("no_detection", "timeout") and count != 0:
        c.add("V013_STATUS_INCONSISTENT", "$.detections", f"status={status} 时 detections 必须为空")
    if status == "error" and error is None:
        c.add("V013_STATUS_INCONSISTENT", "$.error", "status=error 必须给出 error 对象")
    if status in ("ok", "no_detection") and error is not None:
        c.add("V013_STATUS_INCONSISTENT", "$.error", f"status={status} 时 error 必须为 null")

    if error is not None:
        if not isinstance(error, Mapping):
            c.add("V004_FIELD_TYPE", "$.error", "必须是对象或 null")
        else:
            code = error.get("code")
            if code not in RUNTIME_ERROR_CODES:
                c.add("V005_ENUM_INVALID", "$.error.code", f"允许 {sorted(RUNTIME_ERROR_CODES)}")
            elif status == "timeout" and code != "K230_TRIGGER_TIMEOUT":
                c.add("V013_STATUS_INCONSISTENT", "$.error.code", "status=timeout 时必须是 K230_TRIGGER_TIMEOUT")
            message = error.get("message")
            if not isinstance(message, str) or not message.strip():
                c.add("V004_FIELD_TYPE", "$.error.message", "必须是非空字符串")
            elif len(message) > 200:
                c.add("V006_RANGE_INVALID", "$.error.message", "最多 200 字符")

    reported_count = result.get("count")
    if isinstance(reported_count, int) and not isinstance(reported_count, bool) and reported_count != count:
        c.add("V011_COUNT_MISMATCH", "$.result.count", f"count={reported_count} 但 detections={count}")

    is_defect = result.get("is_defect")
    expected_defect = status == "ok" and count > 0
    if isinstance(is_defect, bool) and is_defect != expected_defect:
        c.add("V011_COUNT_MISMATCH", "$.result.is_defect", f"应为 {expected_defect}")

    scores = [float(d["score"]) for d in detections if _is_number(d.get("score"))]
    reported_max = result.get("max_score")
    if scores:
        expected_max = max(scores)
        if not _is_number(reported_max):
            c.add("V011_COUNT_MISMATCH", "$.result.max_score", f"应约为 {expected_max:.6f}")
        elif abs(float(reported_max) - expected_max) > MAX_SCORE_TOLERANCE:
            c.add("V011_COUNT_MISMATCH", "$.result.max_score", f"应约为 {expected_max:.6f}")
    elif reported_max is not None:
        c.add("V011_COUNT_MISMATCH", "$.result.max_score", "无检测时应为 null")


def _canonicalize_board_time(text: str) -> str | None:
    """板端 "YYYY-MM-DD HH:MM:SS" → RFC 3339（按 +00:00 标注，clock_synced=false）。"""
    text = text.strip()
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M:%S"):
        try:
            dt = datetime.strptime(text, fmt)
            return dt.strftime("%Y-%m-%dT%H:%M:%S") + "+00:00"
        except ValueError:
            continue
    return None


def _valid_rfc3339(text: str) -> bool:
    match = _TIMESTAMP_RE.match(text)
    if not match:
        return False
    year, month, day, hour, minute, second = (int(match.group(i)) for i in range(1, 7))
    try:
        datetime(year, month, day, hour, minute, min(second, 59))
    except ValueError:
        return False
    offset = match.group(8)
    if offset == "Z":
        return True
    return True


def _is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _finite_or_none(value: Any) -> float | None:
    if _is_number(value) and math.isfinite(value):
        return float(value)
    return None


def _is_int_pair(value: Any) -> bool:
    return (
        isinstance(value, list)
        and len(value) == 2
        and all(isinstance(v, int) and not isinstance(v, bool) and v > 0 for v in value)
    )


def _is_num_quad(value: Any) -> bool:
    return (
        isinstance(value, list)
        and len(value) == 4
        and all(_is_number(v) for v in value)
    )


# --------------------------------------------------------------------------- #
# CLI
# --------------------------------------------------------------------------- #

def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m pc_host.protocol.k230_detection",
        description="校验 K230 k230.detection.v1 检测结果",
    )
    parser.add_argument("--file", required=True, help="待校验的 JSON 文件")
    parser.add_argument("--legacy", action="store_true", help="输入为 T13 扁平格式，先适配再校验")
    parser.add_argument("--json", action="store_true", help="以 JSON 输出校验结果")
    parser.add_argument("--allow-unknown-fields", action="store_true", help="允许未知字段（strict=false）")
    args = parser.parse_args(argv)

    result = validate_file(args.file, legacy=args.legacy, strict=not args.allow_unknown_fields)
    if args.json:
        payload = result.as_dict()
        payload["file"] = str(args.file)
        payload["legacy"] = args.legacy
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        print(f"file: {args.file}")
        print(f"legacy: {args.legacy}")
        print(f"ok: {result.ok}")
        for issue in result.issues:
            print(f"  - {issue}")
    return 0 if result.ok else 1


if __name__ == "__main__":
    sys.exit(main())