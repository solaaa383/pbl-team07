"""T-013 / NFR-002: validate test-image counts and label consistency."""
import csv
from collections import Counter
from pathlib import Path
import re
import cv2

ROOT = Path(__file__).resolve().parent


def validate():
    with (ROOT / "labels.csv").open(encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    if len(rows) != 30:
        raise ValueError(f"Expected 30 labels; got {len(rows)}")
    filenames = [r["filename"] for r in rows]
    if len(set(filenames)) != 30:
        raise ValueError("Duplicate image filenames in labels.csv")
    actual = {p.name for p in ROOT.iterdir() if p.is_file() and p.suffix.lower() in {".jpg", ".jpeg", ".png", ".bmp", ".webp", ".heic", ".tif", ".tiff"}}
    if actual != set(filenames):
        raise ValueError(f"Image/label mismatch: missing={set(filenames)-actual}, extra={actual-set(filenames)}")
    counts = Counter()
    sides = Counter()
    for row in rows:
        label = int(row["label"])
        side = row["handedness"]
        name = row["filename"]
        if label not in range(6) or side not in {"left", "right"}:
            raise ValueError(f"Invalid label or handedness: {row}")
        if not re.fullmatch(rf"gesture_{label}_{side}_[0-9]{{2}}\.jpg", name):
            raise ValueError(f"Filename/label mismatch: {name}")
        frame = cv2.imread(str(ROOT / name), cv2.IMREAD_COLOR)
        if frame is None or frame.ndim != 3 or frame.shape[2] != 3:
            raise ValueError(f"Unreadable image: {name}")
        counts[label] += 1
        sides[label, side] += 1
    for label in range(6):
        if counts[label] != 5 or not sides[label, "left"] or not sides[label, "right"]:
            raise ValueError(f"Invalid class distribution: {label}")
        print(f"label={label}: {counts[label]} images (left={sides[label, 'left']}, right={sides[label, 'right']})")
    print("OK: 30 images, 30 matching labels, 5 images per class; all images readable.")


if __name__ == "__main__":
    validate()
