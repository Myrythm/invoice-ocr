from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from typing import Any

from app.models import OcrBlock

OcrSource = str | Any  # file path or BGR numpy array


class OcrOutput:
    def __init__(self, engine_name: str, blocks: list[OcrBlock], metadata: dict[str, Any] | None = None) -> None:
        self.engine_name = engine_name
        self.blocks = blocks
        self.metadata = metadata or {}

    @property
    def text(self) -> str:
        return "\n".join(block.text for block in self.blocks)


class OcrEngine:
    def run(self, file_path: Path) -> OcrOutput:
        raise NotImplementedError


class MockOcrEngine(OcrEngine):
    def run(self, file_path: Path) -> OcrOutput:
        sample = [
            "PT Contoh Industri Nusantara",
            "Invoice No INV-2026-0001",
            "Invoice Date 02/06/2026",
            "Due Date 16/06/2026",
            "PO No PO-7788",
            "NPWP 01.234.567.8-999.000",
            "Industrial OCR Pilot 2 1500000 3000000",
            "Subtotal IDR 3000000",
            "PPN IDR 330000",
            "Grand Total IDR 3330000",
        ]
        blocks = [OcrBlock(text=line, confidence=0.25) for line in sample]
        return OcrOutput(
            engine_name="mock",
            blocks=blocks,
            metadata={
                "source_file": file_path.name,
                "note": "Install the paddle extra and unset DOC_INTEL_USE_MOCK_OCR to run PaddleOCR.",
            },
        )


class PaddleOcrEngine(OcrEngine):
    def __init__(self, lang: str = "en", model_variant: str = "mobile") -> None:
        self.lang = lang
        # Accepted variants: "mobile" (fast, edge-friendly) or "server" (higher accuracy)
        self.model_variant = model_variant if model_variant in {"mobile", "server"} else "mobile"
        self._ocr = None

    def run(self, file_path: Path) -> OcrOutput:
        if self._ocr is None:
            try:
                # Workaround for Windows DLL conflict (WinError 127 shm.dll):
                # Import torch first so it loads its version of shared math/OpenMP libraries.
                try:
                    import torch
                except ImportError:
                    pass
                
                import paddle
                from paddleocr import PaddleOCR
            except Exception as exc:  # pragma: no cover - depends on optional runtime
                raise RuntimeError(f"PaddleOCR import failed. Real error: {exc}") from exc

            import os

            # Detect whether GPU is available.
            use_gpu = bool(
                paddle.device.is_compiled_with_cuda()
                and paddle.device.get_device().startswith("gpu")
            )

            if not use_gpu:
                # Force pure CPU mode to prevent the oneDNN/PIR crash on Windows:
                # "ConvertPirAttribute2RuntimeAttribute not support
                #  [pir::ArrayAttribute<pir::DoubleAttribute>]"
                # paddle.set_flags() alone is insufficient in paddlepaddle 3.3+;
                # we must also call paddle.set_device('cpu') and pass device='cpu'
                # to PaddleOCR so PaddleX skips oneDNN code paths entirely.
                paddle.set_device("cpu")

            # PP-OCRv5 notes (from PaddleOCR 3.6 source):
            #   - Detection:   always PP-OCRv5_server_det (no mobile det in v5)
            #   - Recognition: en_PP-OCRv5_mobile_rec (for lang="en")
            #                  PP-OCRv5_server_rec   (for lang="ch"/"chinese_cht"/"japan")
            #                  {lang}_PP-OCRv5_mobile_rec (for other supported langs)
            # The library resolves the correct model pair automatically via
            # ocr_version + lang, so we do NOT pass explicit model names here.
            # To actually use a lightweight mobile detection model, we must drop back to PP-OCRv4.
            ocr_version = "PP-OCRv4" if self.model_variant == "mobile" else "PP-OCRv5"

            device = "gpu" if use_gpu else "cpu"

            self._ocr = PaddleOCR(
                use_textline_orientation=False,
                use_doc_orientation_classify=False,
                use_doc_unwarping=False,
                text_det_limit_side_len=720,
                lang=self.lang,
                ocr_version=ocr_version,
                text_recognition_batch_size=32,
                device=device,
            )

            if not use_gpu:
                # PaddleX's device_type setter force-re-enables PIR
                # (paddlex/.../pp_option.py:186: os.environ["FLAGS_enable_pir_api"] = "1")
                # every time device is set to "cpu" or "gpu".
                # We must re-disable it here to prevent the oneDNN PIR crash.
                os.environ["FLAGS_enable_pir_api"] = "0"
                paddle.set_flags({"FLAGS_enable_pir_api": False})

        blocks: list[OcrBlock] = []
        page_count = 0
        for page_index, source in _iter_ocr_sources(file_path):
            page_count += 1
            raw = self._ocr.predict(source)
            blocks.extend(_parse_paddle_result(raw))
        return OcrOutput(
            engine_name=f"paddleocr:PP-OCRv5-{self.model_variant}:{self.lang}",
            blocks=blocks,
            metadata={
                "raw_pages": page_count,
                "model_variant": self.model_variant,
            },
        )


def build_ocr_engine(lang: str, use_mock: bool, model_variant: str = "mobile") -> OcrEngine:
    if use_mock:
        return MockOcrEngine()
    try:
        return PaddleOcrEngine(lang=lang, model_variant=model_variant)
    except RuntimeError:
        return MockOcrEngine()


def _iter_ocr_sources(file_path: Path) -> Iterator[tuple[int, OcrSource]]:
    if file_path.suffix.lower() != ".pdf":
        yield 1, str(file_path)
        return

    try:
        import fitz
    except ImportError as exc:  # pragma: no cover
        raise RuntimeError("PyMuPDF is required for PDF OCR. Run `uv sync --extra paddle`.") from exc

    doc = fitz.open(file_path)
    try:
        for page_index in range(doc.page_count):
            pixmap = doc.load_page(page_index).get_pixmap(matrix=fitz.Matrix(2, 2), alpha=False)
            yield page_index + 1, _pixmap_to_bgr(pixmap)
    finally:
        doc.close()


def _pixmap_to_bgr(pixmap: Any) -> Any:
    import cv2
    import numpy as np

    channels = pixmap.n
    image = np.frombuffer(pixmap.samples, dtype=np.uint8).reshape(pixmap.height, pixmap.width, channels)
    if channels == 4:
        return cv2.cvtColor(image, cv2.COLOR_RGBA2BGR)
    if channels == 3:
        return cv2.cvtColor(image, cv2.COLOR_RGB2BGR)
    return image


def _parse_paddle_result(raw: Any) -> list[OcrBlock]:
    blocks: list[OcrBlock] = []
    if not raw:
        return blocks

    for page in raw:
        if isinstance(page, dict) and "rec_texts" in page:
            texts = page.get("rec_texts") or []
            scores = page.get("rec_scores") or []
            for index, text in enumerate(texts):
                if not str(text).strip():
                    continue
                confidence = float(scores[index]) if index < len(scores) else 0.0
                blocks.append(OcrBlock(text=str(text), confidence=confidence))
            continue

        if not page:
            continue
        lines = page if isinstance(page, list) else [page]
        for line in lines:
            if not isinstance(line, (list, tuple)) or len(line) < 2:
                continue
            text_info = line[1]
            if isinstance(text_info, (list, tuple)) and text_info:
                text = str(text_info[0])
                confidence = float(text_info[1]) if len(text_info) > 1 else 0.0
            else:
                text = str(text_info)
                confidence = 0.0
            blocks.append(OcrBlock(text=text, confidence=confidence))
    return blocks
