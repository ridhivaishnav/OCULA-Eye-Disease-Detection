"""Export models/best.pt to the compact ONNX file used by the web app.

Weights are stored as float16, the precision best.pt already uses, which halves the file size.
Requires: pip install -r requirements-dev.txt
Run: python scripts/export_onnx.py
"""
import shutil
import sys
import tempfile
from pathlib import Path

import numpy as np
import onnx
from onnx import TensorProto, helper, numpy_helper
from ultralytics import YOLO

ROOT = Path(__file__).resolve().parent.parent
SOURCE = ROOT / "models" / "best.pt"
TARGET = ROOT / "models" / "ocula.onnx"


def compress_weights(model: onnx.ModelProto) -> None:
    """Store convolution kernels as float16 and cast them back to float32 when the model loads."""
    graph = model.graph
    kernels = {node.input[1] for node in graph.node if node.op_type == "Conv"}
    casts = []
    for tensor in [t for t in graph.initializer if t.name in kernels]:
        weights = numpy_helper.to_array(tensor)
        graph.initializer.remove(tensor)
        graph.initializer.append(numpy_helper.from_array(weights.astype(np.float16), f"{tensor.name}_fp16"))
        casts.append(helper.make_node("Cast", [f"{tensor.name}_fp16"], [tensor.name], to=TensorProto.FLOAT))
    for node in reversed(casts):
        graph.node.insert(0, node)


def main() -> int:
    with tempfile.TemporaryDirectory() as tmp:
        source = Path(tmp) / "best.pt"
        shutil.copy(SOURCE, source)
        exported = YOLO(str(source)).export(format="onnx", imgsz=640, dynamic=True, simplify=True, opset=17)
        model = onnx.load(exported)
    compress_weights(model)
    onnx.checker.check_model(model)
    onnx.save(model, str(TARGET))
    print(f"Saved {TARGET} ({TARGET.stat().st_size / 1e6:.0f} MB)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
