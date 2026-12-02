"""Shared project paths, so scripts and notebooks agree on locations."""
from pathlib import Path

ML_DIR = Path(__file__).resolve().parents[2]
DATASETS_DIR = ML_DIR / "datasets"
MODELS_DIR = ML_DIR / "models"
RUNS_DIR = ML_DIR / "runs"
FOOD_DATA_YAML = DATASETS_DIR / "food" / "food.yaml"
