# ML: food detection (YOLOv8)

## Setup
    python -m venv .venv && source .venv/bin/activate
    pip install -e ml          # run from repo root; makes `food_detect` importable

## Layout
Set to correspond to how YOLOv8 expects structure
- `datasets/food/`: images/{train,val}, labels/{train,val}, `food.yaml`
- `src/food_detect/`: `paths.py`, `train.py`, `predict.py`
- `notebooks/`: experiments (`import food_detect` works after setup)
- `models/`: trained weights (`food_best.pt`)
- `runs/`: Ultralytics training output (git-ignored)

## Labels
One `.txt` per image, same filename. Each line: `class_id x_center y_center width height`,
all normalized 0–1.

## Commands
    python -m food_detect.train --epochs 50
    python -m food_detect.predict some_image.jpg
