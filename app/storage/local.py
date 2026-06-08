from __future__ import annotations

import json
from pathlib import Path

from app.models import DocumentResult


class LocalDocumentStore:
    def __init__(self, upload_dir: Path, result_dir: Path) -> None:
        self.upload_dir = upload_dir
        self.result_dir = result_dir
        self.upload_dir.mkdir(parents=True, exist_ok=True)
        self.result_dir.mkdir(parents=True, exist_ok=True)

    def save_upload(self, document_id: str, filename: str, content: bytes) -> Path:
        safe_name = Path(filename).name.replace(" ", "_")
        path = self.upload_dir / f"{document_id}-{safe_name}"
        path.write_bytes(content)
        return path

    def save_result(self, result: DocumentResult) -> None:
        path = self.result_dir / f"{result.id}.json"
        path.write_text(result.model_dump_json(indent=2), encoding="utf-8")

    def load_result(self, document_id: str) -> DocumentResult | None:
        path = self.result_dir / f"{document_id}.json"
        if not path.exists():
            return None
        payload = json.loads(path.read_text(encoding="utf-8"))
        return DocumentResult.model_validate(payload)

    def list_results(self) -> list[DocumentResult]:
        results = []
        for path in sorted(self.result_dir.glob("*.json"), reverse=True):
            payload = json.loads(path.read_text(encoding="utf-8"))
            results.append(DocumentResult.model_validate(payload))
        return results
