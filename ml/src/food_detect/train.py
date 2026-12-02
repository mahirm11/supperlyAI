"""Train YOLOv8 on the food dataset.

Usage: python -m food_detect.train --epochs 50
"""
import argparse
import shutil

from ultralytics import YOLO

from food_detect.paths import FOOD_DATA_YAML, MODELS_DIR, RUNS_DIR


def train(base_model: str = "yolov8n.pt", epochs: int = 50, imgsz: int = 640):
    model = YOLO(base_model)  # pretrained weights; downloaded on first use
    results = model.train(
        data=str(FOOD_DATA_YAML),
        epochs=epochs,
        imgsz=imgsz,
        project=str(RUNS_DIR),
        name="food",
    )
    best = results.save_dir / "weights" / "best.pt"
    MODELS_DIR.mkdir(exist_ok=True)
    shutil.copy(best, MODELS_DIR / "food_best.pt")
    return MODELS_DIR / "food_best.pt"


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", default="yolov8n.pt")
    parser.add_argument("--epochs", type=int, default=50)
    parser.add_argument("--imgsz", type=int, default=640)
    args = parser.parse_args()
    print("Saved:", train(args.model, args.epochs, args.imgsz))
