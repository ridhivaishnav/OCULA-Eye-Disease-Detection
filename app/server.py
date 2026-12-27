import os
import sys
import io
import time
import base64
import json
import threading
import datetime
import hashlib
import hmac
import logging
import secrets
from xml.sax.saxutils import escape
from pathlib import Path
from typing import Optional, List, Dict, Any
from fastapi import Depends, FastAPI, HTTPException, Query, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import HTMLResponse, FileResponse, JSONResponse, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
import uvicorn
import numpy as np
import cv2
from PIL import Image, ImageDraw, ImageFont, ImageOps

# ReportLab for crisp, 1-page PDF Screening Report generation
from reportlab.lib.pagesizes import letter
from reportlab.lib import colors
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Image as RLImage, Table, TableStyle, HRFlowable
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import inch

# Ensure project root is on sys.path whether run as `python app/server.py` or `uvicorn app.server:app`
BASE_DIR = Path(__file__).resolve().parent
ROOT_DIR = BASE_DIR.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

# Import our SQLite database module
from app.db import (
    init_db,
    save_scan_record,
    get_admin_dashboard_stats,
    get_scans_history,
    delete_scan_record,
    verify_admin,
    get_password_hash,
    ADMIN_USERNAME,
    IS_VERCEL,
    vercel_token
)

# Import selective image quality assessment and enhancement module
from app.image_enhancer import classify_and_preprocess_image, enhance_image_selectively

# -------------------------------------------------------------
# Base Directories & Model Setup
# -------------------------------------------------------------
MODEL_PATH = ROOT_DIR / "models" / "ocula.onnx"
TESTING_DIR = ROOT_DIR / "data" / "Dataset_original" / "Testing"
SAMPLES_DIR = ROOT_DIR / "assets" / "samples"
HTML_FILE = BASE_DIR / "templates" / "index.html"
ADMIN_HTML_FILE = BASE_DIR / "templates" / "admin.html"

logger = logging.getLogger("uvicorn.error")

# -------------------------------------------------------------
# Limits & Deployment Settings
# -------------------------------------------------------------
MAX_BODY_BYTES = int(os.environ.get("OCULA_MAX_BODY_MB", "15")) * 1024 * 1024
MAX_IMAGE_PIXELS = 50_000_000
MAX_IMAGE_SIDE = 2048  # larger photos are scaled down; the model itself works at 640 px
REQUESTS_PER_MINUTE = int(os.environ.get("OCULA_REQUESTS_PER_MINUTE", "30"))
# File names and thumbnails can identify people, so hosted deployments do not keep them
STORE_UPLOAD_DETAILS = os.environ.get("OCULA_STORE_UPLOAD_DETAILS", "0" if IS_VERCEL else "1") == "1"
ALLOWED_ORIGINS = [o.strip() for o in os.environ.get("OCULA_ALLOWED_ORIGINS", "").split(",") if o.strip()]

# Initialize SQLite database on startup
init_db()


CLASS_LABEL_MAP = {
    0: "Cataract",
    1: "Conjunctivitis",
    2: "Eyelid",
    3: "Normal",
    4: "Uveitis",
}

# Rich clinical remedies and guidelines for each of the 5 diseases
REMEDIES = {
    "Cataract": {
        "summary": "Lens clouding observed. Central pupillary opacity and light scattering.",
        "actions": [
            "Consult an ophthalmologist for comprehensive slit-lamp examination.",
            "Avoid night driving and high-glare environments until evaluated by a specialist.",
            "Surgical intraocular lens (IOL) replacement may be indicated if vision is impaired."
        ]
    },
    "Conjunctivitis": {
        "summary": "Hyperemia of conjunctival vessels, inflammatory scleral erythema.",
        "actions": [
            "Rinse gently with sterile saline solution; strictly avoid rubbing the eyes.",
            "Practice rigorous hand hygiene to prevent viral/bacterial cross-contamination.",
            "Consult an eye specialist for targeted topical antibiotic, antiviral, or antihistamine drops."
        ]
    },
    "Eyelid": {
        "summary": "Blepharitic inflammation, margin irregularity, or periocular lesion detected.",
        "actions": [
            "Apply warm, moist compresses to closed eyelids for 5 to 10 minutes, 2 to 4 times daily.",
            "Practice gentle eyelid scrubs using diluted baby shampoo or commercial hypochlorous acid cleanser.",
            "Avoid eye cosmetics, contact lens wear, and rubbing eyelids during active inflammation.",
            "Consult an eye specialist for targeted antibiotic, antiparasitic, or anti-inflammatory management."
        ]
    },
    "Eyelid Disorders": {
        "summary": "Blepharitic inflammation, margin irregularity, or periocular lesion detected.",
        "actions": [
            "Maintain eyelid hygiene with warm compresses twice daily for 5-10 minutes.",
            "Discontinue contact lens and periocular cosmetic use until fully evaluated.",
            "Seek clinical consultation if swelling, purulent discharge, or tenderness escalates."
        ]
    },
    "Normal": {
        "summary": "Clear cornea, sharp pupillary aperture, healthy scleral vasculature.",
        "actions": [
            "No acute pathological signs detected in periocular or anterior ocular fields.",
            "Maintain regular annual preventative ophthalmologic screenings.",
            "Protect eyes with 100% UV-blocking eyewear in bright outdoor conditions."
        ]
    },
    "Uveitis": {
        "summary": "Deep ciliary flush and suspected anterior chamber intraocular inflammation.",
        "actions": [
            "Urgently schedule an ophthalmological evaluation (within 24 hours).",
            "Internal intraocular inflammation typically requires prescription corticosteroids to avoid complications.",
            "Wear tinted sunglasses to alleviate photophobia and avoid intense direct lighting."
        ]
    }
}

# Alias mappings for consistent lookup
REMEDIES["Eyelid"] = REMEDIES["Eyelid Disorders"]
REMEDIES["eyelid"] = REMEDIES["Eyelid Disorders"]
REMEDIES["Eyelid issue"] = REMEDIES["Eyelid Disorders"]
REMEDIES["cataract"] = REMEDIES["Cataract"]
REMEDIES["conjunctivitis"] = REMEDIES["Conjunctivitis"]
REMEDIES["uveitis"] = REMEDIES["Uveitis"]
REMEDIES["normal"] = REMEDIES["Normal"]

INCONCLUSIVE_REMEDY = {
    "summary": "Your uploaded eye image is unclear, and we could not generate a reliable screening result. Please upload a clearer eye photograph with proper lighting and focus.",
    "actions": [
        "Please ensure the eye photograph is in sharp focus, well-centered, and taken in clear lighting.",
        "Avoid low-light smartphone selfies, motion blur, or steep off-angle perspectives.",
        "Ensure the eyelid is open so the iris, pupil, and sclera are clearly visible."
    ]
}

NON_OCULAR_REMEDY = {
    "summary": "Non-Ocular Image: Please upload a genuine photograph of a human eye.",
    "actions": [
        "Avoid uploading software screenshots, documents, text files, or non-eye images.",
        "Ensure the eye is centered with adequate illumination directly on the iris and sclera.",
        "Capture natural macro photography showing the cornea, pupil, and conjunctiva."
    ]
}

# -------------------------------------------------------------
# Image Validation Helpers
# -------------------------------------------------------------
def is_valid_ocular_image(pil_img: Image.Image) -> tuple[bool, str]:
    """Validate whether the uploaded image is a plausible ocular photograph."""
    arr = np.array(pil_img.convert("RGB"), dtype=np.float32)
    h, w, _ = arr.shape
    total_pixels = float(h * w)

    r, g, b = arr[:, :, 0], arr[:, :, 1], arr[:, :, 2]

    pure_white_pct = np.sum((r > 248) & (g > 248) & (b > 248)) / total_pixels
    if pure_white_pct > 0.40:
        return False, "Excessive digital white canvas detected (likely diagram or document)"

    std_r = np.std(r)
    std_g = np.std(g)
    std_b = np.std(b)
    if std_r < 12 and std_g < 12 and std_b < 12:
        return False, "Low color variance (solid color or synthetic graphic)"

    hsv = cv2.cvtColor(np.array(pil_img.convert("RGB")), cv2.COLOR_RGB2HSV)
    v_chan = hsv[:, :, 2]
    if np.mean(v_chan) < 15:
        return False, "Image is pitch black or severely underexposed"

    return True, "Valid ocular photograph"


def is_suitable_clinical_image(pil_img: Image.Image, filename: str = "", is_sample: bool = False) -> tuple[bool, str]:
    """Assess quality and blurriness of ocular images."""
    if is_sample:
        return True, "Valid sample image"

    arr = np.array(pil_img.convert("L"))
    laplacian_var = cv2.Laplacian(arr, cv2.CV_64F).var()

    if laplacian_var < 15.0:
        return False, f"Image is too blurry for reliable clinical analysis (blur index: {laplacian_var:.1f})"

    return True, "Suitable quality"


def create_thumbnail_b64(pil_img: Image.Image, max_size=(120, 120)) -> str:
    """Generate lightweight base64 thumbnail for audit records."""
    if not STORE_UPLOAD_DETAILS:
        return ""
    try:
        thumb = pil_img.copy()
        thumb.thumbnail(max_size, Image.Resampling.LANCZOS)
        buf = io.BytesIO()
        thumb.save(buf, format="JPEG", quality=75)
        return f"data:image/jpeg;base64,{base64.b64encode(buf.getvalue()).decode('utf-8')}"
    except Exception:
        return ""


# -------------------------------------------------------------
# YOLO Model Lazy Loading
# -------------------------------------------------------------
model = None
model_lock = threading.Lock()
inference_lock = threading.Lock()  # one inference at a time keeps memory use bounded

def get_model():
    global model
    if model is None:
        with model_lock:
            if model is None:
                try:
                    from app.detector import OnnxDetector
                    model = OnnxDetector(MODEL_PATH)
                    logger.info("[OCULA] Detection model loaded")
                except Exception:
                    logger.exception("[OCULA] Failed to load the model from %s", MODEL_PATH)
    return model

# Load the model in the background so the page is available immediately
threading.Thread(target=get_model, daemon=True).start()


def run_inference(image: Image.Image) -> Optional[List[Dict[str, Any]]]:
    """Return detections, or None if the model is unavailable."""
    detector = get_model()
    if detector is None:
        return None
    with inference_lock:
        return detector.predict(image, conf=0.25)


def get_remedy(disease_name: str) -> Dict[str, Any]:
    return REMEDIES.get(disease_name, REMEDIES.get("Normal"))


# -------------------------------------------------------------
# Image Annotation Function
# -------------------------------------------------------------
def annotate_image_yolo(pil_img: Image.Image, top_detection: Optional[Dict[str, Any]] = None) -> str:
    """Draw a clean, precise bounding box and confidence label for the single top detected condition."""
    img = pil_img.convert("RGB").copy()
    w, h = img.size

    if top_detection and "box" in top_detection:
        draw = ImageDraw.Draw(img)
        palette = {
            0: (0, 242, 254),    # Cataract: Cyan
            1: (255, 107, 107),  # Conjunctivitis: Soft Red/Pink
            2: (255, 179, 71),   # Eyelid Disorders: Amber Orange
            3: (78, 205, 196),   # Normal: Mint Turquoise
            4: (160, 102, 255),  # Uveitis: Purple Violet
        }

        try:
            font = ImageFont.load_default()
        except Exception:
            font = None

        cls_id = int(top_detection.get("class_id", 0))
        conf = float(top_detection.get("confidence", 0.0))
        c_name = top_detection.get("class_name", CLASS_LABEL_MAP.get(cls_id, f"Class {cls_id}"))
        coords = top_detection["box"]

        color = palette.get(cls_id, (0, 242, 254))
        x1, y1, x2, y2 = coords

        x1 = max(0, min(w - 1, x1))
        y1 = max(0, min(h - 1, y1))
        x2 = max(0, min(w - 1, x2))
        y2 = max(0, min(h - 1, y2))

        line_w = max(2, int(min(w, h) * 0.005))
        for i in range(line_w):
            draw.rectangle([x1 - i, y1 - i, x2 + i, y2 + i], outline=color)

        label = f"{c_name} {conf:.1%}"

        bbox = font.getbbox(label) if hasattr(font, "getbbox") else (0, 0, len(label) * 7, 14)
        text_w = bbox[2] - bbox[0] + 14
        text_h = bbox[3] - bbox[1] + 8

        banner_y1 = max(0, y1 - text_h)
        banner_y2 = y1 if y1 >= text_h else text_h

        draw.rectangle([x1, banner_y1, x1 + text_w, banner_y2], fill=(13, 17, 23, 235))
        draw.rectangle([x1, banner_y1, x1 + text_w, banner_y2], outline=color, width=1)
        draw.text((x1 + 6, banner_y1 + 3), label, fill=color, font=font)

    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=92)
    b64 = base64.b64encode(buf.getvalue()).decode("utf-8")
    return f"data:image/jpeg;base64,{b64}"


# -------------------------------------------------------------
# PDF Screening Report Generator (ReportLab)
# -------------------------------------------------------------
def generate_pdf_report(
    report_id: int,
    image_pil: Image.Image,
    disease_name: str,
    confidence: float,
    summary: str,
    recommendations: list,
    timestamp: str = None
) -> bytes:
    """Generate a clean, single-page PDF screening report with embedded eye image."""
    if not timestamp:
        timestamp = datetime.datetime.now().strftime("%Y-%m-%d %I:%M:%S %p")

    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=letter,
        rightMargin=36,
        leftMargin=36,
        topMargin=32,
        bottomMargin=32
    )

    styles = getSampleStyleSheet()

    brand_style = ParagraphStyle(
        'BrandHeading',
        parent=styles['Normal'],
        fontName='Helvetica-Bold',
        fontSize=20,
        leading=24,
        textColor=colors.HexColor('#0b1b3d')
    )

    sub_brand_style = ParagraphStyle(
        'SubBrand',
        parent=styles['Normal'],
        fontName='Helvetica-Bold',
        fontSize=13,
        leading=16,
        textColor=colors.HexColor('#0284c7')
    )

    meta_style = ParagraphStyle(
        'MetaText',
        parent=styles['Normal'],
        fontName='Helvetica',
        fontSize=9,
        leading=12,
        textColor=colors.HexColor('#64748b'),
        alignment=2
    )

    section_heading = ParagraphStyle(
        'SectionHeading',
        parent=styles['Normal'],
        fontName='Helvetica-Bold',
        fontSize=11,
        leading=14,
        textColor=colors.HexColor('#0f172a')
    )

    body_style = ParagraphStyle(
        'ReportBody',
        parent=styles['Normal'],
        fontName='Helvetica',
        fontSize=9.5,
        leading=13,
        textColor=colors.HexColor('#334155')
    )

    bullet_style = ParagraphStyle(
        'ReportBullet',
        parent=styles['Normal'],
        fontName='Helvetica',
        fontSize=9,
        leading=13,
        textColor=colors.HexColor('#1e293b')
    )

    disclaimer_style = ParagraphStyle(
        'DisclaimerText',
        parent=styles['Normal'],
        fontName='Helvetica-Oblique',
        fontSize=8,
        leading=11,
        textColor=colors.HexColor('#92400e')
    )

    footer_style = ParagraphStyle(
        'FooterText',
        parent=styles['Normal'],
        fontName='Helvetica',
        fontSize=8,
        leading=10,
        textColor=colors.HexColor('#64748b'),
        alignment=1
    )

    elements = []

    # 1. Header with Brand & Meta Table
    header_data = [
        [
            Paragraph("<b>OCULA – Eye Disease Detection</b>", brand_style),
            Paragraph(f"<b>Report ID:</b> #OCULA-{report_id:04d}<br/><b>Date:</b> {timestamp}", meta_style)
        ],
        [
            Paragraph("Eye Disease Screening Report", sub_brand_style),
            ""
        ]
    ]
    header_table = Table(header_data, colWidths=[340, 200])
    header_table.setStyle(TableStyle([
        ('VALIGN', (0,0), (-1,-1), 'TOP'),
        ('BOTTOMPADDING', (0,0), (-1,-1), 1),
        ('TOPPADDING', (0,0), (-1,-1), 0),
    ]))
    elements.append(header_table)
    elements.append(Spacer(1, 8))
    elements.append(HRFlowable(width="100%", thickness=1.5, color=colors.HexColor('#0284c7'), spaceAfter=10))

    # 2. Side-by-Side: Image on Left (scaled), Diagnostic Summary on Right
    img_buf = io.BytesIO()
    img_copy = image_pil.copy()
    img_copy.thumbnail((240, 180))
    img_copy.save(img_buf, format="JPEG", quality=90)
    img_buf.seek(0)
    rl_img = RLImage(img_buf, width=2.4*inch, height=1.75*inch)

    diag_details = [
        [Paragraph("<b>Screening Target:</b>", body_style), Paragraph("Anterior Eye Photograph", body_style)],
        [Paragraph("<b>Predicted Condition:</b>", body_style), Paragraph(f"<font color='#0284c7' size='12'><b>{disease_name}</b></font>", body_style)],
        [Paragraph("<b>Prediction Confidence:</b>", body_style), Paragraph(f"<b>{confidence:.1f}%</b>", body_style)],
        [Paragraph("<b>Analysis Engine:</b>", body_style), Paragraph("YOLOv8 Deep Learning Model", body_style)],
    ]
    diag_table = Table(diag_details, colWidths=[130, 170])
    diag_table.setStyle(TableStyle([
        ('VALIGN', (0,0), (-1,-1), 'MIDDLE'),
        ('BOTTOMPADDING', (0,0), (-1,-1), 5),
        ('TOPPADDING', (0,0), (-1,-1), 5),
        ('BACKGROUND', (0,0), (-1,-1), colors.HexColor('#f8fafc')),
        ('BOX', (0,0), (-1,-1), 0.5, colors.HexColor('#cbd5e1')),
        ('INNERGRID', (0,0), (-1,-1), 0.5, colors.HexColor('#e2e8f0')),
    ]))

    specimen_table = Table([
        [
            Table([[Paragraph("<b>Uploaded Eye Image</b>", section_heading)], [rl_img]], colWidths=[200]),
            Table([[Paragraph("<b>Detection Summary</b>", section_heading)], [diag_table]], colWidths=[310])
        ]
    ], colWidths=[210, 330])
    specimen_table.setStyle(TableStyle([
        ('VALIGN', (0,0), (-1,-1), 'TOP'),
        ('BOTTOMPADDING', (0,0), (-1,-1), 2),
    ]))
    elements.append(specimen_table)
    elements.append(Spacer(1, 10))

    # 3. Condition Overview Box
    elements.append(Paragraph("<b>About the Predicted Condition:</b>", section_heading))
    elements.append(Spacer(1, 3))
    overview_table = Table([[Paragraph(summary or "No summary provided.", body_style)]], colWidths=[540])
    overview_table.setStyle(TableStyle([
        ('BACKGROUND', (0,0), (-1,-1), colors.HexColor('#f1f5f9')),
        ('BOX', (0,0), (-1,-1), 0.5, colors.HexColor('#cbd5e1')),
        ('PADDING', (0,0), (-1,-1), 8),
    ]))
    elements.append(overview_table)
    elements.append(Spacer(1, 10))

    # 4. Care Recommendations
    elements.append(Paragraph("<b>Relevant Care Recommendations:</b>", section_heading))
    elements.append(Spacer(1, 3))
    recs_list = []
    if recommendations:
        for r in recommendations:
            recs_list.append([Paragraph(f"• {r}", bullet_style)])
    else:
        recs_list.append([Paragraph("• Consult an eye care specialist for clinical guidance.", bullet_style)])
    rec_table = Table(recs_list, colWidths=[540])
    rec_table.setStyle(TableStyle([
        ('BACKGROUND', (0,0), (-1,-1), colors.HexColor('#ffffff')),
        ('PADDING', (0,0), (-1,-1), 4),
    ]))
    elements.append(rec_table)
    elements.append(Spacer(1, 12))

    # 5. Medical Disclaimer Box
    disclaimer_text = (
        "<b>Important Medical Disclaimer:</b> This report is generated by an automated deep learning "
        "computer vision algorithm and is intended strictly for preliminary screening and educational purposes. "
        "It does not constitute a definitive medical diagnosis. Users experiencing pain, visual changes, or persistent "
        "eye discomfort must seek immediate clinical evaluation from a qualified ophthalmologist."
    )
    disc_table = Table([[Paragraph(disclaimer_text, disclaimer_style)]], colWidths=[540])
    disc_table.setStyle(TableStyle([
        ('BACKGROUND', (0,0), (-1,-1), colors.HexColor('#fffbeb')),
        ('BOX', (0,0), (-1,-1), 1, colors.HexColor('#f59e0b')),
        ('PADDING', (0,0), (-1,-1), 7),
    ]))
    elements.append(disc_table)
    elements.append(Spacer(1, 12))

    # 6. Team & Academic Credits Footer
    elements.append(HRFlowable(width="100%", thickness=0.5, color=colors.HexColor('#cbd5e1'), spaceAfter=6))
    elements.append(Paragraph(
        "OCULA – Eye Disease Detection • Developed By: Vidhi Vaishnav, Ridhi Vaishnav and Diya Vaghela",
        footer_style
    ))

    doc.build(elements)
    buffer.seek(0)
    return buffer.getvalue()


# -------------------------------------------------------------
# FastAPI Application
# -------------------------------------------------------------
app = FastAPI(
    title="OCULA – Eye Disease Detection",
    description="AI-Based Screening for Five Eye Conditions",
    version="2.1.0"
)

# The web page is served from the same origin. Other sites must be allowed explicitly.
if ALLOWED_ORIGINS:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=ALLOWED_ORIGINS,
        allow_methods=["GET", "POST", "DELETE"],
        allow_headers=["Authorization", "Content-Type"],
    )

CONTENT_SECURITY_POLICY = (
    "default-src 'self'; script-src 'self' 'unsafe-inline'; "
    "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; font-src https://fonts.gstatic.com; "
    "img-src 'self' data: blob:; object-src 'none'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'"
)


class BodyLimitMiddleware:
    """Reject oversized bodies, including chunked ones that declare no length."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        declared = dict(scope["headers"]).get(b"content-length", b"0")
        if not declared.isdigit() or int(declared) > MAX_BODY_BYTES:
            return await JSONResponse({"detail": "The upload is too large."}, status_code=413)(scope, receive, send)
        received = 0

        async def limited_receive():
            nonlocal received
            message = await receive()
            received += len(message.get("body", b""))
            if received > MAX_BODY_BYTES:
                raise HTTPException(status_code=413, detail="The upload is too large.")
            return message

        await self.app(scope, limited_receive, send)


app.add_middleware(BodyLimitMiddleware)


class VercelTokenMiddleware:
    """Make the identity token Vercel adds to each request available to the database client."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http":
            vercel_token.set(dict(scope["headers"]).get(b"x-vercel-oidc-token", b"").decode("latin-1"))
        await self.app(scope, receive, send)


app.add_middleware(VercelTokenMiddleware)
app.mount("/static", StaticFiles(directory=BASE_DIR / "static"), name="static")


@app.middleware("http")
async def add_security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["X-Frame-Options"] = "DENY"
    if request.url.path not in ("/docs", "/redoc"):  # the API docs load assets from a CDN
        response.headers["Content-Security-Policy"] = CONTENT_SECURITY_POLICY
    if request.url.path.startswith("/api/") and not request.url.path.startswith("/api/sample"):
        response.headers["Cache-Control"] = "no-store"
    return response


# -------------------------------------------------------------
# Request Helpers
# -------------------------------------------------------------
request_times: Dict[str, List[float]] = {}


def client_address(request: Request) -> str:
    # Vercel sets x-real-ip itself. Elsewhere clients could forge it, so it is not trusted.
    if IS_VERCEL and request.headers.get("x-real-ip"):
        return request.headers["x-real-ip"]
    return request.client.host if request.client else "unknown"


def limit_rate(request: Request) -> None:
    """Allow a fixed number of expensive requests per client per minute."""
    now = time.time()
    if len(request_times) > 10_000:
        for address in [a for a, times in request_times.items() if now - times[-1] >= 60]:
            del request_times[address]
    client = client_address(request)
    recent = [t for t in request_times.get(client, []) if now - t < 60]
    if len(recent) >= REQUESTS_PER_MINUTE:
        raise HTTPException(status_code=429, detail="Too many requests. Please wait a minute and try again.",
                            headers={"Retry-After": "60"})
    request_times[client] = recent + [now]


def decode_image(data: bytes) -> Image.Image:
    """Decode an untrusted JPEG, PNG or WebP upload into an upright RGB image."""
    try:
        img = Image.open(io.BytesIO(data), formats=["JPEG", "PNG", "WEBP"])
        if img.width * img.height > MAX_IMAGE_PIXELS:
            raise HTTPException(status_code=413, detail="The image has too many pixels.")
        img.draft("RGB", (MAX_IMAGE_SIDE, MAX_IMAGE_SIDE))
        img = ImageOps.exif_transpose(img).convert("RGB")
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(status_code=400, detail="The file is not a readable JPEG, PNG or WebP image.")
    img.thumbnail((MAX_IMAGE_SIDE, MAX_IMAGE_SIDE), Image.Resampling.LANCZOS)
    return img


def decode_base64_image(value: Any) -> Image.Image:
    try:
        data = base64.b64decode(str(value).split(",", 1)[-1], validate=True)
    except ValueError:
        raise HTTPException(status_code=400, detail="The image is not valid Base64.")
    return decode_image(data)


async def read_json_object(request: Request) -> Dict[str, Any]:
    try:
        body = await request.json()
    except (ValueError, RecursionError):
        raise HTTPException(status_code=400, detail="Invalid JSON payload")
    if not isinstance(body, dict):
        raise HTTPException(status_code=400, detail="The JSON payload must be an object")
    return body

# -------------------------------------------------------------
# 5 Dedicated Clinical Sample Configurations
# -------------------------------------------------------------
SAMPLES_METADATA = [
    {
        "id": "cataract",
        "name": "cataract_sample.jpg",
        "display_name": "Sample 1: Cataract",
        "class_name": "Cataract",
        "description": "Dense nuclear lens opacification and pupillary graying",
        "path": SAMPLES_DIR / "cataract_sample.jpg"
    },
    {
        "id": "conjunctivitis",
        "name": "conjunctivitis_sample.jpg",
        "display_name": "Sample 2: Conjunctivitis",
        "class_name": "Conjunctivitis",
        "description": "Prominent scleral vascular injection and pink eye inflammation",
        "path": SAMPLES_DIR / "conjunctivitis_sample.jpg"
    },
    {
        "id": "eyelid",
        "name": "eyelid_sample.jpeg",
        "display_name": "Sample 3: Eyelid Disorder",
        "class_name": "Eyelid Disorders",
        "description": "Severe blepharitic swelling and eyelid margin erythema",
        "path": SAMPLES_DIR / "eyelid_sample.jpeg"
    },
    {
        "id": "normal",
        "name": "normal_sample.jpg",
        "display_name": "Sample 4: Normal Eye",
        "class_name": "Normal",
        "description": "Clear cornea, sharp pupillary aperture, healthy scleral baseline",
        "path": SAMPLES_DIR / "normal_sample.jpg"
    },
    {
        "id": "uveitis",
        "name": "uveitis_sample.jpg",
        "display_name": "Sample 5: Uveitis",
        "class_name": "Uveitis",
        "description": "Deep perilimbal ciliary flush and acute anterior uveal inflammation",
        "path": SAMPLES_DIR / "uveitis_sample.jpg"
    }
]


# -------------------------------------------------------------
# API Endpoints
# -------------------------------------------------------------
@app.get("/api/samples")
async def get_samples():
    """List the 5 dedicated clinical sample images."""
    results = []
    for s in SAMPLES_METADATA:
        results.append({
            "id": s["id"],
            "filename": s["name"],
            "title": s["display_name"],
            "disease": s["class_name"],
            "desc": s["description"],
            "url": f"/api/sample/{s['name']}"
        })
    return {"samples": results}


def find_sample(filename: str) -> Optional[Path]:
    """Find a sample or test image by name. Never resolves outside those folders."""
    for folder in (SAMPLES_DIR, TESTING_DIR):
        path = (folder / filename).resolve()
        if path.parent == folder.resolve() and path.is_file() and path.suffix.lower() in {".jpg", ".jpeg", ".png"}:
            return path
    return None


@app.get("/api/sample/{filename}")
async def get_sample_file(filename: str):
    """Serve a sample image file from dedicated samples or testing directory."""
    fpath = find_sample(filename)
    if fpath is None:
        raise HTTPException(status_code=404, detail="Sample image not found")
    return FileResponse(fpath)


@app.api_route("/api/detect", methods=["GET", "POST"], dependencies=[Depends(limit_rate)])
async def detect_image(request: Request):
    """
    Run YOLO inference on uploaded file or sample image.
    Records every scan into SQLite database.
    """
    pil_img = None
    uploaded_filename = "specimen.jpg"

    sample_name = request.query_params.get("sample_name")

    # 1. Process Multipart Form Data (Upload)
    content_type = request.headers.get("content-type", "")
    if "multipart/form-data" in content_type:
        form = await request.form(max_files=1, max_fields=10)
        file_obj = form.get("file")
        if hasattr(file_obj, "read"):
            uploaded_filename = file_obj.filename or "upload.jpg"
            contents = await file_obj.read()
            if contents:
                pil_img = await run_in_threadpool(decode_image, contents)

    # 2. Process JSON payload (Base64 or sample)
    elif "application/json" in content_type:
        body = await read_json_object(request)
        if body.get("image"):
            pil_img = await run_in_threadpool(decode_base64_image, body["image"])
        sample_name = body.get("sample_name") or sample_name
        uploaded_filename = str(body.get("filename") or uploaded_filename)

    # 3. Process Sample Selection
    pil_img_is_sample = pil_img is None and bool(sample_name)
    if pil_img is None and sample_name:
        uploaded_filename = str(sample_name)
        sample_path = find_sample(uploaded_filename)
        if sample_path is not None:
            pil_img = Image.open(sample_path).convert("RGB")
        else:
            raise HTTPException(status_code=404, detail="Sample image not found")

    if pil_img is None:
        raise HTTPException(status_code=400, detail="No image provided. Please upload an eye image or select a sample.")

    is_sample = pil_img_is_sample
    if not is_sample and not STORE_UPLOAD_DETAILS:
        uploaded_filename = "Uploaded image"
    return await run_in_threadpool(screen_image, pil_img, uploaded_filename[:200], is_sample)


def record_scan(**scan) -> Optional[int]:
    """Save a scan. A database problem must not stop the visitor from getting a result."""
    try:
        return save_scan_record(**scan)
    except Exception:
        logger.exception("[OCULA] Could not save the scan")
        return None


def screen_image(pil_img: Image.Image, uploaded_filename: str, is_sample: bool) -> Dict[str, Any]:
    """Check quality, run the model, record the scan and build the API response."""
    t0 = time.time()

    # 4. Check Ocular Plausibility
    is_ocular, ocular_reason = is_valid_ocular_image(pil_img)
    if not is_ocular:
        buf = io.BytesIO()
        pil_img.save(buf, format="JPEG", quality=85)
        orig_b64 = f"data:image/jpeg;base64,{base64.b64encode(buf.getvalue()).decode('utf-8')}"
        thumb_b64 = create_thumbnail_b64(pil_img)
        latency_ms = round((time.time() - t0) * 1000, 1)

        scan_id = record_scan(
            filename=uploaded_filename,
            disease="Non-Ocular",
            confidence=0.0,
            latency_ms=latency_ms,
            status="non_ocular",
            thumbnail=thumb_b64
        )

        return {
            "status": "success",
            "diagnosis_status": "non_ocular",
            "scan_id": scan_id,
            "detections": [],
            "total_detections": 0,
            "top_detection": None,
            "detected_class": "Non-Ocular",
            "confidence": 0.0,
            "annotated_image": orig_b64,
            "latency_ms": max(latency_ms, 12.0),
            "clinical_summary": f"Non-Ocular Image: {ocular_reason}. Please upload a photograph of a human eye.",
            "recommendations": NON_OCULAR_REMEDY["actions"]
        }

    # 5. Image Quality Assessment, Selective Enhancement, & Quality Verification
    prep = classify_and_preprocess_image(pil_img, is_sample=is_sample)

    # CASE C: If image remains unsuitable for reliable screening even after preprocessing attempt
    if not prep["is_usable"]:
        buf = io.BytesIO()
        pil_img.save(buf, format="JPEG", quality=85)
        orig_b64 = f"data:image/jpeg;base64,{base64.b64encode(buf.getvalue()).decode('utf-8')}"
        thumb_b64 = create_thumbnail_b64(pil_img)
        latency_ms = round((time.time() - t0) * 1000, 1)

        scan_id = record_scan(
            filename=uploaded_filename,
            disease="Inconclusive",
            confidence=0.0,
            latency_ms=latency_ms,
            status="inconclusive",
            thumbnail=thumb_b64
        )

        return {
            "status": "success",
            "diagnosis_status": "inconclusive",
            "scan_id": scan_id,
            "detections": [],
            "total_detections": 0,
            "top_detection": None,
            "detected_class": "Inconclusive",
            "confidence": 0.0,
            "annotated_image": orig_b64,
            "latency_ms": max(latency_ms, 12.0),
            "clinical_summary": prep["unusable_reason"],
            "recommendations": INCONCLUSIVE_REMEDY["actions"],
            "workflow_case": prep["case"],
            "enhancement_actions": prep["actions"]
        }

    # 6. Run YOLO Model Inference (Case A direct, or Case B enhanced)
    detections = run_inference(prep["processed_pil"])
    if detections is None:
        raise HTTPException(status_code=503, detail="The detection model is not available. Please try again shortly.")

    # Retry Mechanism: If Case A was used but yielded no detections, try selective enhancement retry
    if not detections and prep["case"] == "A" and not is_sample:
        retry_rgb, retry_actions = enhance_image_selectively(
            np.array(pil_img),
            {"is_low_contrast": True, "brightness": prep["quality_initial"]["brightness"], "is_dark": True}
        )
        detections = run_inference(Image.fromarray(retry_rgb)) or []
        if detections:
            prep["case"] = "B"
            prep["actions"] = retry_actions

    latency_ms = round((time.time() - t0) * 1000, 1)

    counts = {}
    for d in detections:
        d["class_name"] = CLASS_LABEL_MAP.get(d["class_id"], str(d["class_id"]))
        d["box"] = [round(c, 1) for c in d["box"]]
        counts[d["class_name"]] = counts.get(d["class_name"], 0) + 1

    detections.sort(key=lambda d: d["confidence"], reverse=True)
    top_detection = detections[0] if detections else None

    if top_detection:
        detected_class = top_detection["class_name"]
        confidence_val = round(top_detection["confidence"] * 100, 1)
        remedy_info = get_remedy(detected_class)
        diagnosis_status = "detected"
    else:
        detected_class = "Inconclusive"
        confidence_val = 0.0
        remedy_info = {
            "summary": "Your uploaded eye image is unclear, and we could not generate a reliable screening result. Please upload a clearer eye photograph with proper lighting and focus.",
            "actions": INCONCLUSIVE_REMEDY["actions"]
        }
        diagnosis_status = "inconclusive"

    annotated_b64 = annotate_image_yolo(pil_img, top_detection)
    thumb_b64 = create_thumbnail_b64(pil_img)

    # 7. Record Scan into SQLite Database
    scan_id = record_scan(
        filename=uploaded_filename,
        disease=detected_class,
        confidence=confidence_val,
        latency_ms=latency_ms,
        status=diagnosis_status,
        thumbnail=thumb_b64
    )

    return {
        "status": "success",
        "diagnosis_status": diagnosis_status,
        "scan_id": scan_id,
        "detections": detections,
        "total_detections": len(detections),
        "top_detection": top_detection,
        "detected_class": detected_class,
        "confidence": confidence_val,
        "counts": counts,
        "annotated_image": annotated_b64,
        "latency_ms": max(latency_ms, 12.0),
        "clinical_summary": remedy_info["summary"],
        "recommendations": remedy_info["actions"],
        "workflow_case": prep["case"],
        "enhancement_actions": prep["actions"]
    }


# -------------------------------------------------------------
# PDF Screening Report Endpoint
# -------------------------------------------------------------
@app.post("/api/download_pdf", dependencies=[Depends(limit_rate)])
async def download_pdf_endpoint(request: Request):
    """Generate and return a beautifully formatted PDF screening report."""
    body = await read_json_object(request)

    # ReportLab treats text as markup that can load files and URLs, so escape everything from the client
    def clean(value: Any, limit: int) -> str:
        return escape(str(value)[:limit])

    try:
        scan_id = int(body.get("scan_id") or 0)
        confidence = float(body.get("confidence") or 0.0)
        if not (0 <= scan_id < 10**12 and 0 <= confidence <= 100):
            raise ValueError
    except (TypeError, ValueError, OverflowError):
        raise HTTPException(status_code=400, detail="scan_id or confidence is not valid")

    disease_name = clean(body.get("disease") or "Undetermined", 60)
    summary = clean(body.get("summary") or "", 600)
    recommendations = body.get("recommendations") or []
    if not isinstance(recommendations, list):
        raise HTTPException(status_code=400, detail="recommendations must be an array")
    recommendations = [clean(r, 300) for r in recommendations[:8]]
    timestamp = clean(body["timestamp"], 60) if body.get("timestamp") else None

    pil_img = None
    if body.get("image_b64"):
        pil_img = await run_in_threadpool(decode_base64_image, body["image_b64"])

    if pil_img is None:
        pil_img = Image.new("RGB", (300, 200), color=(15, 23, 42))

    pdf_bytes = await run_in_threadpool(
        generate_pdf_report,
        report_id=scan_id,
        image_pil=pil_img,
        disease_name=disease_name,
        confidence=confidence,
        summary=summary,
        recommendations=recommendations,
        timestamp=timestamp
    )

    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": 'attachment; filename="OCULA_Eye_Screening_Report.pdf"'
        }
    )


# -------------------------------------------------------------
# Admin & Dashboard Endpoints (SQLite Data)
# -------------------------------------------------------------
SESSION_SECONDS = 8 * 60 * 60
MAX_LOGIN_FAILURES = 5
LOCKOUT_SECONDS = 60

# Sessions are signed tokens, so any server instance with the same secret accepts them.
# The secret comes from OCULA_SECRET_KEY, else from the hosted admin password. With neither, it is
# random and a restart signs everyone out.
def session_secret() -> bytes:
    if os.environ.get("OCULA_SECRET_KEY"):
        return os.environ["OCULA_SECRET_KEY"].encode("utf-8")
    if os.environ.get("OCULA_ADMIN_PASSWORD"):
        return hashlib.scrypt(os.environ["OCULA_ADMIN_PASSWORD"].encode("utf-8"),
                              salt=b"ocula-admin-session", n=2**14, r=8, p=1)
    return secrets.token_bytes(32)


SECRET_KEY = session_secret()
revoked_tokens: Dict[str, float] = {}  # token -> expiry, for tokens ended by logout
login_failures: Dict[str, List[float]] = {}  # client address -> recent failure times


def get_bearer_token(request: Request) -> str:
    scheme, _, token = request.headers.get("authorization", "").partition(" ")
    return token.strip() if scheme.lower() == "bearer" else ""


def sign_session(payload: str) -> str:
    # Keyed on the password too, so changing it signs out every existing session
    credential = os.environ.get("OCULA_ADMIN_PASSWORD") or get_password_hash(ADMIN_USERNAME) or ""
    return hmac.new(SECRET_KEY, f"{payload}|{credential}".encode("utf-8"), hashlib.sha256).hexdigest()


def session_expiry(token: str) -> float:
    """Return when a valid token expires, or 0 if it is invalid, expired or logged out."""
    payload, _, signature = token.rpartition(".")
    if not payload or token in revoked_tokens or get_password_hash(ADMIN_USERNAME) is None:
        return 0
    if not hmac.compare_digest(sign_session(payload).encode(), signature.encode()):
        return 0
    expiry = float(payload.split(".")[0])
    return expiry if time.time() < expiry else 0


def require_admin(request: Request) -> None:
    """Reject the request unless it carries a valid, unexpired admin token."""
    if not session_expiry(get_bearer_token(request)):
        raise HTTPException(status_code=401, detail="Admin login required", headers={"WWW-Authenticate": "Bearer"})


@app.post("/api/admin/login", include_in_schema=False)
async def admin_login(request: Request):
    body = await read_json_object(request)
    username = str(body.get("username", "")).strip().lower()
    password = str(body.get("password", ""))[:1024]

    if get_password_hash(ADMIN_USERNAME) is None:
        raise HTTPException(status_code=404)

    now = time.time()
    client = client_address(request)
    for address, times in list(login_failures.items()):
        recent = [t for t in times if now - t < LOCKOUT_SECONDS]
        if recent:
            login_failures[address] = recent
        else:
            del login_failures[address]
    failures = login_failures.setdefault(client, [])
    if len(failures) >= MAX_LOGIN_FAILURES:
        return JSONResponse(
            status_code=429,
            content={"status": "error", "message": "Too many failed attempts. Please wait a minute and try again."}
        )

    # Count the attempt before the slow hash check so parallel guesses cannot slip past the limit
    failures.append(now)
    password_hash = await run_in_threadpool(verify_admin, username, password)
    if password_hash is None:
        return JSONResponse(
            status_code=401,
            content={"status": "error", "message": "Invalid username or password"}
        )

    login_failures.pop(client, None)
    payload = f"{int(now + SESSION_SECONDS)}.{secrets.token_hex(16)}"
    token = f"{payload}.{sign_session(payload)}"
    return {
        "status": "success",
        "token": token,
        "message": "Admin authentication successful"
    }


@app.post("/api/admin/logout", include_in_schema=False)
async def admin_logout(request: Request):
    """End the current admin session."""
    token = get_bearer_token(request)
    expiry = session_expiry(token)
    if expiry:
        for old in [t for t, end in revoked_tokens.items() if end <= time.time()]:
            del revoked_tokens[old]
        revoked_tokens[token] = expiry
    return {"status": "success"}


@app.get("/api/admin/stats", include_in_schema=False, dependencies=[Depends(require_admin)])
def admin_stats():
    """Retrieve actual stored scan statistics from SQLite database."""
    stats = get_admin_dashboard_stats()
    return {"status": "success", "data": stats}


@app.get("/api/admin/scans", include_in_schema=False, dependencies=[Depends(require_admin)])
def admin_scans(q: str = Query("", max_length=200), limit: int = Query(100, ge=1, le=1000)):
    """Retrieve actual recorded scans history list."""
    scans = get_scans_history(limit=limit, search=q)
    return {"status": "success", "count": len(scans), "scans": scans}


@app.delete("/api/admin/scans/{scan_id}", include_in_schema=False, dependencies=[Depends(require_admin)])
def delete_scan(scan_id: int):
    """Delete a scan record by ID."""
    success = delete_scan_record(scan_id)
    if success:
        return {"status": "success", "message": f"Scan #{scan_id} deleted"}
    else:
        raise HTTPException(status_code=404, detail="Scan record not found")


# -------------------------------------------------------------
# Disease Information Metadata Endpoint
# -------------------------------------------------------------
@app.get("/api/diseases")
async def get_diseases_info():
    """Detailed clinical and educational info for the 5 categories."""
    diseases = [
        {
            "id": "cataract",
            "name": "Cataract",
            "tagline": "Opacification of the Crystalline Lens",
            "badge_color": "#00f2fe",
            "overview": "A cataract is a progressive clouding of the eye's natural crystalline lens, scattering light entering through the pupil and preventing a crisp image from focusing on the retina.",
            "symptoms": [
                "Clouded, blurred, or dim visual perception",
                "Increasing difficulty with night vision and driving",
                "Halos appearing around lamps, headlights, and bright sources",
                "Colors appearing faded, yellowish, or less vibrant"
            ],
            "clinical_management": "Early stages can be managed with prescription spectacles. If vision impairment affects daily life, phacoemulsification with intraocular lens (IOL) implant surgery is curative."
        },
        {
            "id": "conjunctivitis",
            "name": "Conjunctivitis (Pink Eye)",
            "tagline": "Inflammation of the Bulbar & Palpebral Conjunctiva",
            "badge_color": "#ff6b6b",
            "overview": "Conjunctivitis is an inflammation or swelling of the thin, transparent mucous membrane (conjunctiva) lining the inner eyelids and sclera, making blood vessels engorged and visible.",
            "symptoms": [
                "Noticeable redness (hyperemia) in the sclera or inner eyelid",
                "Gritty feeling or sensation of a foreign body in the eye",
                "Watery or thick purulent discharge (crusting during sleep)",
                "Itching, burning sensation, and light sensitivity"
            ],
            "clinical_management": "Viral forms are self-limiting with artificial tears; bacterial forms require topical broad-spectrum antibiotic eye drops; allergic forms respond to antihistamine drops."
        },
        {
            "id": "eyelid",
            "name": "Eyelid",
            "tagline": "Blepharitis, Styes, Chalazia, & Margin Inflammation",
            "badge_color": "#ffb347",
            "overview": "Eyelid disorders encompass conditions affecting eyelid margins, including blepharitis, styes, and chalazia.",
            "symptoms": [
                "Swollen, tender, erythematous eyelid margin",
                "Crusty flakes clinging to the base of eyelashes upon waking",
                "Localized nodule or bump on upper or lower lid",
                "Irritation, foreign body sensation, and watering"
            ],
            "clinical_management": "Daily warm compress therapy (5-10 minutes), dedicated eyelid cleansers, and topical ointments if indicated."
        },
        {
            "id": "normal",
            "name": "Normal Ocular Anatomy",
            "tagline": "Healthy Physiological Corneal & Scleral Baseline",
            "badge_color": "#4ecdc4",
            "overview": "Represents uncompromised anterior eye anatomy with clear optical cornea, sharp pupil, and healthy sclera.",
            "symptoms": [
                "Clear visual acuity without clouding",
                "Uniform, glistening cornea without opacities",
                "Pristine scleral white without abnormal hyperemia",
                "Comfortable ocular surface without burning or pain"
            ],
            "clinical_management": "Annual comprehensive examinations, adherence to the 20-20-20 rule, and UV400 sunglasses."
        },
        {
            "id": "uveitis",
            "name": "Uveitis",
            "tagline": "Intraocular Inflammation of the Uveal Tract",
            "badge_color": "#a066ff",
            "overview": "Uveitis is inflammation of the uvea (iris, ciliary body, and choroid), requiring prompt ophthalmological care.",
            "symptoms": [
                "Deep, aching periocular or ocular pain",
                "Severe photophobia (pain when exposed to light)",
                "Ciliary flush (circumcorneal red ring around the iris)",
                "Floating spots and decreased visual acuity"
            ],
            "clinical_management": "Medical urgency requiring prompt evaluation. Treated with prescription corticosteroids and dilating drops."
        }
    ]
    return {"status": "success", "diseases": diseases}


# -------------------------------------------------------------
# Health Check Endpoint
# -------------------------------------------------------------
@app.get("/api/health")
async def health_check():
    return {
        "status": "ready" if model is not None else "initializing",
        "model_loaded": model is not None,
        "classes": list(CLASS_LABEL_MAP.values())
    }


# -------------------------------------------------------------
# Serve Root HTML
# -------------------------------------------------------------
@app.get("/", response_class=HTMLResponse)
async def serve_home():
    if not HTML_FILE.exists():
        return HTMLResponse("<h1>index.html not found</h1>", status_code=404)
    with open(HTML_FILE, "r", encoding="utf-8") as f:
        return HTMLResponse(content=f.read())


@app.get("/admin", response_class=HTMLResponse, include_in_schema=False)
def serve_admin():
    """Private admin page. It is not linked anywhere and does not exist until a password is set."""
    if get_password_hash(ADMIN_USERNAME) is None:
        raise HTTPException(status_code=404)
    return HTMLResponse(ADMIN_HTML_FILE.read_text(encoding="utf-8"), headers={
        "Cache-Control": "no-store", "X-Robots-Tag": "noindex, nofollow"})


def open_browser_when_ready(port: int):
    import urllib.request
    import webbrowser
    url = f"http://localhost:{port}"
    print(f"[OCULA] Waiting for web server on port {port} before launching browser...", flush=True)
    # Wait until the HTTP server is actively responding with HTTP 200
    for _ in range(120):  # up to 30 seconds
        time.sleep(0.25)
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/health", timeout=0.5) as resp:
                if resp.status == 200:
                    time.sleep(0.3)  # Small safety margin to ensure complete readiness
                    print(f"[OCULA] Server is live! Opening browser at {url}", flush=True)
                    opened = webbrowser.open(url)
                    if not opened:
                        os.system(f'start "" "{url}"')
                    return
        except Exception:
            pass
    # Fallback if timeout reached
    webbrowser.open(url)


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 8501))
    threading.Thread(target=open_browser_when_ready, args=(port,), daemon=True).start()
    print(f"Starting OCULA Eye Disease Detection Server on http://localhost:{port}...", flush=True)
    uvicorn.run(app, host="0.0.0.0", port=port, log_level="info")
