"""Lightweight YOLOv8 inference with ONNX Runtime (no PyTorch needed at serving time).

Pre- and post-processing mirror the Ultralytics predictor, so results match models/best.pt.
Regenerate the model file with scripts/export_onnx.py.
"""
import os
from pathlib import Path
from typing import Any, Dict, List

import cv2
import numpy as np
import onnxruntime as ort
from PIL import Image

STRIDE = 32
PAD_VALUE = 114


class OnnxDetector:
    def __init__(self, model_path: Path, imgsz: int = 640):
        options = ort.SessionOptions()
        options.intra_op_num_threads = int(os.environ.get("OCULA_THREADS", "0"))
        self.session = ort.InferenceSession(str(model_path), options, providers=["CPUExecutionProvider"])
        self.input_name = self.session.get_inputs()[0].name
        self.imgsz = imgsz

    def predict(self, image: Image.Image, conf: float = 0.25, iou: float = 0.7) -> List[Dict[str, Any]]:
        """Return detections as {class_id, confidence, box}, highest confidence first."""
        rgb = np.asarray(image.convert("RGB"))
        height, width = rgb.shape[:2]

        # Letterbox: fit inside imgsz, then pad to the nearest multiple of the stride
        ratio = min(self.imgsz / height, self.imgsz / width)
        new_w, new_h = max(1, round(width * ratio)), max(1, round(height * ratio))
        pad_w, pad_h = ((self.imgsz - new_w) % STRIDE) / 2, ((self.imgsz - new_h) % STRIDE) / 2
        resized = rgb
        if (width, height) != (new_w, new_h):
            resized = cv2.resize(rgb, (new_w, new_h), interpolation=cv2.INTER_LINEAR)
        left, right = round(pad_w - 0.1), round(pad_w + 0.1)
        top, bottom = round(pad_h - 0.1), round(pad_h + 0.1)
        padded = cv2.copyMakeBorder(resized, top, bottom, left, right, cv2.BORDER_CONSTANT, value=(PAD_VALUE,) * 3)
        tensor = np.ascontiguousarray(padded.transpose(2, 0, 1)[None], dtype=np.float32) / 255.0

        output = self.session.run(None, {self.input_name: tensor})[0][0].T  # rows of cx, cy, w, h, class scores
        class_ids = output[:, 4:].argmax(axis=1)
        scores = output[:, 4:].max(axis=1)
        keep = scores > conf
        boxes, scores, class_ids = output[keep, :4], scores[keep], class_ids[keep]

        corners = np.concatenate([boxes[:, :2] - boxes[:, 2:] / 2, boxes[:, :2] + boxes[:, 2:] / 2], axis=1)
        detections = []
        for i in _nms(corners, scores, iou):
            x1, y1, x2, y2 = (corners[i] - [left, top, left, top]) / ratio
            detections.append({
                "class_id": int(class_ids[i]),
                "confidence": float(scores[i]),
                "box": [
                    float(np.clip(x1, 0, width)), float(np.clip(y1, 0, height)),
                    float(np.clip(x2, 0, width)), float(np.clip(y2, 0, height)),
                ],
            })
        return detections


def _nms(boxes: np.ndarray, scores: np.ndarray, iou_threshold: float) -> List[int]:
    """Class-agnostic non-maximum suppression."""
    order = scores.argsort()[::-1]
    areas = (boxes[:, 2] - boxes[:, 0]) * (boxes[:, 3] - boxes[:, 1])
    kept = []
    while order.size:
        best, rest = order[0], order[1:]
        kept.append(int(best))
        top_left = np.maximum(boxes[best, :2], boxes[rest, :2])
        bottom_right = np.minimum(boxes[best, 2:], boxes[rest, 2:])
        inter = np.clip(bottom_right - top_left, 0, None).prod(axis=1)
        order = rest[inter / (areas[best] + areas[rest] - inter + 1e-9) <= iou_threshold]
    return kept
