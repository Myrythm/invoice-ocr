# Invoice OCR

Industrial document intelligence starter for testing PaddleOCR on invoices, purchase orders, delivery orders, and other operational documents.

## Features

- **FastAPI backend** — upload, OCR processing, and result API with background task pipeline.
- **OCR adapters** — PaddleOCR (PP-OCRv4 mobile / PP-OCRv5 server) when available, mock OCR when dependencies are not installed.
- **Rule-based field extraction** — vendor name, invoice number, dates, PO, NPWP/tax ID, currency, subtotal, tax, total, and line items.
- **OCR post-processing** — automatic character-level corrections for common OCR errors (`l`→`I`, `O`→`0`, etc.).
- **Validation engine** — missing field warnings, numeric reconciliation (subtotal + tax = total), and confidence blending with OCR scores.
- **Browser dashboard** — upload documents, view processing status, review extracted fields, findings, and raw OCR text.
- **Local file storage** — JSON-based persistence for MVP.

## Quick Start

### Mock OCR (no PaddleOCR dependency needed)

```powershell
uv sync --extra dev
$env:USE_MOCK_OCR="true"
uv run uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

Open http://127.0.0.1:8000 in your browser.

Mock mode returns hard-coded invoice data (PT Contoh Industri Nusantara, INV-2026-0001) — useful for validating the upload flow and dashboard before installing the full OCR stack.

### With PaddleOCR

```powershell
uv sync --extra paddle --extra dev
$env:USE_MOCK_OCR="false"
uv run uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

## Environment Variables

Copy `.env.example` to `.env` and adjust as needed. The app reads **unprefixed** names:

| Variable | Default | Description |
|----------|---------|-------------|
| `DATA_DIR` | `data` | Root directory for uploads and results |
| `USE_MOCK_OCR` | `false` | Set to `true` to skip PaddleOCR and use mock data |
| `OCR_LANG` | `en` | PaddleOCR language code |
| `OCR_MODEL_VARIANT` | `mobile` | `"mobile"` (PP-OCRv4, faster) or `"server"` (PP-OCRv5, more accurate) |

`.env` is auto-loaded by uvicorn via the `[standard]` extra.

### Model Variants

| Variant | OCR Version | Speed | Accuracy | Best For |
|---------|-------------|-------|----------|----------|
| `mobile` | PP-OCRv4 | ✅ Faster | Good | Standard documents, edge deployment |
| `server` | PP-OCRv5 | Slower | ✅ Higher | Complex layouts, noisy scans |

> **Note:** PP-OCRv5 does not have a lightweight mobile detection model, so `"mobile"` falls back to PP-OCRv4 for both detection and recognition.

## API Endpoints

| Method | Path | Description |
|--------|------|-------------|
| `GET` | `/` | Browser dashboard |
| `GET` | `/api/health` | Health check (returns active OCR engine) |
| `GET` | `/api/documents` | List all processed documents |
| `POST` | `/api/documents` | Upload a document (multipart file) |
| `GET` | `/api/documents/{id}` | Get document result |
| `PUT` | `/api/documents/{id}` | Update extracted fields (manual correction) |
| `GET` | `/api/documents/{id}/preview` | Get document preview image (PNG) |
| `GET` | `/api/documents/{id}/file` | Download original uploaded file |

### Upload Example

```powershell
curl.exe -F "file=@sample-invoice.png" http://127.0.0.1:8000/api/documents
```

## Processing Pipeline

```
Upload → Save file → Background task:
  ┌─────────────────────────────────────────────────┐
  │  OCR (PaddleOCR / Mock)                         │
  │    ↓                                            │
  │  Post-processing (character-level corrections)  │
  │    ↓                                            │
  │  Field extraction (regex + heuristic rules)     │
  │    ↓                                            │
  │  Confidence blending (heuristic × OCR scores)   │
  │    ↓                                            │
  │  Validation (missing fields, reconciliation)    │
  │    ↓                                            │
  │  Save JSON result                               │
  └─────────────────────────────────────────────────┘
```

### Extracted Fields

- Vendor name, invoice number, invoice date, due date
- Purchase order number, tax ID (NPWP)
- Currency, subtotal, tax/VAT/PPN, grand total
- Line items (description, quantity, unit price, amount)

### OCR Post-Processing Rules

| Rule | Example | Description |
|------|---------|-------------|
| `l` → `I` | `Rll9NQJ5` → `RII9NQJ5` | In tokens with uppercase + digit context |
| `O` → `0` | `1O000` → `10000` | In numeric tokens |
| `0` → `O` | `HELL0` → `HELLO` | In alpha-only tokens |
| `1` → `l` | `he1lo` → `hello` | Non-leading position in alpha tokens |
| `\|` → `I` | `H\|GH` → `HIGH` | Pipe surrounded by letters |

## Project Structure

```
paddle-doc-intel/
├── app/
│   ├── main.py                FastAPI app, routes, background processing
│   ├── config.py              Settings + Windows CPU crash prevention flags
│   ├── models.py              Pydantic schemas (DocumentResult, extraction)
│   ├── ocr/
│   │   ├── engine.py          OcrEngine abstraction (Mock + PaddleOCR)
│   │   ├── extractor.py       Rule-based field extraction + validation
│   │   └── postprocess.py     OCR character-level corrections
│   ├── storage/
│   │   └── local.py           JSON-file document store
│   └── static/
│       ├── index.html         Dashboard HTML
│       ├── app.js             Dashboard logic
│       └── styles.css         Dashboard styles
├── data/
│   ├── uploads/               Uploaded document files
│   └── results/               JSON extraction results
├── tests/
│   ├── test_api.py            API integration tests
│   ├── test_extractor.py      Field extraction tests
│   ├── test_ocr_engine.py     OCR engine/parser tests
│   └── test_postprocess.py    Post-processing tests
├── .env.example               Environment variable template
├── Dockerfile                 Container build (mock OCR)
├── pyproject.toml             Project config (uv/hatch)
└── AGENTS.md                  AI agent development guide
```

## Testing

```powershell
# Run all tests
uv run pytest

# Run a specific test file
uv run pytest tests/test_extractor.py -xvs

# Run a single test
uv run pytest tests/test_extractor.py::test_line_items_spatial_grouping -xvs
```

Tests use `pythonpath = ["."]` so imports work from the repo root. API tests reload `app.main` to pick up monkeypatched env vars. No external services are required.

## Docker (Mock OCR Only)

Build and run the container locally:

```powershell
docker build -t invoice-ocr .
docker run -p 8000:8000 invoice-ocr
```

## GPU Support

GPU is auto-detected at runtime. If you have CUDA available, install the GPU version of PaddlePaddle:

```powershell
uv pip install paddlepaddle-gpu>=2.6.0
```

The code picks it up automatically — no configuration changes needed.

## Windows CPU Notes

PaddlePaddle 3.x on Windows CPU has a known crash when PIR (Program IR) executor runs alongside oneDNN:

```
ConvertPirAttribute2RuntimeAttribute not support [pir::ArrayAttribute<pir::DoubleAttribute>]
```

This is handled automatically via flags in `app/config.py` (must load before PaddlePaddle is imported):

- `PADDLE_PDX_ENABLE_MKLDNN_BYDEFAULT=0` — prevents PaddleX from defaulting to mkldnn mode
- `FLAGS_use_mkldnn=0` / `FLAGS_use_onednn=0` — disables oneDNN at the Paddle level
- `FLAGS_enable_pir_api=0` — disables PIR executor

Additionally, `app/ocr/engine.py` re-disables PIR after PaddleOCR initialization because PaddleX's internal code force-re-enables it.

## Production Roadmap

1. Replace local JSON storage with PostgreSQL tables.
2. Replace FastAPI background tasks with Redis Queue or Celery.
3. Replace local upload storage with MinIO/S3.
4. Add PDF page rendering and PP-Structure table/layout parsing.
5. Add human review audit trail and correction feedback dataset.
6. Track field-level accuracy, character error rate, latency, and manual correction rate.
