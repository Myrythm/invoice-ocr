from __future__ import annotations

from pathlib import Path
from uuid import uuid4

from fastapi import BackgroundTasks, FastAPI, File, HTTPException, UploadFile
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles

from app.config import get_settings
from app.models import DocumentResult
from app.ocr.engine import build_ocr_engine
from app.ocr.extractor import extract_fields, validate_extraction
from app.ocr.postprocess import apply_postprocess
from app.storage.local import LocalDocumentStore

settings = get_settings()
store = LocalDocumentStore(settings.upload_dir, settings.result_dir)
ocr_engine = build_ocr_engine(settings.ocr_lang, settings.use_mock_ocr, settings.ocr_model_variant)

app = FastAPI(title="Paddle Document Intelligence", version="0.1.0")
app.mount("/static", StaticFiles(directory=Path(__file__).parent / "static"), name="static")


@app.get("/")
def index() -> FileResponse:
    return FileResponse(Path(__file__).parent / "static" / "index.html")


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok", "ocr_engine": ocr_engine.__class__.__name__}


@app.get("/api/documents")
def list_documents() -> list[DocumentResult]:
    return store.list_results()


@app.post("/api/documents")
async def upload_document(background_tasks: BackgroundTasks, file: UploadFile = File(...)) -> DocumentResult:
    import time
    start_time = time.time()
    
    content = await file.read()
    if not content:
        raise HTTPException(status_code=400, detail="Uploaded file is empty.")

    document_id = uuid4().hex
    result = DocumentResult(id=document_id, filename=file.filename or "document")
    upload_path = store.save_upload(document_id, result.filename, content)
    result.metadata["upload_path"] = str(upload_path)
    
    upload_elapsed = time.time() - start_time
    result.metadata["upload_time_seconds"] = round(upload_elapsed, 4)
    print(f"[Upload Time] Document {document_id} ({result.filename}) uploaded and saved in {upload_elapsed:.4f} seconds.")
    
    store.save_result(result)

    background_tasks.add_task(process_document, document_id, upload_path)
    return result


@app.get("/api/documents/{document_id}")
def get_document(document_id: str) -> DocumentResult:
    result = store.load_result(document_id)
    if result is None:
        raise HTTPException(status_code=404, detail="Document not found.")
    return result


@app.get("/api/documents/{document_id}/preview", response_class=Response, response_model=None)
def get_document_preview(document_id: str, page: int = 1) -> FileResponse | Response:
    result = store.load_result(document_id)
    if result is None:
        raise HTTPException(status_code=404, detail="Document not found.")
    upload_path = result.metadata.get("upload_path")
    if not upload_path or not Path(upload_path).exists():
        raise HTTPException(status_code=404, detail="File not found.")

    path = Path(upload_path)
    if path.suffix.lower() != ".pdf":
        return FileResponse(upload_path, media_type="image/png")

    try:
        import fitz
    except ImportError:
        raise HTTPException(status_code=500, detail="PyMuPDF is required for PDF preview.")

    import io
    doc = fitz.open(path)
    try:
        page_index = max(0, min(page - 1, doc.page_count - 1))
        pixmap = doc.load_page(page_index).get_pixmap(matrix=fitz.Matrix(1.5, 1.5))
        buf = pixmap.tobytes("png")
    finally:
        doc.close()
    return Response(content=buf, media_type="image/png")


@app.get("/api/documents/{document_id}/file")
def get_document_file(document_id: str) -> FileResponse:
    result = store.load_result(document_id)
    if result is None:
        raise HTTPException(status_code=404, detail="Document not found.")
    upload_path = result.metadata.get("upload_path")
    if not upload_path or not Path(upload_path).exists():
        raise HTTPException(status_code=404, detail="File not found.")
    return FileResponse(upload_path)


@app.put("/api/documents/{document_id}")
def update_document(document_id: str, payload: dict) -> DocumentResult:
    result = store.load_result(document_id)
    if result is None:
        raise HTTPException(status_code=404, detail="Document not found.")

    if "extraction" in payload:
        ext_data = payload["extraction"]
        for key, val in ext_data.items():
            if key == "line_items":
                from app.models import LineItem
                result.extraction.line_items = [LineItem.model_validate(item) for item in val]
            elif hasattr(result.extraction, key):
                field = getattr(result.extraction, key)
                if isinstance(val, dict):
                    field.value = val.get("value", field.value)
                    field.confidence = val.get("confidence", field.confidence)
                else:
                    field.value = val
                    field.confidence = 1.0

    if "metadata" in payload:
        result.metadata.update(payload["metadata"])

    result.touch()
    store.save_result(result)
    return result



def process_document(document_id: str, upload_path: Path) -> None:
    import time
    start_time = time.time()
    
    result = store.load_result(document_id)
    if result is None:
        return

    try:
        result.status = "processing"
        result.touch()
        store.save_result(result)

        ocr_output = ocr_engine.run(upload_path)
        corrected_blocks = apply_postprocess(ocr_output.blocks)
        extraction = extract_fields(corrected_blocks)
        
        elapsed = time.time() - start_time
        result.metadata["processing_time_seconds"] = round(elapsed, 2)
        print(f"[Upload / Process Time] Document {document_id} ({result.filename}) processed in {elapsed:.2f} seconds.")
        
        result.status = "completed"
        result.ocr_engine = ocr_output.engine_name
        result.blocks = corrected_blocks
        result.raw_text = "\n".join(block.text for block in corrected_blocks)
        result.extraction = extraction
        result.findings = validate_extraction(extraction)
        result.metadata.update(ocr_output.metadata)
    except Exception as exc:
        result.status = "failed"
        result.error = str(exc)
        elapsed = time.time() - start_time
        print(f"[Upload / Process Time] Document {document_id} failed after {elapsed:.2f} seconds. Error: {exc}")
    finally:
        result.touch()
        store.save_result(result)
