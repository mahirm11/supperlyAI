# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project status

SupperlyAI is in its earliest stage. Almost every directory holds only a `.gitkeep`, and `README.md`, `requirements.txt` and `.gitignore` are empty. The only real code is the ML exploration notebook `ml/notebooks/01_yolo_baseline.ipynb`. There is no build system, linter, test runner or app entry point yet. Don't make up commands for them; add them here once they exist.

## Layout (intended roles)

- `ml/`: food recognition work
  - `notebooks/`: numbered experiments (`NN_topic.ipynb`)
  - `src/`: reusable Python code pulled out of notebooks
  - `datasets/`, `models/`: local data and weights (large files; keep them out of git once `.gitignore` is filled in)
- `backend/`, `frontend/`: application tiers, not started
- `tests/`: top-level test directory, empty
- `docs/`: project docs, empty

## ML work so far

`01_yolo_baseline.ipynb` evaluates a **pretrained Ultralytics YOLO** object detector on food images from two sources: **dining hall** food and **outside** food. It asks which food items the pretrained model recognizes or misses, how results differ between the two sources, and whether custom training or extra models will be needed. So far the notebook contains only the objective and the imports (`ultralytics`, `torch`, `PIL`, `matplotlib`).

## Environment

- ML notebook: Python 3.14 `.venv` (the notebook kernel is ".venv (3.14.0)").
- Backend: Python 3.15 in a root `.venv` (create with `python3 -m venv .venv`).
- PyTorch is the CPU build (`2.15.0+cpu`), so CUDA isn't available. Plan for CPU inference and training speed.
- Root `requirements.txt` belongs to the ML work (at least `ultralytics`, `torch`, `pillow`, `matplotlib`).
- Backend dependencies go in `backend/requirements.txt` (runtime) and `backend/requirements-dev.txt` (tests). Install with `pip install -r backend/requirements-dev.txt`.

## Git workflow
- Create feature branches from `develop` (e.g. `feature/nutrition-logging`).
- Open pull requests into `develop`, never directly into `main`.
- Don't commit or push; the developer handles git.

## Planned stack
- Backend: FastAPI (Python) in `backend/`
- Frontend: React + TypeScript in `frontend/`
- Database: Supabase
- Nutrition data: USDA FoodData Central API (called only from the backend)

## Secrets and shared files
- The API key lives in `backend/.env` (gitignored). Variable names are in `backend/.env.example`.
- Never read, print or log `.env` contents. Never put keys in frontend code.
- Ask before editing shared files: `.gitignore`, the root `requirements.txt`, anything in `ml/`.
