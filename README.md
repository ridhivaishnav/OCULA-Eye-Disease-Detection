# OCULA — Eye Disease Detection System

AI-powered anterior ocular screening system built with **YOLOv8**, **FastAPI**, **OpenCV**, and **SQLite** to detect and classify five eye conditions from eye photographs, assess image quality with selective enhancement, and generate downloadable clinical-style PDF screening reports.

**Live site:** <https://ocula-eye-detection.vercel.app>

| Guide | Covers |
|---|---|
| This page | What OCULA does, running it on your computer, tests, model results, limitations |
| [docs/USER_GUIDE.md](docs/USER_GUIDE.md) | Plain-language guide: screening a photo, reading results, the admin page, passwords and accounts |
| [docs/HOW_IT_WORKS.md](docs/HOW_IT_WORKS.md) | The screening steps and thresholds, how the model was trained, what is stored, protections |
| [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md) | Hosting on Vercel and Cloudflare, settings, admin access, releases, backups, troubleshooting |
| [docs/API.md](docs/API.md) | Every endpoint, response fields, errors and security notes |

---

## Project Overview

**OCULA** is an end-to-end computer vision web application designed for rapid preliminary screening of external and anterior eye conditions. Users can upload an eye photograph or select curated clinical sample images to receive real-time bounding-box localization, confidence scoring, care recommendations, and a one-page PDF screening report. A private admin page tracks scan history, results per condition and average confidence.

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
- **Hosting:** Vercel (website), Cloudflare Workers and D1 (scan history)
- **Database & Reporting:** SQLite locally, Cloudflare D1 when hosted, ReportLab (PDF generation)
- **Evaluation & Visualization:** scikit-learn, Pandas, Matplotlib

---

## Key Features

- **Real-Time YOLOv8 Detection:** Localizes and classifies 5 ocular conditions with annotated bounding boxes and confidence scores.
- **3-Tier Image Quality Gate (Case A / B / C):**
  - *Case A:* Good-quality images proceed directly to inference.
  - *Case B:* Suboptimal images undergo selective enhancement (adaptive gamma, CLAHE, bilateral filter, unsharp mask) and re-verification.
  - *Case C:* Severely degraded or non-ocular images are safely rejected with clear guidance.
- **One-Click PDF Screening Reports:** Generates a formatted single-page PDF containing the uploaded image, prediction summary, condition overview, care recommendations, and medical disclaimer.
- **Admin Analytics Dashboard:** Private, unlinked page at `/admin` with total scans, scans per condition, average confidence and a searchable scan history. The API also returns today's scans and high-risk cases (`Cataract` / `Uveitis`).
- **Built-in Sample Screening:** Ships with 5 clinical sample images (`assets/samples/`) for instant testing without external datasets.

---

## Project Structure

```text
├── README.md
├── requirements.txt                # Web app dependencies
├── requirements-dev.txt            # Tests, training, evaluation, export and Streamlit
├── run.bat                         # One-click Windows launcher
├── run_app.py                      # Cross-platform Python launcher
├── vercel.json                     # Vercel build and function settings
├── .python-version                 # Python version used by Vercel
├── .vercelignore                   # Files Vercel does not need
├── .gitattributes                  # Git LFS tracking for the model files
├── pytest.ini
├── .streamlit/config.toml          # Streamlit server settings
├── app/
│   ├── server.py                   # FastAPI server, screening pipeline, PDF reports, admin login
│   ├── detector.py                 # Model inference with ONNX Runtime
│   ├── image_enhancer.py           # Image quality analysis and selective enhancement
│   ├── db.py                       # Scan history (local SQLite or hosted D1) and admin password
│   ├── streamlit_app.py            # Optional standalone Streamlit interface
│   ├── static/                     # Styles and scripts shared by both pages
│   └── templates/
│       ├── index.html              # Public website
│       └── admin.html              # Private admin page
├── database/
│   ├── schema.sql                  # Scan history table
│   ├── worker.js                   # Cloudflare gateway to the hosted database
│   ├── worker.test.mjs             # Gateway tests
│   └── wrangler.jsonc              # Gateway deployment settings
├── assets/
│   ├── samples/                    # 5 built-in sample images
│   └── results/results.png         # Training curves
├── docs/
│   ├── API.md
│   ├── DEPLOYMENT.md
│   ├── HOW_IT_WORKS.md
│   └── USER_GUIDE.md
├── models/
│   ├── best.pt                     # Trained YOLOv8 weights (130.4 MB, Git LFS)
│   └── ocula.onnx                  # Same model for the web app (130.1 MB, Git LFS)
├── notebooks/
│   └── dataset_preparation.ipynb   # Dataset preparation, augmentation and splitting
├── scripts/
│   ├── evaluate_model.py           # Test-set evaluation and confusion matrix report
│   ├── export_onnx.py              # Converts best.pt to ocula.onnx
│   ├── fetch_model.py              # Vercel build step that downloads the model
│   ├── generate_results_plot.py    # Training plot from results.csv
│   └── set_admin_password.py       # Sets the admin password for local use
└── tests/test_app.py               # API tests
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
git clone https://github.com/ridhivaishnav/OCULA-Eye-Disease-Detection.git
cd OCULA-Eye-Disease-Detection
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

### 4. Set the Admin Password (Optional)
```bash
python scripts/set_admin_password.py
```
The admin page is at `http://localhost:8501/admin`. It is not linked from the website and does not exist until you set a password (at least 10 characters). Run the same command to change it, which also signs out existing sessions. This sets the password on your computer only; see [the hosted site](docs/DEPLOYMENT.md#turn-on-the-private-admin-page) for the live one.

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

## Tests

```bash
pip install -r requirements-dev.txt
python -m pytest
node --test database/worker.test.mjs
```

The Python tests cover screening, uploads, limits, PDF reports, admin access and both databases. The second command tests the database gateway and needs Node.js 22 or newer.

---

## Hosting

The live site runs on Vercel, with its scan history in a Cloudflare D1 database. Both are on free plans. [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md) explains the setup, settings, releases and backups, with every command.

---

## Expected Output

### Web Application (`http://localhost:8501`)
- **Screening View:** Displays the uploaded or sample eye image alongside the annotated detection bounding box, predicted class, confidence percentage, clinical summary, care recommendations, and a **Download PDF Report** button.
- **API Health Endpoint (`/api/health`):** Returns JSON indicating server readiness (`"status": "ready"`, `"model_loaded": true`) and the 5 detectable classes.
- **Admin Dashboard (`/admin`):** Scan statistics, class counts and scan history, stored in `data/ocula_scans.db`. Sign in as `admin` with the password you set during installation.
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
- **The Uveitis score may be too optimistic.** Altered copies of Uveitis photos were added before the data was split. See [What this means for the results](docs/HOW_IT_WORKS.md#what-this-means-for-the-results).
- **The non-eye check is basic.** It only rejects mostly white, nearly uniform, or very dark images, so other non-eye photos can still receive a result.
- **Photos are not kept on the hosted site.** Its history records results only, so past photos cannot be reviewed.
- **Not for real patient data.** See [Security notes](docs/API.md#security-notes).

---

## Medical Disclaimer

> This software is intended strictly for educational and preliminary screening purposes. It does **not** constitute a medical diagnosis. Always consult a qualified ophthalmologist for clinical evaluation and treatment.

---

## Contributors

- Vidhi Vaishnav
- Riddhi Vaishnav
- Diya Vaghela
