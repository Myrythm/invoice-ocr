import importlib

from fastapi.testclient import TestClient


def test_upload_document_runs_mock_pipeline(monkeypatch, tmp_path) -> None:
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    monkeypatch.setenv("USE_MOCK_OCR", "true")

    main = importlib.import_module("app.main")
    main = importlib.reload(main)

    client = TestClient(main.app)
    response = client.post(
        "/api/documents",
        files={"file": ("invoice.png", b"fake image bytes", "image/png")},
    )

    assert response.status_code == 200
    document_id = response.json()["id"]

    result = client.get(f"/api/documents/{document_id}")

    assert result.status_code == 200
    payload = result.json()
    assert payload["status"] == "completed"
    assert payload["ocr_engine"] == "mock"
    assert payload["extraction"]["invoice_number"]["value"] == "INV-2026-0001"


def test_update_document(monkeypatch, tmp_path) -> None:
    monkeypatch.setenv("DOC_INTEL_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("DOC_INTEL_USE_MOCK_OCR", "true")

    main = importlib.import_module("app.main")
    main = importlib.reload(main)

    client = TestClient(main.app)
    upload_resp = client.post(
        "/api/documents",
        files={"file": ("invoice.png", b"fake image bytes", "image/png")},
    )
    doc_id = upload_resp.json()["id"]

    update_payload = {
        "extraction": {
            "invoice_number": {
                "value": "INV-NEW-9999",
                "confidence": 1.0
            },
            "line_items": [
                {
                    "description": "Custom Line",
                    "quantity": "2",
                    "unit_price": "500",
                    "amount": "1000",
                    "confidence": 0.95
                }
            ]
        },
        "metadata": {
            "verified": True
        }
    }

    put_resp = client.put(f"/api/documents/{doc_id}", json=update_payload)
    assert put_resp.status_code == 200
    
    get_resp = client.get(f"/api/documents/{doc_id}")
    assert get_resp.status_code == 200
    payload = get_resp.json()
    assert payload["extraction"]["invoice_number"]["value"] == "INV-NEW-9999"
    assert payload["extraction"]["invoice_number"]["confidence"] == 1.0
    assert payload["extraction"]["line_items"][0]["description"] == "Custom Line"
    assert payload["metadata"]["verified"] is True

