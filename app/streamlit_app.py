import sys
if hasattr(sys.stdout, "reconfigure"):
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
import streamlit as st
from ultralytics import YOLO
from PIL import Image, ImageOps
import numpy as np
from collections import Counter
from pathlib import Path

# -----------------------------
# CONFIG
# -----------------------------
st.set_page_config(
    page_title="Eye Disease Detection",
    page_icon="👁️",
    layout="wide",
)

CLASS_LABEL_MAP = {
    0: "Cataract",
    1: "Conjunctivitis",
    2: "Eyelid issue",
    3: "Normal",
    4: "Uveitis",
}

ROOT_DIR = Path(__file__).resolve().parent.parent

# -----------------------------
# LOAD MODEL (cached)
# -----------------------------
@st.cache_resource
def load_model():
    model_path = ROOT_DIR / "models" / "best.pt"
    if not model_path.exists():
        model_path = Path("models/best.pt")
    model = YOLO(str(model_path))
    return model

model = load_model()

# -----------------------------
# SIDEBAR
# -----------------------------
st.sidebar.title("👁️ Controls")
conf_thres = st.sidebar.slider("Confidence Threshold", min_value=0.05, max_value=0.95, value=0.25, step=0.05)

test_dir = ROOT_DIR / "data" / "Dataset_original" / "Testing"
if not test_dir.exists():
    test_dir = ROOT_DIR / "assets" / "samples"
sample_files = []
if test_dir.exists():
    sample_files = sorted([p.name for p in test_dir.iterdir() if p.suffix.lower() in [".jpg", ".jpeg", ".png"]])

sample_choice = "None"
if sample_files:
    sample_choice = st.sidebar.selectbox("Or choose a sample test image", ["None"] + sample_files)

st.sidebar.markdown("---")
st.sidebar.markdown(
    "### Detectable Classes\n"
    "- **Cataract**\n"
    "- **Conjunctivitis**\n"
    "- **Eyelid issue**\n"
    "- **Normal**\n"
    "- **Uveitis**"
)

st.sidebar.markdown("---")
st.sidebar.markdown(
    "**Project Developed By:**\n"
    "- Vidhi Vaishnav\n"
    "- Riddhi Vaishnav\n"
    "- Diya Vaghela"
)

# -----------------------------
# UI
# -----------------------------
st.title("👁️ Eye Disease Detection System")
st.write("Upload an eye image or select a sample image from the sidebar to detect eye conditions using the trained YOLO model.")

uploaded_file = st.file_uploader(
    "Upload an eye image (JPG/PNG)", 
    type=["jpg", "jpeg", "png"]
)

# -----------------------------
# HELPERS
# -----------------------------
def run_inference(image: Image.Image, conf: float = 0.25):
    """Run YOLO inference on a PIL image directly to preserve correct RGB color space."""
    image = ImageOps.exif_transpose(image).convert("RGB")
    results = model(image, conf=conf, imgsz=640)
    return results[0]

def get_detections_summary(result):
    """Return a summary (counts + list) of detections sorted by confidence."""
    detections = []
    if result.boxes is None or len(result.boxes) == 0:
        return [], Counter()

    for box in result.boxes:
        cls_id = int(box.cls[0].item())
        conf = float(box.conf[0].item())
        if hasattr(result, "names") and result.names is not None:
            cls_name = result.names.get(cls_id, CLASS_LABEL_MAP.get(cls_id, str(cls_id)))
        else:
            cls_name = CLASS_LABEL_MAP.get(cls_id, str(cls_id))

        detections.append((cls_name, conf))

    # Sort by confidence descending so highest confidence detection is first
    detections.sort(key=lambda d: d[1], reverse=True)
    counts = Counter([d[0] for d in detections])
    return detections, counts

# -----------------------------
# MAIN LOGIC
# -----------------------------
image = None
image_source = None

if uploaded_file is not None:
    image = Image.open(uploaded_file).convert("RGB")
    image_source = "Uploaded Image"
elif sample_choice != "None" and test_dir.exists():
    sample_path = test_dir / sample_choice
    if sample_path.exists():
        image = Image.open(sample_path).convert("RGB")
        image_source = f"Sample: {sample_choice}"

if image is not None:
    col1, col2 = st.columns(2)
    with col1:
        st.subheader(f"Input ({image_source})")
        st.image(image, width="stretch")

    with st.spinner("Running detection..."):
        result = run_inference(image, conf=conf_thres)
        detections, counts = get_detections_summary(result)
        annotated = result.plot()
        annotated = annotated[:, :, ::-1]

    with col2:
        st.subheader("Detection Result")
        st.image(annotated, caption="YOLO Model Detections", width="stretch")

    st.markdown("---")
    res_col1, res_col2 = st.columns([1, 1])

    with res_col1:
        st.subheader("📊 Summary")
        if len(detections) == 0:
            st.warning("No disease detected with the current confidence threshold.")
        else:
            st.success(f"Found {len(detections)} detection region(s):")
            for cls_name, cnt in counts.items():
                st.write(f"- **{cls_name}**: {cnt} region(s)")

    with res_col2:
        if len(detections) > 0:
            st.subheader("🔍 Details")
            for i, (cls_name, conf) in enumerate(detections, start=1):
                st.write(f"{i}. **{cls_name}** — Confidence: `{conf:.2%}`")
else:
    st.info("👆 Please upload an eye image or select a sample image from the sidebar to start detection.")
