# OCULA — Eye Disease Detection System

AI-powered anterior ocular screening system built with **YOLOv8**, **FastAPI**, **OpenCV**, and **SQLite** to detect and classify five eye conditions from eye photographs, assess image quality with selective enhancement, and generate downloadable clinical-style PDF screening reports.

---

## Project Overview

**OCULA** is an end-to-end computer vision web application designed for rapid preliminary screening of external and anterior eye conditions. Users can upload an eye photograph or select curated clinical sample images to receive real-time bounding-box localization, confidence scoring, care recommendations, and a one-page PDF screening report. The platform also includes an Admin Dashboard for tracking scan history, disease distribution, and high-risk cases stored in SQLite.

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
- **Serving:** ONNX Runtime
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
- **One-Click PDF Screening Reports:** Generates a formatted single-page PDF containing the uploaded image, prediction summary, condition overview, care recommendations, and medical disclaimer.
- **Admin Analytics Dashboard:** Password-protected view tracking total scans, daily scans, average confidence, high-risk cases (`Cataract` / `Uveitis`), and searchable scan history.
- **Built-in Sample Screening:** Ships with 5 clinical sample images (`assets/samples/`) for instant testing without external datasets.

---

## Project Structure

```text
├── .gitattributes                  # Git LFS tracking for the model files
├── .gitignore                      # Excludes venv, cache, DBs, datasets, and temp files
├── .streamlit/
│   └── config.toml                 # Streamlit server settings
├── README.md                       # Project documentation
├── requirements.txt                # Web app dependencies
├── requirements-dev.txt            # Tests, training, evaluation and Streamlit
├── vercel.json                     # Vercel deployment settings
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
│   └── results/                    # Training curves plot (results.png)
├── docs/
│   └── API.md                      # API reference and security notes
├── models/
│   ├── best.pt                     # Trained YOLOv8 weights (130.4 MB, Git LFS)
│   └── ocula.onnx                  # Same model for the web app (130.1 MB, Git LFS)
├── notebooks/
│   └── dataset_preparation.ipynb   # Dataset preparation, augmentation, and splitting
└── scripts/
    ├── evaluate_model.py           # Test-set evaluation & confusion matrix report
    ├── generate_results_plot.py    # Generates training/validation plot from results.csv
    └── set_admin_password.py       # Sets or changes the admin password
```

> **Note on `models/best.pt`:** The weights (~130.4 MB) are stored with [Git LFS](https://git-lfs.com/), already configured in `.gitattributes`. Install Git LFS before cloning, or run `git lfs pull` afterwards. Without it you get a small pointer file and the model will not load.
>
> The `data/` folder is created on first run and is not committed. Raw evaluation logs, `results.csv`, and validation plots are also kept out of Git.

---

## Installation

**Requirements:** Python (tested with 3.13 on Windows 11) and [Git LFS](https://git-lfs.com/). The web app does not need PyTorch. For evaluation, model export or Streamlit, install `requirements-dev.txt` instead, which is much larger.

### 1. Clone the Repository
```bash
git lfs install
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

### 4. Set the Admin Password
```bash
python scripts/set_admin_password.py
```
There is no default password, and the Admin Dashboard stays locked until you set one (at least 10 characters). Run the same command to change it, which also signs out existing sessions. Screening works without this step.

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
uvicorn app.server:app --host 127.0.0.1 --port 8501
```
This form does not open a browser and accepts connections from this computer only. The other options listen on all network interfaces.

### Option 3: Windows One-Click Batch Launcher
Double-click `run.bat` or run it from Command Prompt:
```cmd
run.bat
```
> `run.bat` force-closes any program already listening on port 8501. It uses `venv` if present, but does not install dependencies.

The application runs at **`http://localhost:8501`**. Options 1 and 3, and `python app/server.py`, open it in your browser automatically. The status changes from *Initializing...* to *System Ready* once the model has loaded.

To use another port, set the `PORT` environment variable for Option 1 or `python app/server.py`:
```powershell
$env:PORT = "8600"; python run_app.py
```

### Optional: Run the Streamlit Interface
```bash
streamlit run app/streamlit_app.py --server.port 8502
```
Then open **`http://localhost:8502`**. Streamlit is also configured for port 8501, so use a different port when both apps are running. This interface shows direct model output with an adjustable confidence threshold. It does not apply the quality gate, and does not save scans.

### Run Model Evaluation
```bash
python scripts/evaluate_model.py
```
This needs the test dataset, which is not included. It reads `data/Dataset_original/f_dataset/test/` (`images/` and `labels/`), or falls back to `data/Dataset_original/Testing/` and `Labels2/`.

### Regenerate the Training Plot
```bash
python scripts/generate_results_plot.py
```
This needs `assets/results/results.csv`, which is not committed.

---

## Deployment

The web app runs the model with ONNX Runtime (`models/ocula.onnx`), so production needs only `requirements.txt`, not PyTorch. Regenerate that file from `best.pt` with `python scripts/export_onnx.py`.

To host it on Vercel, import the repository. `vercel.json` holds the configuration, and its build step (`scripts/fetch_model.py`) downloads the model from this repository's Git LFS storage. Change the repository name in that script if you use a fork with a different model. The app also runs on any server with Uvicorn (use a single process, behind HTTPS).

| Variable | Purpose | Default |
|---|---|---|
| `OCULA_ADMIN_PASSWORD` | Admin password (at least 10 characters). Admin stays locked without one | unset |
| `OCULA_SECRET_KEY` | Long random string that signs admin sessions. Set it when hosting | random per start |
| `OCULA_DB_PATH` | SQLite file location | `data/ocula_scans.db`, or `/tmp` on Vercel |
| `OCULA_STORE_UPLOAD_DETAILS` | `1` keeps upload names and thumbnails in the history | `1`, or `0` on Vercel |
| `OCULA_DEMO_DATA` | `1` fills an empty database with made-up scans | `0` |
| `OCULA_ALLOWED_ORIGINS` | Comma-separated sites allowed to call the API | none |
| `OCULA_MAX_BODY_MB` | Largest request (Vercel itself stops at 4.5 MB) | `15` |
| `OCULA_REQUESTS_PER_MINUTE` | Screening and PDF requests per client | `30` |

### Run the Tests
```bash
pip install -r requirements-dev.txt
python -m pytest
```

---

## Expected Output

### Web Application (`http://localhost:8501`)
- **Screening View:** Displays the uploaded or sample eye image alongside the annotated detection bounding box, predicted class, confidence percentage, clinical summary, care recommendations, and a **Download PDF Report** button.
- **API Health Endpoint (`/api/health`):** Returns JSON indicating server readiness (`"status": "ready"`, `"model_loaded": true`) and the 5 detectable classes.
- **Admin Dashboard:** Accessible from the UI to view scan statistics, class counts, and scan history persisted in `data/ocula_scans.db`. Sign in as `admin` with the password you set during installation.
- **API Reference:** See [docs/API.md](docs/API.md), or the interactive docs at `http://localhost:8501/docs`.

### Model Evaluation Metrics
Evaluated on **250 test images** across all 5 classes with `scripts/evaluate_model.py`. These scores measure the model alone, not the web app's quality gate:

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

## Known Limitations

- **Confidence is not a probability of disease.** The app shows the model's own score for its top detection. The model can be confidently wrong, especially on photos unlike its training data.
- **Boxes do not pinpoint the problem area.** With the bundled samples, the model's box covers nearly the whole image. Read it as a label for the photo, not the location of a lesion.
- **The non-eye check is basic.** It only rejects mostly white, nearly uniform, or very dark images, so other non-eye photos can still receive a result.
- **Hosted scan history is temporary.** On Vercel the database lives in per-instance temporary storage, so the admin dashboard can be incomplete and resets. Use a server with a persistent disk (`OCULA_DB_PATH`) for a lasting history.
- **Not for real patient data.** See [Security notes](docs/API.md#security-notes).

---

## Medical Disclaimer

> This software is intended strictly for educational and preliminary screening purposes. It does **not** constitute a medical diagnosis. Always consult a qualified ophthalmologist for clinical evaluation and treatment.

---

## Contributors

- Vidhi Vaishnav
- Riddhi Vaishnav
- Diya Vaghela
