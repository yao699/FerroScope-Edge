"""Pure geometry/ROI math for the T39 resolution baseline.

No ``machine``/``media`` imports: this module runs on the K230 and on CPython,
so the formulas can be unit-tested on the host before touching the camera.

All lengths are millimetres unless the name says ``px``.  A "target" is a
physical object of known width (ruler span, checkerboard span, printed bar).
The same target must be perpendicular to the optical axis and in focus.
"""


DEFAULT_MODES = ("800x480", "1280x720", "1920x1080")
DEFAULT_MODEL_INPUTS = (320, 416, 512)


def parse_mode(text):
    """Parse ``"1280x720"`` into ``(1280, 720)`` and validate the shape."""
    if not isinstance(text, str):
        raise ValueError("mode must be a string like 800x480")
    parts = text.strip().lower().split("x")
    if len(parts) != 2:
        raise ValueError("mode must look like WIDTHxHEIGHT, got %r" % (text,))
    try:
        width = int(parts[0])
        height = int(parts[1])
    except ValueError:
        raise ValueError("mode must contain integers, got %r" % (text,))
    if width <= 0 or height <= 0:
        raise ValueError("mode dimensions must be positive")
    if width > 4096 or height > 4096:
        raise ValueError("mode dimensions are unreasonably large")
    return width, height


def parse_mode_list(text, default=DEFAULT_MODES):
    if text is None or text == "":
        return list(default)
    modes = []
    for item in text.replace(";", ",").split(","):
        item = item.strip()
        if not item:
            continue
        mode = parse_mode(item)
        if mode not in modes:
            modes.append(mode)
    if not modes:
        raise ValueError("no valid modes in %r" % (text,))
    return modes


def parse_int_list(text, default=DEFAULT_MODEL_INPUTS):
    if text is None or text == "":
        return list(default)
    values = []
    for item in text.replace(";", ",").split(","):
        item = item.strip()
        if not item:
            continue
        value = int(item)
        if value <= 0:
            raise ValueError("model input must be positive")
        if value not in values:
            values.append(value)
    if not values:
        raise ValueError("no model inputs in %r" % (text,))
    return values


def parse_target_pixels(text):
    """Parse ``800x480=400,1280x720=640`` into ``{(w,h): px}``.

    A bare integer is accepted for a single-mode run and applied to every mode
    only when the caller explicitly passes it as the global value.
    """
    result = {}
    if text is None or text == "":
        return result
    for item in text.replace(";", ",").split(","):
        item = item.strip()
        if not item:
            continue
        if "=" not in item:
            raise ValueError("target pixels must be MODE=PIXELS, got %r" % (item,))
        mode_text, value_text = item.split("=", 1)
        mode = parse_mode(mode_text)
        value = float(value_text)
        if value <= 0:
            raise ValueError("target pixel span must be positive")
        result[mode] = value
    return result


def centered_roi(image_width, image_height, roi_width, roi_height):
    """Return ``(x, y, w, h)`` for a centred ROI, checking it fits."""
    image_width = int(image_width)
    image_height = int(image_height)
    roi_width = int(roi_width)
    roi_height = int(roi_height)
    if roi_width <= 0 or roi_height <= 0:
        raise ValueError("ROI dimensions must be positive")
    if roi_width > image_width or roi_height > image_height:
        raise ValueError("ROI %dx%d exceeds image %dx%d" % (
            roi_width, roi_height, image_width, image_height))
    x = (image_width - roi_width) // 2
    y = (image_height - roi_height) // 2
    return x, y, roi_width, roi_height


def px_per_mm(target_pixels, target_mm):
    """Pixels per millimetre at the target plane."""
    target_pixels = float(target_pixels)
    target_mm = float(target_mm)
    if target_pixels <= 0 or target_mm <= 0:
        raise ValueError("target_pixels and target_mm must be positive")
    return target_pixels / target_mm


def fov_mm(image_width_px, scale_px_per_mm):
    """Horizontal field of view in millimetres at the target plane."""
    if image_width_px <= 0 or scale_px_per_mm <= 0:
        raise ValueError("image width and scale must be positive")
    return float(image_width_px) / float(scale_px_per_mm)


def fov_deg(fov_mm_value, distance_mm):
    """Horizontal FOV angle from the plane width and camera-to-plane distance."""
    if fov_mm_value <= 0 or distance_mm <= 0:
        raise ValueError("fov and distance must be positive")
    import math
    return 2.0 * math.degrees(math.atan((float(fov_mm_value) / 2.0) / float(distance_mm)))


def resized_px_per_mm(scale_px_per_mm, source_width_px, model_input_px):
    """Effective px/mm after resizing the full frame to the model input width."""
    if source_width_px <= 0 or model_input_px <= 0:
        raise ValueError("widths must be positive")
    return float(scale_px_per_mm) * float(model_input_px) / float(source_width_px)


def roi_resized_px_per_mm(scale_px_per_mm, roi_width_px, model_input_px):
    """Effective px/mm after cropping a ROI and resizing it to the input width."""
    if roi_width_px <= 0 or model_input_px <= 0:
        raise ValueError("widths must be positive")
    return float(scale_px_per_mm) * float(model_input_px) / float(roi_width_px)


def defect_pixels(defect_mm, scale_px_per_mm, source_width_px, model_input_px):
    """Defect size in model-input pixels for a defect of ``defect_mm``."""
    if defect_mm <= 0:
        raise ValueError("defect size must be positive")
    return float(defect_mm) * resized_px_per_mm(
        scale_px_per_mm, source_width_px, model_input_px)


def density_gain(image_width_px, roi_width_px):
    """Factor by which a centred ROI crop increases input pixel density."""
    if image_width_px <= 0 or roi_width_px <= 0:
        raise ValueError("widths must be positive")
    if roi_width_px > image_width_px:
        raise ValueError("ROI cannot be wider than the image")
    return float(image_width_px) / float(roi_width_px)


def model_input_table(scale_px_per_mm, image_width_px, roi_width_px,
                      model_inputs=DEFAULT_MODEL_INPUTS):
    """Rows comparing full-frame resize and ROI crop at each model input."""
    rows = []
    for size in model_inputs:
        full = resized_px_per_mm(scale_px_per_mm, image_width_px, size)
        roi = roi_resized_px_per_mm(scale_px_per_mm, roi_width_px, size)
        rows.append({
            "model_input": int(size),
            "full_px_per_mm": round(full, 4),
            "roi_px_per_mm": round(roi, 4),
            "roi_gain": round(roi / full, 4),
        })
    return rows


def geometry_for_mode(mode, target_pixels, target_mm, roi_width, roi_height,
                      distance_mm=None, model_inputs=DEFAULT_MODEL_INPUTS):
    """Build one mode's geometry record from measured target pixels."""
    width, height = parse_mode(mode)
    scale = px_per_mm(target_pixels, target_mm)
    fov = fov_mm(width, scale)
    x, y, rw, rh = centered_roi(width, height, roi_width, roi_height)
    record = {
        "mode": "%dx%d" % (width, height),
        "image_width": width,
        "image_height": height,
        "target_pixels": float(target_pixels),
        "target_mm": float(target_mm),
        "px_per_mm": round(scale, 6),
        "fov_mm": round(fov, 4),
        "roi": {"x": x, "y": y, "width": rw, "height": rh},
        "roi_px_per_mm": round(px_per_mm_from_roi(scale, rw), 6),
        "density_gain": round(density_gain(width, rw), 6),
        "model_table": model_input_table(scale, width, rw, model_inputs),
    }
    if distance_mm is not None:
        record["distance_mm"] = float(distance_mm)
        record["fov_deg"] = round(fov_deg(fov, distance_mm), 4)
    return record


def px_per_mm_from_roi(scale_px_per_mm, roi_width_px):
    """Alias used by geometry_for_mode for readability."""
    if roi_width_px <= 0:
        raise ValueError("ROI width must be positive")
    return float(scale_px_per_mm)


def recommendation(measurements, model_inputs=DEFAULT_MODEL_INPUTS,
                   min_fps=15.0, min_input_px_per_mm=1.0):
    """Recommend a capture mode from measured rows.

    This is deliberately conservative: only rows with measured FPS and memory
    are considered; a row with no real measurement is ignored.  The caller must
    still document lens/lighting/defect-size limits.
    """
    usable = []
    for row in measurements:
        if row.get("measured") is not True:
            continue
        fps = row.get("fps_30")
        if fps is None or fps < min_fps:
            continue
        width = row.get("image_width")
        scale = row.get("px_per_mm")
        if not width or scale is None:
            continue
        if resized_px_per_mm(scale, width, max(model_inputs)) < min_input_px_per_mm:
            continue
        usable.append(row)
    if not usable:
        return {"mode": None, "reason": "no mode meets measured FPS and pixel-density floor"}
    # Prefer the smallest pixel count that still meets the floor: lower USB/SD
    # bandwidth and memory, same effective model resolution.
    best = min(usable, key=lambda r: r["image_width"] * r["image_height"])
    return {
        "mode": best.get("mode"),
        "reason": "smallest measured mode meeting FPS and input-density floor",
        "fps_30": best.get("fps_30"),
        "px_per_mm": best.get("px_per_mm"),
    }