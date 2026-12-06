"""K230 detection result -> k230.detection.v1 (T16).

Pure MicroPython/CPython module: no camera, media, machine or network imports.
The board runner builds a v1 message from the T13 flat payload and can upload
one JSON line over a serial transport.

Important semantics:
- no trigger (timeout/error, trigger_id=None) is *not uploadable*;
- a trigger that produced zero detections is uploadable as ``no_detection``;
- the board RTC is not synchronized, so ``clock_synced`` defaults to false and
  the timestamp is emitted with ``+00:00`` as an explicitly unsynchronized
  local time (consumer must not align it across devices).
"""

import json

SCHEMA_ID = "k230.detection.v1"
DEFAULT_DEVICE_ID = "k230-lp4-01"
DEFAULT_CLASS_NAMES = ["scratch", "dent", "crack", "stain"]
MAX_LINE_BYTES = 16384


def _finite_or_none(value):
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if number != number or number in (float("inf"), float("-inf")):
        return None
    return number


def _int_or_none(value):
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    try:
        number = int(value)
    except (TypeError, ValueError):
        return None
    return number


def _positive_int_or_none(value):
    """Accept only a real positive int; do not coerce 0/float/string."""
    if isinstance(value, bool) or not isinstance(value, int):
        return None
    return value if value >= 1 else None


def _sha_or_none(value):
    if not isinstance(value, str):
        return None
    value = value.lower()
    if len(value) != 64:
        return None
    for ch in value:
        if ch not in "0123456789abcdef":
            return None
    return value


def _days_in_month(year, month):
    if month == 2:
        if year % 4 == 0 and (year % 100 != 0 or year % 400 == 0):
            return 29
        return 28
    if month in (4, 6, 9, 11):
        return 30
    return 31


def _digits(text):
    if not text:
        return False
    for ch in text:
        if ch < "0" or ch > "9":
            return False
    return True


def _canonical_timestamp(raw):
    """Validate RFC 3339 (or board-local ``YYYY-MM-DD HH:MM:SS``).

    Board time has no timezone; it is marked ``+00:00`` and ``clock_synced``
    stays false.  Invalid dates/times/offsets return ``None``; the old loose
    ``"T" in text`` check let ``2025-13-40T...`` through and made
    ``is_uploadable()`` accept a malformed timestamp.
    """
    if not isinstance(raw, str):
        return None
    text = raw.strip()
    if not text:
        return None

    body = text
    tz = ""
    if text.endswith("Z"):
        body = text[:-1]
        tz = "Z"
    else:
        cut = -1
        for index in range(len(text) - 1, 9, -1):
            if text[index] in "+-":
                cut = index
                break
        if cut >= 0:
            tz = text[cut:]
            body = text[:cut]

    if len(body) < 19 or body[10] not in ("T", " "):
        return None
    date_part = body[:10]
    time_part = body[11:19]
    if date_part[4] != "-" or date_part[7] != "-":
        return None
    if time_part[2] != ":" or time_part[5] != ":":
        return None
    if not (_digits(date_part[:4]) and _digits(date_part[5:7]) and
            _digits(date_part[8:10]) and _digits(time_part[:2]) and
            _digits(time_part[3:5]) and _digits(time_part[6:8])):
        return None

    year = int(date_part[:4])
    month = int(date_part[5:7])
    day = int(date_part[8:10])
    hour = int(time_part[:2])
    minute = int(time_part[3:5])
    second = int(time_part[6:8])
    if year < 1 or month < 1 or month > 12:
        return None
    if day < 1 or day > _days_in_month(year, month):
        return None
    if hour > 23 or minute > 59 or second > 59:
        return None

    fraction = ""
    if len(body) > 19:
        if body[19] != "." or len(body) < 21:
            return None
        fraction = body[20:]
        if len(fraction) > 6 or not _digits(fraction):
            return None

    if not tz:
        tz = "+00:00"
    elif tz != "Z":
        if len(tz) != 6 or tz[0] not in "+-" or tz[3] != ":":
            return None
        if not (_digits(tz[1:3]) and _digits(tz[4:6])):
            return None
        if int(tz[1:3]) > 23 or int(tz[4:6]) > 59:
            return None

    return (date_part + "T" + time_part +
            (("." + fraction) if fraction else "") + tz)


def _status_and_error(payload):
    raw = str(payload.get("status") or "error")
    if raw == "ok":
        return "ok", None
    if raw == "no_detection":
        return "no_detection", None
    if raw == "timeout":
        return "timeout", {
            "code": "K230_TRIGGER_TIMEOUT",
            "message": str(payload.get("error") or "no trigger event")[:200],
        }
    if raw == "error":
        text = str(payload.get("error") or "device error").lower()
        if "model" in text or "kmodel" in text:
            code = "K230_MODEL_LOAD_FAIL"
        elif "camera" in text or "snapshot" in text:
            code = "K230_CAMERA_FAIL"
        elif "storage" in text or "save" in text:
            code = "K230_STORAGE_FAIL"
        elif "infer" in text or "preprocess" in text or "postprocess" in text:
            code = "K230_INFERENCE_FAIL"
        else:
            code = "K230_UNKNOWN"
        return "error", {
            "code": code,
            "message": str(payload.get("error") or "device error")[:200],
        }
    # init/triggered or any incomplete state: never call it ok.
    return "error", {
        "code": "K230_UNKNOWN",
        "message": ("incomplete device status: " + raw)[:200],
    }


def _clean_detections(payload, class_names):
    out = []
    for item in payload.get("detections") or []:
        if not isinstance(item, dict):
            continue
        class_id = _int_or_none(item.get("class_id"))
        label = item.get("label")
        score = _finite_or_none(item.get("score"))
        if class_id is None or not isinstance(label, str) or score is None:
            continue
        if class_id < 0 or class_id >= len(class_names):
            continue
        if label != class_names[class_id]:
            continue
        bbox = [
            _finite_or_none(item.get("x")),
            _finite_or_none(item.get("y")),
            _finite_or_none(item.get("w")),
            _finite_or_none(item.get("h")),
        ]
        if any(v is None or v < 0 for v in bbox) or bbox[2] <= 0 or bbox[3] <= 0:
            continue
        out.append({
            "class_id": class_id,
            "label": label,
            "score": round(score, 5),
            "bbox": [round(v, 2) for v in bbox],
            "bbox_space": "roi",
        })
    return out


def _capture_problem(ts, sha, image_bytes, latency, roi):
    """Return a short reason when an uploadable capture is incomplete.

    ``image_bytes`` is deliberately *not* coerced: a tampered ``0``/``-1`` or
    a float must be rejected instead of becoming a positive integer.
    """
    problems = []
    if ts is None:
        problems.append("trigger_timestamp")
    if sha is None:
        problems.append("image_sha256")
    if not (isinstance(image_bytes, int) and not isinstance(image_bytes, bool)
            and image_bytes >= 1):
        problems.append("image_bytes")
    if latency is None or latency < 0 or latency > 60000:
        problems.append("capture_latency_ms")
    if not (isinstance(roi, list) and len(roi) == 2 and
            all(isinstance(x, int) and not isinstance(x, bool) and
                0 < x <= 4096 for x in roi)):
        problems.append("roi")
    return problems


def _stable_suffix(text):
    """Short stable digest used only when an ID exceeds its budget."""
    try:
        import hashlib
        digest = hashlib.sha256(text.encode("utf-8")).digest()
        try:
            import ubinascii
            return ubinascii.hexlify(digest).decode()[:16]
        except ImportError:
            return digest.hex()[:16]
    except Exception:
        return "%016x" % (abs(hash(text)) & 0xFFFFFFFFFFFFFFFF)


def _budget_id(value, limit=24):
    """Keep message_id <=80 while retaining a stable ID when truncated."""
    text = str(value)
    if len(text) <= limit:
        return text
    # 7 readable chars + "-" + 16 hex (64-bit digest) = 24 chars.
    return text[:limit - 17] + "-" + _stable_suffix(text)


def build_v1(payload, device_id=DEFAULT_DEVICE_ID, clock_synced=False,
             firmware=None):
    """Build a schema-compatible k230.detection.v1 object from T13 payload."""
    if not isinstance(payload, dict):
        raise TypeError("payload must be a dict")

    status, error = _status_and_error(payload)

    labels = payload.get("labels")
    if not (isinstance(labels, list) and labels and all(isinstance(x, str) for x in labels)):
        labels = list(DEFAULT_CLASS_NAMES)
    detections = _clean_detections(payload, labels)

    if status == "ok" and not detections:
        status = "no_detection"
        error = None

    run_id = str(payload.get("run_id") or "unknown")[:48]
    trigger_id = None
    if status in ("ok", "no_detection"):
        trigger_id = _int_or_none(payload.get("trigger_id"))
        if trigger_id is not None and trigger_id <= 0:
            trigger_id = None

    timings = payload.get("timings_ms")
    if not isinstance(timings, dict):
        timings = {}
    latency = _finite_or_none(timings.get("trigger_to_capture"))
    ts = _canonical_timestamp(payload.get("trigger_timestamp"))
    sha = _sha_or_none(payload.get("image_sha256"))
    image_bytes = _positive_int_or_none(payload.get("image_bytes"))

    roi = payload.get("roi")
    roi_valid = (isinstance(roi, list) and len(roi) == 2 and
                 all(isinstance(x, int) and 0 < x <= 4096 for x in roi))
    if not roi_valid:
        roi = [400, 300]

    if status in ("ok", "no_detection"):
        problems = []
        if trigger_id is None:
            problems.append("trigger_id")
        problems.extend(_capture_problem(ts, sha, image_bytes, latency, roi if roi_valid else None))
        if problems:
            # Never upload a trigger frame that lacks mandatory capture
            # metadata; degrade to a local error and keep the details in the
            # message for diagnostics.
            status = "error"
            error = {
                "code": "K230_CAMERA_FAIL",
                "message": ("incomplete capture: " + ", ".join(problems))[:200],
            }
    if status == "error":
        detections = []
        # V013: timeout/error messages must not carry capture evidence.
        trigger_id = None
        ts = None
        latency = None
        sha = None
        image_bytes = None

    source = str(payload.get("trigger_source") or "software")
    trigger_source = "gpio" if source == "gpio" else "software"

    kmodel = str(payload.get("kmodel") or "")
    model_name = "yolo11n-k230"
    if kmodel:
        model_name = kmodel.replace("\\", "/").split("/")[-1]
        if model_name.endswith(".kmodel"):
            model_name = model_name[:-7]

    timing_ms = {"inference": 0.0, "total": 0.0}
    for key, value in timings.items():
        number = _finite_or_none(value)
        if number is not None:
            timing_ms[str(key)] = number

    capture = {
        "trigger_source": trigger_source,
        "trigger_id": trigger_id,
        "trigger_timestamp": ts,
        "clock_synced": bool(clock_synced),
        "capture_latency_ms": latency,
        "image_sha256": sha,
        "image_bytes": image_bytes,
        "roi": [int(roi[0]), int(roi[1])],
    }
    image_path = payload.get("image_path")
    if isinstance(image_path, str) and image_path:
        capture["image_path"] = image_path[:160]
    conf = _finite_or_none(payload.get("conf"))
    if conf is not None and 0 <= conf <= 1:
        capture["conf_threshold"] = conf
    nms = _finite_or_none(payload.get("nms"))
    if nms is not None and 0 <= nms <= 1:
        capture["nms_iou"] = nms

    count = len(detections)
    scores = [d["score"] for d in detections]
    max_score = max(scores) if scores else None
    device_part = _budget_id(device_id)
    run_part = _budget_id(run_id)
    message_id = "%s:%s" % (device_part, run_part)
    if trigger_id is not None:
        message_id = "%s:%s:%d" % (device_part, run_part, trigger_id)

    device = {"device_id": device_id, "run_id": run_id}
    board = payload.get("board")
    if isinstance(board, str) and board:
        device["board"] = board[:64]
    if isinstance(firmware, str) and firmware:
        device["firmware"] = firmware[:64]

    model_input = payload.get("model_input")
    if not (isinstance(model_input, list) and len(model_input) == 2 and
            all(isinstance(x, int) and x > 0 for x in model_input)):
        model_input = [320, 320]

    return {
        "schema": SCHEMA_ID,
        "message_id": message_id,
        "device": device,
        "model": {
            "name": model_name[:64],
            "version": "t08-v1",
            "class_names": labels,
            "input_size": [int(model_input[0]), int(model_input[1])],
            "quantization": "uint8" if "uint8" in kmodel else "float32",
        },
        "capture": capture,
        "timing_ms": timing_ms,
        "result": {
            "status": status,
            "count": count,
            "max_score": max_score,
            "is_defect": status == "ok" and count > 0,
        },
        "detections": detections,
        "error": error,
    }


def _strict_timestamp(raw):
    """RFC 3339 with an explicit offset; do not accept board-local text.

    ``_canonical_timestamp()`` intentionally accepts ``YYYY-MM-DD HH:MM:SS``
    and adds ``+00:00`` for the board's unsynchronized clock.  Upload must be
    stricter: a raw value without a timezone is a schema error (V007), not a
    value to normalize.
    """
    if not isinstance(raw, str):
        return False
    text = raw
    if not text or text != text.strip() or len(text) < 20:
        return False
    if text[10] != "T":
        return False
    has_tz = text.endswith("Z")
    if not has_tz and len(text) >= 6:
        has_tz = text[-6] in "+-" and text[-3] == ":"
    if not has_tz:
        return False
    return _canonical_timestamp(text) is not None


def _strict_number(value):
    """A JSON number, not bool/string; finite and non-negative."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return False
    if value != value or value in (float("inf"), float("-inf")):
        return False
    return True


def validate_upload_message(message, strict=True):
    """Board-side strict check of the *raw* object before transport.

    This is deliberately separate from :func:`is_uploadable`, which normalizes
    trigger_id/timestamp/hash/latency for tolerant consumption.  The board
    cannot import ``pc_host``; this function mirrors the upload-relevant parts
    of ``pc_host.protocol.k230_detection.validate_message(strict=True)`` and
    returns a small dict instead of a dataclass.  ``strict`` is accepted for
    call-site parity; unknown top-level keys are not rejected here because the
    builder may add optional metadata.
    """
    def bad(code, path):
        return {"ok": False, "code": code, "path": path}

    if not isinstance(message, dict):
        return bad("V004_FIELD_TYPE", "$")
    if message.get("schema") != SCHEMA_ID:
        return bad("V002_SCHEMA_UNSUPPORTED", "$.schema")
    for key in ("message_id", "device", "model", "capture", "timing_ms",
                "result", "detections", "error"):
        if key not in message:
            return bad("V003_FIELD_MISSING", "$." + key)
    if not isinstance(message.get("message_id"), str) or not message["message_id"]:
        return bad("V004_FIELD_TYPE", "$.message_id")
    if not isinstance(message.get("device"), dict):
        return bad("V004_FIELD_TYPE", "$.device")
    if not isinstance(message.get("model"), dict):
        return bad("V004_FIELD_TYPE", "$.model")
    if not isinstance(message.get("timing_ms"), dict):
        return bad("V004_FIELD_TYPE", "$.timing_ms")
    if not isinstance(message.get("detections"), list):
        return bad("V004_FIELD_TYPE", "$.detections")
    if message.get("error") is not None and not isinstance(message["error"], dict):
        return bad("V004_FIELD_TYPE", "$.error")

    capture = message.get("capture")
    result = message.get("result")
    if not isinstance(capture, dict):
        return bad("V004_FIELD_TYPE", "$.capture")
    if not isinstance(result, dict):
        return bad("V004_FIELD_TYPE", "$.result")
    if result.get("status") not in ("ok", "no_detection"):
        return bad("V013_STATUS_INCONSISTENT", "$.result.status")

    required = ("trigger_source", "trigger_id", "trigger_timestamp",
                "capture_latency_ms", "image_sha256", "image_bytes", "roi")
    for key in required:
        if key not in capture:
            return bad("V003_FIELD_MISSING", "$.capture." + key)

    if capture.get("trigger_source") not in ("gpio", "software"):
        return bad("V005_ENUM_INVALID", "$.capture.trigger_source")
    trigger_id = capture.get("trigger_id")
    if isinstance(trigger_id, bool) or not isinstance(trigger_id, int) or trigger_id < 1:
        return bad("V015_TRIGGER_ID_INVALID", "$.capture.trigger_id")
    if not _strict_timestamp(capture.get("trigger_timestamp")):
        return bad("V007_TIMESTAMP_INVALID", "$.capture.trigger_timestamp")
    latency = capture.get("capture_latency_ms")
    if not _strict_number(latency) or latency < 0 or latency > 60000:
        return bad("V003_FIELD_MISSING", "$.capture.capture_latency_ms")
    sha = capture.get("image_sha256")
    if (not isinstance(sha, str) or len(sha) != 64 or
            any(ch not in "0123456789abcdef" for ch in sha)):
        return bad("V014_IMAGE_HASH_INVALID", "$.capture.image_sha256")
    image_bytes = capture.get("image_bytes")
    if (isinstance(image_bytes, bool) or not isinstance(image_bytes, int) or
            image_bytes < 1):
        return bad("V003_FIELD_MISSING", "$.capture.image_bytes")
    roi = capture.get("roi")
    if (not isinstance(roi, list) or len(roi) != 2 or
            any(isinstance(x, bool) or not isinstance(x, int) or
                x < 1 or x > 4096 for x in roi)):
        return bad("V003_FIELD_MISSING", "$.capture.roi")
    return {"ok": True, "code": None, "path": None}


def is_uploadable(message):
    """Only a complete trigger capture may be uploaded; timeout/error may not.

    This remains the tolerant post-build gate.  ``Uploader.send()`` must also
    call :func:`validate_upload_message` on the raw object, because this
    function intentionally normalizes trigger_id/timestamp/hash/latency and
    would otherwise accept a tampered raw message.
    """
    if not isinstance(message, dict):
        return False
    result = message.get("result") or {}
    capture = message.get("capture") or {}
    if result.get("status") not in ("ok", "no_detection"):
        return False
    trigger_id = _int_or_none(capture.get("trigger_id"))
    if trigger_id is None or trigger_id <= 0:
        return False
    ts = _canonical_timestamp(capture.get("trigger_timestamp"))
    sha = _sha_or_none(capture.get("image_sha256"))
    image_bytes = capture.get("image_bytes")
    latency = _finite_or_none(capture.get("capture_latency_ms"))
    roi = capture.get("roi")
    return not _capture_problem(ts, sha, image_bytes, latency, roi)


def to_line(message):
    line = json.dumps(message)
    if len(line.encode("utf-8")) > MAX_LINE_BYTES:
        raise ValueError("message exceeds MAX_LINE_BYTES")
    return line