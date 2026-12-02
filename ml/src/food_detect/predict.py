"""Run a YOLOv8 model on an image.

Usage: python -m food_detect.predict path/to/image.jpg [--model yolov8n.pt]
"""
import argparse

from ultralytics import YOLO

from food_detect.paths import MODELS_DIR


def predict(image, model_path=MODELS_DIR / "food_best.pt", conf: float = 0.25):
    model = YOLO(str(model_path))
    result = model(image, conf=conf)[0]
    return [
        {"label": result.names[int(box.cls)], "confidence": float(box.conf),
         "box_xyxy": [float(v) for v in box.xyxy[0]]}
        for box in result.boxes
    ]


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("image")
    parser.add_argument("--model", default=str(MODELS_DIR / "food_best.pt"))
    parser.add_argument("--conf", type=float, default=0.25)
    args = parser.parse_args()
    for detection in predict(args.image, args.model, args.conf):
        print(detection)
