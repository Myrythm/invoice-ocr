# Invoice OCR — Agent Guide

## Commands

```bash
# Install (choose extras as needed)
uv sync                          # minimal (mock OCR only)
uv sync --extra dev              # with test deps
uv sync --extra paddle --extra dev  # full stack (CPU)

# Dev server (mock mode)
USE_MOCK_OCR=true uv run uvicorn app.main:app --reload --host 127.0.0.1 --port 8000

# Tests (single file or focused)
uv run pytest
uv run pytest tests/test_extractor.py -xvs
uv run pytest tests/test_extractor.py::test_line_items_spatial_grouping -xvs

# Docker (mock OCR only)
docker build -t invoice-ocr .
docker run -p 8000:8000 invoice-ocr
```

## Env vars

Despite `.env.example` / README previously using `DOC_INTEL_*` names, **`config.py` reads unprefixed names**:

| Env var | Default | Notes |
|---------|---------|-------|
| `DATA_DIR` | `data` | Upload/result storage root |
| `USE_MOCK_OCR` | `false` | `"true"` → skip PaddleOCR |
| `OCR_LANG` | `en` | |
| `OCR_MODEL_VARIANT` | `mobile` | `"mobile"` or `"server"` |

`.env` is auto-loaded by uvicorn with `[standard]` extras; test fixtures use `monkeypatch` with unprefixed names.

## Gotchas

- **GPU**: Auto-detected at runtime. Install `paddlepaddle-gpu>=2.6.0` manually (`uv pip install`) if you have CUDA; the code picks it up automatically.
- **PaddleOCR model variant**: `"mobile"` drops back to PP-OCRv4 (PP-OCRv5 has no light detection model). `"server"` uses PP-OCRv5 throughout.
- **Windows CPU crash prevention** (`app/config.py:7-26`): OpenMP, oneDNN, PIR, and PaddleX MKLDNN flags must be set before `paddle` is imported. Additionally, `engine.py` re-disables PIR after PaddleOCR init because PaddleX force-re-enables it.
- **Config uses unprefixed env vars**: `.env.example` and `config.py` both use unprefixed `DATA_DIR`, `USE_MOCK_OCR`, `OCR_LANG`, `OCR_MODEL_VARIANT`.
- **Mock OCR** (`MockOcrEngine`): always returns the same hard-coded invoice data (PT Contoh Industri Nusantara, INV-2026-0001, etc.)

## Architecture

```
app/main.py              FastAPI app, routes, background processing
app/config.py            Frozen dataclass + env-read settings
app/models.py            Pydantic schemas (DocumentResult, extraction, etc.)
app/ocr/engine.py        OcrEngine abstraction; MockOcrEngine + PaddleOcrEngine
app/ocr/extractor.py     Rule-based field extraction + validation findings
app/ocr/postprocess.py   OCR char corrections (l→I, O→0, pipe→I, etc.)
app/ocr/vl_engine.py     Experimental PaddleOCR-VL integration
app/storage/local.py     JSON-file document store (data/uploads/, data/results/)
app/static/              Vanilla HTML/JS/CSS dashboard
tests/                   pytest tests (API, extractor, engine, postprocess)
```

- Upload → background task: OCR → postprocess → extract → validate → save JSON.
- Results persisted as individual JSON files in `data/results/<id>.json`.
- No database needed in MVP mode.

## Tests

pytest with `pythonpath = ["."]` so imports work from repo root. API tests reload `app.main` inside each test to pick up monkeypatched env vars. No external services required for unit tests.

## OCR post-processing rules

`app/ocr/postprocess.py` applies token-level corrections:
1. `l` → `I` in tokens with uppercase + digit (e.g., `Rll9NQJ5` → `RII9NQJ5`)
2. `O` → `0` in numeric tokens (`1O000` → `10000`)
3. `0` → `O` in alpha-only tokens (`HELL0` → `HELLO`)
4. `1` → `l` at non-leading positions in alpha tokens (`he1lo` → `hello`)
5. `|` → `I` when surrounded by letters
