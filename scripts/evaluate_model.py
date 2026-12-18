import sys
from pathlib import Path
from PIL import Image
from ultralytics import YOLO
from sklearn.metrics import accuracy_score, precision_score, recall_score, f1_score, confusion_matrix, classification_report

# -----------------------------
# Paths (Resolved relative to project root)
# -----------------------------
ROOT_DIR = Path(__file__).resolve().parent.parent
MODEL_PATH = ROOT_DIR / "models" / "best.pt"

# Prefer full 250-image test split from dataset (10% test split), fallback to sample Testing dir
F_TEST_DIR = ROOT_DIR / "data" / "Dataset_original" / "f_dataset" / "test" / "images"
F_LABEL_DIR = ROOT_DIR / "data" / "Dataset_original" / "f_dataset" / "test" / "labels"

if F_TEST_DIR.exists() and any(F_TEST_DIR.iterdir()):
    TEST_DIR = F_TEST_DIR
    LABEL_DIR = F_LABEL_DIR
else:
    TEST_DIR = ROOT_DIR / "data" / "Dataset_original" / "Testing"
    LABEL_DIR = ROOT_DIR / "data" / "Dataset_original" / "Labels2"

# -----------------------------
# Class definitions (5 classes)
# -----------------------------
CLASS_NAMES = {
    0: "Cataract",
    1: "Conjunctivitis",
    2: "Eyelid issue",
    3: "Normal",
    4: "Uveitis"
}

# -----------------------------
# Verify paths
# -----------------------------
if not MODEL_PATH.exists():
    raise FileNotFoundError(f"Model file not found at: {MODEL_PATH}")
if not TEST_DIR.exists():
    raise FileNotFoundError(f"Testing directory not found at: {TEST_DIR}")
if not LABEL_DIR.exists():
    raise FileNotFoundError(f"Labels directory not found at: {LABEL_DIR}")

# -----------------------------
# Load YOLO model
# -----------------------------
print("==============================================================")
print(f"Loading YOLO Model from: {MODEL_PATH.name}")
print("==============================================================")
model = YOLO(str(MODEL_PATH))

y_true = []
y_pred = []
results_table = []
missing_labels = []
invalid_labels = []

# -----------------------------
# Discover test images
# -----------------------------
image_files = sorted(
    [p for p in TEST_DIR.iterdir() if p.suffix.lower() in [".jpg", ".jpeg", ".png"]]
)
print(f"Found {len(image_files)} test images in {TEST_DIR.name}.\n")

# -----------------------------
# Evaluate each image
# -----------------------------
for image_path in image_files:
    label_path = LABEL_DIR / f"{image_path.stem}.txt"

    if not label_path.exists():
        print(f"[MISSING LABEL] {image_path.name} -> {label_path.name} not found")
        missing_labels.append(image_path.name)
        continue

    with open(label_path, "r", encoding="utf-8") as f:
        line = f.readline().strip()

    if not line:
        print(f"[EMPTY LABEL] {image_path.name} -> {label_path.name} is empty")
        invalid_labels.append(image_path.name)
        continue

    try:
        actual_class = int(line.split()[0])
        if actual_class not in CLASS_NAMES:
            print(f"[INVALID CLASS ID] {image_path.name} -> class {actual_class} not in 0..4")
            invalid_labels.append(image_path.name)
            continue
    except ValueError:
        print(f"[MALFORMED LABEL] {image_path.name} -> cannot parse class from: {line}")
        invalid_labels.append(image_path.name)
        continue

    # Predict using PIL Image to preserve true RGB color channels
    pil_img = Image.open(image_path).convert("RGB")
    results = model.predict(source=pil_img, conf=0.25, verbose=False)
    result = results[0]

    # Highest-confidence detection
    if result.boxes is not None and len(result.boxes) > 0:
        best_index = result.boxes.conf.argmax().item()
        predicted_class = int(result.boxes.cls[best_index].item())
        confidence = float(result.boxes.conf[best_index].item())
    else:
        # Explicit No Detection category (NEVER default to Normal)
        predicted_class = -1
        confidence = 0.0

    y_true.append(actual_class)
    y_pred.append(predicted_class)

    actual_name = CLASS_NAMES.get(actual_class, f"Class {actual_class}")
    predicted_name = CLASS_NAMES.get(predicted_class, "No Detection")
    correct = (actual_class == predicted_class)

    results_table.append({
        "image": image_path.name,
        "actual": actual_name,
        "predicted": predicted_name,
        "confidence": confidence,
        "correct": correct
    })

    status_icon = "✓" if correct else "✗"
    conf_str = f"{confidence:.1%}" if confidence > 0 else "0.0%"
    print(f"{status_icon} {image_path.name:18s} | Actual: {actual_name:14s} | Pred: {predicted_name:14s} | Conf: {conf_str}")

# -----------------------------
# Evaluation Summary & Metrics
# -----------------------------
print("\n" + "=" * 65)
print("              MODEL EVALUATION METRICS REPORT")
print("=" * 65)

total_evaluated = len(y_true)
no_detection_count = sum(1 for p in y_pred if p == -1)

if total_evaluated > 0:
    # Accuracy: exact match between actual and predicted (no-detection is treated as incorrect)
    accuracy = accuracy_score(y_true, y_pred)

    # Precision, Recall, F1 for the 5 defined classes
    precision = precision_score(y_true, y_pred, labels=[0, 1, 2, 3, 4], average="weighted", zero_division=0)
    recall = recall_score(y_true, y_pred, labels=[0, 1, 2, 3, 4], average="weighted", zero_division=0)
    f1 = f1_score(y_true, y_pred, labels=[0, 1, 2, 3, 4], average="weighted", zero_division=0)

    print(f"Total Test Images Evaluated: {total_evaluated}")
    print(f"Valid Detections:           {total_evaluated - no_detection_count}")
    print(f"No Detections (pred = -1):   {no_detection_count}")
    if missing_labels:
        print(f"Skipped (Missing Label):     {len(missing_labels)}")
    if invalid_labels:
        print(f"Skipped (Invalid Label):     {len(invalid_labels)}")

    print("-" * 65)
    print(f"Overall Accuracy   : {accuracy * 100:.2f}%")
    print(f"Weighted Precision  : {precision * 100:.2f}%")
    print(f"Weighted Recall     : {recall * 100:.2f}%")
    print(f"Weighted F1-Score   : {f1 * 100:.2f}%")
    print("-" * 65)

    print("\nDetailed Classification Report:")
    print(classification_report(
        y_true,
        y_pred,
        labels=[0, 1, 2, 3, 4],
        target_names=[CLASS_NAMES[i] for i in range(5)],
        zero_division=0
    ))

    # Explicit Confusion Matrix Table with "No Detection" column
    print("\nConfusion Matrix (Rows = Ground Truth, Columns = Predicted):")
    header = f"{'Actual Class':<16} | " + " | ".join(f"{CLASS_NAMES[i]:<14}" for i in range(5)) + f" | {'No Detection':<12}"
    print(header)
    print("-" * len(header))

    for actual_idx in range(5):
        row_counts = []
        for pred_idx in range(5):
            count = sum(1 for a, p in zip(y_true, y_pred) if a == actual_idx and p == pred_idx)
            row_counts.append(f"{count:^14}")
        no_det = sum(1 for a, p in zip(y_true, y_pred) if a == actual_idx and p == -1)
        row_str = f"{CLASS_NAMES[actual_idx]:<16} | " + " | ".join(row_counts) + f" | {no_det:^12}"
        print(row_str)

    print("=" * 65)
else:
    print("No valid test images were evaluated.")
