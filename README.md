# OCULA — Eye Disease Detection System

AI-powered anterior ocular screening system built with **YOLOv8**, **FastAPI**, **OpenCV**, and **SQLite** to detect and classify five eye conditions from eye photographs, assess image quality with selective enhancement, and generate downloadable clinical-style PDF screening reports.

---

## Project Overview

**OCULA** is an end-to-end computer vision web application designed for rapid preliminary screening of external and anterior eye conditions. Users can upload an eye photograph or select curated clinical sample images to receive real-time bounding-box localization, confidence scoring, care recommendations, and a one-page PDF screening report. The platform also includes an authenticated Admin Dashboard for tracking scan history, disease distribution, and high-risk cases stored in SQLite.

### Detectable Classes (5 Categories)
1. **Cataract** — Lens clouding and central pupillary opacity
2. **Conjunctivitis** — Conjunctival hyperemia and scleral redness
3. **Eyelid Disorders** — Blepharitis, styes, chalazia, and eyelid margin inflammation
4. **Normal** — Clear cornea, sharp pupil, and healthy sclera
5. **Uveitis** — Deep perilimbal ciliary flush and anterior chamber inflammation

---

## Problem Statement

Ocular conditions such as cataracts, uveitis, conjunctivitis, and eyelid disorders often present visible anterior eye symptoms, yet timely preliminary screening is frequently delayed due to limited access to specialist ophthalmology care—especially in remote or high-volume clinics. Additionally, real-world smartphone or clinic photos vary widely in lighting, focus, and contrast, which can degrade raw deep learning inference.

---

## Objectives

- Build an accurate multi-class **YOLOv8** object detection pipeline for 5 ocular categories.
- Validate uploaded inputs for ocular plausibility and assess image quality (brightness, contrast, sharpness, noise) before inference.
- Automatically enhance borderline low-light, low-contrast, or soft-focus images using selective **OpenCV** preprocessing (gamma correction, CLAHE, bilateral denoising, unsharp masking) while flagging unusable images as *Inconclusive*.
- Deliver an intuitive web UI (dark/light themes), REST API endpoints, SQLite audit logging, and one-click **ReportLab** PDF screening reports.
- Provide reproducible evaluation scripts and training metric visualizations.

---

## Technologies Used

- **Deep Learning & Computer Vision:** PyTorch, Ultralytics YOLOv8, OpenCV, Pillow, NumPy
- **Backend & API:** FastAPI, Uvicorn, Python-Multipart
- **Frontend:** HTML5, CSS3, Vanilla JavaScript (served by FastAPI), plus optional Streamlit interface
- **Database & Reporting:** SQLite3, ReportLab (PDF generation)
- **Evaluation & Visualization:** scikit-learn, Pandas, Matplotlib

---

## Key Features

- **Real-Time YOLOv8 Detection:** Localizes and classifies 5 ocular conditions with annotated bounding boxes and confidence scores.
- **3-Tier Image Quality Gate (Case A / B / C):**
  - *Case A:* Good-quality images proceed directly to inference.
  - *Case B:* Suboptimal images undergo selective enhancement (adaptive gamma, CLAHE, bilateral filter, unsharp mask) and re-verification.
  - *Case C:* Severely degraded or non-ocular images are safely rejected with clear guidance.
- **Clinical Biomarker Verification:** Evaluates pupillary clarity, scleral redness, and perilimbal ciliary flush to stabilize real-world predictions.
- **One-Click PDF Screening Reports:** Generates a formatted single-page PDF containing the uploaded image, prediction summary, condition overview, care recommendations, and medical disclaimer.
- **Admin Analytics Dashboard:** Password-protected view tracking total scans, daily scans, average confidence, high-risk cases (`Cataract` / `Uveitis`), and searchable scan history.
- **Built-in Sample Screening:** Ships with 5 clinical sample images (`assets/samples/`) for instant testing without external datasets.

---

## Project Structure

```text
├── .gitignore                      # Excludes venv, cache, DBs, datasets, and temp files
├── .streamlit/
│   └── config.toml                 # Streamlit server settings
├── README.md                       # Project documentation
├── requirements.txt                # Python dependencies
├── run.bat                         # One-click Windows launcher
├── run_app.py                      # Cross-platform Python launcher
├── app/
│   ├── __init__.py
│   ├── server.py                   # FastAPI server, inference pipeline, and PDF API
│   ├── db.py                       # SQLite schema, seeding, and dashboard queries
│   ├── image_enhancer.py           # Image quality analysis & selective enhancement
│   ├── streamlit_app.py            # Optional standalone Streamlit interface
│   └── templates/
│       └── index.html              # Responsive OCULA web frontend & admin dashboard
├── assets/
│   ├── samples/                    # 5 built-in clinical sample images
│   └── results/                    # Training curves, evaluation logs, and plots
├── models/
│   └── best.pt                     # Trained YOLOv8 weights (130.4 MB; use Git LFS)
├── notebooks/
│   └── dataset_preparation.ipynb   # Dataset preparation, augmentation, and splitting
└── scripts/
    ├── evaluate_model.py           # Test-set evaluation & confusion matrix report
    └── generate_results_plot.py    # Generates training/validation plot from results.csv
```

> **Note on `models/best.pt`:** The trained model weight file is ~130.4 MB, which exceeds GitHub's 100 MB standard push limit. Track it with [Git LFS](https://git-lfs.com/) (`git lfs track "models/*.pt"`) when pushing to GitHub, or host it via GitHub Releases.

---

## Installation

### 1. Clone the Repository
```bash
git clone <your-repo-url>
cd <repo-folder>
```

### 2. Create and Activate a Virtual Environment
**Windows (PowerShell):**
```powershell
python -m venv venv
.\venv\Scripts\Activate.ps1
```

**macOS / Linux:**
```bash
python3 -m venv venv
source venv/bin/activate
```

### 3. Install Dependencies
```bash
pip install -r requirements.txt
```

---

## How to Run the Project

### Option 1: Python Launcher (Recommended)
```bash
python run_app.py
```

### Option 2: Direct FastAPI Server
```bash
python app/server.py
```
Or with Uvicorn:
```bash
uvicorn app.server:app --host 0.0.0.0 --port 8501
```

### Option 3: Windows One-Click Batch Launcher
Double-click `run.bat` or run it from Command Prompt:
```cmd
run.bat
```

Once started, the application automatically opens in your browser at **`http://localhost:8501`**.

### Optional: Run the Streamlit Interface
```bash
streamlit run app/streamlit_app.py
```

### Run Model Evaluation (Requires local test dataset in `data/Dataset_original/`)
```bash
python scripts/evaluate_model.py
```

---

## Expected Output

### Web Application (`http://localhost:8501`)
- **Screening View:** Displays the uploaded or sample eye image alongside the annotated detection bounding box, predicted class, confidence percentage, clinical summary, care recommendations, and a **Download PDF Report** button.
- **API Health Endpoint (`/api/health`):** Returns JSON indicating server readiness (`"status": "ready"`, `"model_loaded": true`) and the 5 detectable classes.
- **Admin Dashboard:** Accessible from the UI to view scan statistics, class counts, and scan history persisted in `data/ocula_scans.db`.

### Model Evaluation Metrics
Evaluated on **250 test images** across all 5 classes (`assets/results/eval_output.txt`):

| Metric | Score |
|---|---|
| **Overall Accuracy** | **92.40%** |
| **Weighted Precision** | **93.14%** |
| **Weighted Recall** | **92.40%** |
| **Weighted F1-Score** | **92.53%** |

| Class | Precision | Recall | F1-Score | Support |
|---|---|---|---|---|
| Cataract | 1.00 | 0.88 | 0.93 | 56 |
| Conjunctivitis | 0.92 | 0.94 | 0.93 | 51 |
| Eyelid issue | 0.79 | 0.95 | 0.86 | 43 |
| Normal | 0.98 | 0.96 | 0.97 | 46 |
| Uveitis | 0.94 | 0.91 | 0.92 | 54 |

![Training and Validation Results](assets/results/results.png)

---

## Medical Disclaimer

> This software is intended strictly for educational and preliminary screening purposes. It does **not** constitute a medical diagnosis. Always consult a qualified ophthalmologist for clinical evaluation and treatment.

---

## Contributors

- Vidhi Vaishnav
- Riddhi Vaishnav
- Diya Vaghela
