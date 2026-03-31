"""
Resource detection engine.

Two strategies:
  1. Template matching (OpenCV TM_CCOEFF_NORMED) with NMS deduplication.
  2. HSV color-range blob detection as a fallback.

Detection results are window-relative (x, y) coordinates pointing to the
center of each detected resource node.
"""
from __future__ import annotations

import logging
import os
from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

import cv2
import numpy as np

logger = logging.getLogger(__name__)

# Type aliases
TemplatePair = Tuple[np.ndarray, Optional[np.ndarray]]  # (bgr_image, mask_or_None)
TemplateMap = Dict[str, List[TemplatePair]]


@dataclass
class Detection:
    label: str
    x: int               # Center X, window-relative pixels
    y: int               # Center Y, window-relative pixels
    confidence: float    # 0.0–1.0; color detections use 1.0
    method: str          # "template" or "color"


# ---------------------------------------------------------------------------
# Template loading
# ---------------------------------------------------------------------------

def load_templates(template_dir: str) -> TemplateMap:
    """
    Walk *template_dir* recursively and load every PNG file.

    The **immediate parent directory name** of each PNG is used as the
    resource label (e.g. ``templates/ores/iron/iron_01.png`` → label "iron").

    PNGs with an alpha channel have their alpha extracted as a match mask,
    which lets OpenCV ignore transparent background pixels during matching.

    Returns a dict: label → list of (bgr_array, mask_or_None) tuples.
    """
    templates: TemplateMap = {}

    if not os.path.isdir(template_dir):
        logger.warning("Template directory not found: %s", template_dir)
        return templates

    for root, _dirs, files in os.walk(template_dir):
        for fname in files:
            if not fname.lower().endswith(".png"):
                continue
            fpath = os.path.join(root, fname)
            label = os.path.basename(root)  # parent folder = resource name

            img = cv2.imread(fpath, cv2.IMREAD_UNCHANGED)
            if img is None:
                logger.warning("Could not load template: %s", fpath)
                continue

            if img.ndim == 3 and img.shape[2] == 4:
                bgr = img[:, :, :3]
                mask = img[:, :, 3]
            else:
                bgr = img if img.ndim == 3 else cv2.cvtColor(img, cv2.COLOR_GRAY2BGR)
                mask = None

            templates.setdefault(label, []).append((bgr, mask))
            logger.debug("Loaded template '%s' from %s", label, fpath)

    if templates:
        logger.info(
            "Loaded templates for %d resource type(s): %s",
            len(templates),
            ", ".join(sorted(templates)),
        )
    else:
        logger.info("No template images found in %s", template_dir)

    return templates


# ---------------------------------------------------------------------------
# Template matching
# ---------------------------------------------------------------------------

def match_templates(
    frame: np.ndarray,
    templates: TemplateMap,
    confidence_threshold: float,
    nms_overlap_threshold: float = 0.3,
) -> List[Detection]:
    """
    Slide each template over *frame* and collect all positions whose
    normalised cross-correlation score ≥ *confidence_threshold*.

    Overlapping detections for the same resource node are collapsed by
    Non-Maximum Suppression (NMS).

    Returns a list of Detection objects sorted by confidence descending.
    """
    raw_boxes: List[Tuple[int, int, int, int]] = []
    raw_scores: List[float] = []
    raw_labels: List[str] = []

    for label, pairs in templates.items():
        for bgr_tmpl, mask in pairs:
            th, tw = bgr_tmpl.shape[:2]

            if frame.shape[0] < th or frame.shape[1] < tw:
                continue

            result = cv2.matchTemplate(frame, bgr_tmpl, cv2.TM_CCOEFF_NORMED, mask=mask)
            locs = np.where(result >= confidence_threshold)

            for py, px in zip(*locs):
                score = float(result[py, px])
                raw_boxes.append((int(px), int(py), int(px + tw), int(py + th)))
                raw_scores.append(score)
                raw_labels.append(label)

    if not raw_boxes:
        return []

    kept_indices = _nms(raw_boxes, raw_scores, nms_overlap_threshold)

    detections: List[Detection] = []
    for idx in kept_indices:
        x1, y1, x2, y2 = raw_boxes[idx]
        cx = (x1 + x2) // 2
        cy = (y1 + y2) // 2
        detections.append(
            Detection(
                label=raw_labels[idx],
                x=cx,
                y=cy,
                confidence=raw_scores[idx],
                method="template",
            )
        )

    detections.sort(key=lambda d: d.confidence, reverse=True)
    logger.debug("Template matching found %d detection(s)", len(detections))
    return detections


# ---------------------------------------------------------------------------
# Color-range detection
# ---------------------------------------------------------------------------

def detect_by_color(
    frame: np.ndarray,
    color_ranges: dict,  # Dict[str, ColorRange]
    min_blob_area: int = 200,
) -> List[Detection]:
    """
    Detect resources by finding blobs that match HSV color ranges.

    Each matching contour with area ≥ *min_blob_area* pixels becomes one
    Detection whose position is the contour's centroid.
    """
    hsv = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV)
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5))
    detections: List[Detection] = []

    for color_range in color_ranges.values():
        lower = np.array(color_range.hsv_lower, dtype=np.uint8)
        upper = np.array(color_range.hsv_upper, dtype=np.uint8)

        mask = cv2.inRange(hsv, lower, upper)
        mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, kernel)
        mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, kernel)

        contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)

        for contour in contours:
            area = cv2.contourArea(contour)
            if area < min_blob_area:
                continue

            moments = cv2.moments(contour)
            if moments["m00"] == 0:
                continue

            cx = int(moments["m10"] / moments["m00"])
            cy = int(moments["m01"] / moments["m00"])

            detections.append(
                Detection(
                    label=color_range.name,
                    x=cx,
                    y=cy,
                    confidence=1.0,
                    method="color",
                )
            )

    logger.debug("Color detection found %d detection(s)", len(detections))
    return detections


# ---------------------------------------------------------------------------
# Non-Maximum Suppression
# ---------------------------------------------------------------------------

def _nms(
    boxes: List[Tuple[int, int, int, int]],
    scores: List[float],
    overlap_threshold: float,
) -> List[int]:
    """
    Standard IoU-based Non-Maximum Suppression.

    Args:
        boxes:             List of (x1, y1, x2, y2).
        scores:            Corresponding confidence scores.
        overlap_threshold: IoU above this → suppress the lower-scored box.

    Returns:
        Indices of boxes that survive suppression.
    """
    if not boxes:
        return []

    x1 = np.array([b[0] for b in boxes], dtype=np.float32)
    y1 = np.array([b[1] for b in boxes], dtype=np.float32)
    x2 = np.array([b[2] for b in boxes], dtype=np.float32)
    y2 = np.array([b[3] for b in boxes], dtype=np.float32)
    areas = (x2 - x1) * (y2 - y1)

    order = np.argsort(scores)[::-1]
    kept: List[int] = []

    while order.size > 0:
        i = order[0]
        kept.append(int(i))

        inter_x1 = np.maximum(x1[i], x1[order[1:]])
        inter_y1 = np.maximum(y1[i], y1[order[1:]])
        inter_x2 = np.minimum(x2[i], x2[order[1:]])
        inter_y2 = np.minimum(y2[i], y2[order[1:]])

        inter_w = np.maximum(0.0, inter_x2 - inter_x1)
        inter_h = np.maximum(0.0, inter_y2 - inter_y1)
        intersection = inter_w * inter_h

        union = areas[i] + areas[order[1:]] - intersection
        iou = np.where(union > 0, intersection / union, 0.0)

        remaining = np.where(iou <= overlap_threshold)[0]
        order = order[remaining + 1]

    return kept


# ---------------------------------------------------------------------------
# Orchestrator
# ---------------------------------------------------------------------------

def run_detection(
    frame: np.ndarray,
    templates: TemplateMap,
    config,  # DetectionConfig
) -> List[Detection]:
    """
    Run detection according to *config.method*:

    - ``template_only``  — template matching only
    - ``color_only``     — HSV color detection only
    - ``template_first`` — template matching first; if no results and
                           color_fallback is True, run color detection

    Returns a sorted list of Detection objects (highest confidence first).
    """
    if config.method == "template_only":
        return match_templates(frame, templates, config.template_confidence)

    if config.method == "color_only":
        return detect_by_color(frame, config.color_ranges)

    # template_first (default)
    detections = match_templates(frame, templates, config.template_confidence)
    if not detections and config.color_fallback:
        logger.debug("No template matches — trying color fallback")
        detections = detect_by_color(frame, config.color_ranges)

    return detections
