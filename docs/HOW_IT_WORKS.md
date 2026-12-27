# How OCULA works

What happens to a photo, how the model was made, what is stored, and where each part lives in the code. For the hosting side, see [DEPLOYMENT.md](DEPLOYMENT.md).

## From photo to result

```mermaid
flowchart TD
    P[Photo or sample] --> D[Read, rotate and shrink<br/>to 2048 px at most]
    D --> E{Could it be<br/>an eye photo?}
    E -->|no| N[Non-Ocular]
    E -->|yes| Q{Quality check}
    Q -->|Case A: good| M[Model]
    Q -->|Case B: fixable| H[Enhance] --> M
    Q -->|Case C: unusable| I[Inconclusive]
    M -->|nothing above 25%| I
    M -->|detections| R[Highest-scoring condition]
    N --> S[(Scan history)]
    I --> S
    R --> S
```

The flow is `screen_image` in `app/server.py`.

### 1. Could it be an eye photo?

`is_valid_ocular_image` rejects a picture when any of these is true:

- More than 40% of it is pure white, as in a document or diagram
- All three colour channels are nearly uniform (standard deviation under 12)
- It is almost black (average brightness under 15 of 255)

This check is basic. Other non-eye photos can pass it.

### 2. Is the quality good enough?

`app/image_enhancer.py` measures four things:

| Measure | How | Enhanced when | Rejected when, after enhancing |
|---|---|---|---|
| Brightness | Mean of LAB lightness | under 70 or over 190 | under 18 or over 242 |
| Contrast | Standard deviation of lightness | under 24 | under 14 |
| Sharpness | Variance of the Laplacian | under 30 | under 12 |
| Noise | Mean difference from a median filter | over 6.5 | not used |

Only the needed fixes are applied: a bilateral filter for noise, gamma correction for brightness, CLAHE for contrast and an unsharp mask for blur. Built-in samples skip this step.

If a good photo gives no detections, the model gets one more try on a brightened version with more contrast.

### 3. The model

`app/detector.py` runs `models/ocula.onnx` with ONNX Runtime on the processor. It fits the photo inside 640 × 640, ignores detections below 25%, and removes overlapping boxes (IoU above 0.7). The highest score becomes the result.

### 4. The PDF report

The report is built only when requested, and is not stored. It prints what the browser sends, so it is not proof of a scan.

## How the model was made

| | |
|---|---|
| Type | YOLOv8x object detector, starting from the pretrained `yolov8x.pt` |
| Conditions | Cataract, Conjunctivitis, Eyelid, Normal, Uveitis |
| Training | Google Colab, November 2025, Ultralytics 8.3.233 |
| Settings | 30 epochs, batch 8, 640 px, automatic optimizer, patience 10, seed 42 |
| Test result | 92.40% accuracy on 250 images. See the [README](../README.md#model-evaluation-metrics) |

The settings are saved inside `models/best.pt`. The training run itself is not in this repository, but this command repeats its main settings:

```bash
yolo detect train model=yolov8x.pt data=path/to/data.yaml epochs=30 batch=8 imgsz=640 patience=10 seed=42
```

### The dataset

`notebooks/dataset_preparation.ipynb` holds the preparation steps:

1. Create a label for each photo
2. Add altered copies of Uveitis photos (rotations and flips) until there are 500
3. Take up to 500 photos per condition
4. Split them into 75% training, 15% validation and 10% test

The photos are not in this repository, and their source and licence are not recorded here. Add those details before publishing results or reusing the data.

### What this means for the results

- **Boxes cover the whole photo** because the notebook creates labels that way. The model learned to name the photo, not to locate a problem.
- **The Uveitis score may be too optimistic.** The notebook adds altered copies before it splits the data, so versions of one photo can be in both the training and test sets. Splitting first would give a fairer score.
- **The scores are for the model alone,** on photos like its training data. They do not show how it performs on real patients.

### From training to the website

PyTorch is too large for the free hosting plan, so `scripts/export_onnx.py` converts `best.pt` to `ocula.onnx` without changing its weights. In 41 comparisons both gave the same condition, with confidence within 0.2 percentage points.

## What is stored

One row per completed scan, in the `scans` table (`database/schema.sql`):

| Column | Hosted site | On your computer |
|---|---|---|
| `id` | Number, counting up | Same |
| `timestamp` | UTC, such as `2026-12-27T14:03:54Z` | Local time |
| `filename` | Sample name, or "Uploaded image" | The real file name |
| `disease` | Result, including Inconclusive and Non-Ocular | Same |
| `confidence` | 0 to 100 | Same |
| `latency_ms` | Processing time | Same |
| `status` | `detected`, `inconclusive` or `non_ocular` | Same |
| `thumbnail` | Empty | A small copy of the photo |

Rows stay until deleted. To store file names and thumbnails on the hosted site, set `OCULA_STORE_UPLOAD_DETAILS=1`. Do not do that with photos of real people unless you have their permission and have checked the privacy law that applies.

## How it is protected

| Risk | Protection |
|---|---|
| Strangers opening the history | Password, a wait after 5 wrong attempts in a minute, sessions that end after 8 hours |
| Strangers reaching the database | The gateway accepts only a token that Vercel signs for this project's live site |
| Harmful uploads | Limits on file size and pixels, and only readable images are accepted |
| Heavy use | About 30 requests a minute per visitor |
| Other sites using the API or framing the pages | Blocked by browser security headers and origin rules |

Request limits are counted separately on each running copy of the app, so they slow abuse down but do not stop a determined attacker. More detail is in the [API security notes](API.md#security-notes).
