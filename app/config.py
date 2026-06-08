from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

# Fix OpenMP duplicate library conflict hang on Windows CPU builds (must be set before paddle loads).
os.environ["KMP_DUPLICATE_LIB_OK"] = "TRUE"
# Increase OpenMP threads to speed up PaddlePaddle CPU inference when MKLDNN is disabled
os.environ["OMP_NUM_THREADS"] = str(min(4, os.cpu_count() or 4))

# Avoid oneDNN/PIR runtime issues on Windows CPU builds (must be set before paddle loads).
# PIR (Program IR) executor has a known crash on Windows CPU with oneDNN array attributes:
#   "ConvertPirAttribute2RuntimeAttribute not support [pir::ArrayAttribute<pir::DoubleAttribute>]"
#
# Root cause chain:
#   1. PaddleX defaults to mkldnn run-mode on CPU (ENABLE_MKLDNN_BYDEFAULT=True)
#   2. PaddleX force-enables PIR when device_type is set to "cpu" or "gpu"
#      (paddlex/.../pp_option.py device_type setter: os.environ["FLAGS_enable_pir_api"] = "1")
#   3. PIR + oneDNN combination crashes in PaddlePaddle 3.x on Windows CPU
#
# Fix: disable mkldnn at the PaddleX level AND set Paddle flags before import.
os.environ.setdefault("PADDLE_PDX_ENABLE_MKLDNN_BYDEFAULT", "0")
os.environ.setdefault("FLAGS_use_mkldnn", "0")
os.environ.setdefault("FLAGS_use_onednn", "0")
os.environ.setdefault("FLAGS_enable_pir_api", "0")


@dataclass(frozen=True)
class Settings:
    data_dir: Path
    ocr_lang: str
    use_mock_ocr: bool
    # PP-OCRv5 model variant: "mobile" (default, faster) or "server" (more accurate)
    ocr_model_variant: str

    @property
    def upload_dir(self) -> Path:
        return self.data_dir / "uploads"

    @property
    def result_dir(self) -> Path:
        return self.data_dir / "results"


def get_settings() -> Settings:
    data_dir = Path(os.getenv("DATA_DIR", "data"))
    use_mock_ocr = os.getenv("USE_MOCK_OCR", "false").lower() in {
        "1",
        "true",
        "yes",
    }
    # Accepted values: "mobile" (default) or "server"
    ocr_model_variant = os.getenv("OCR_MODEL_VARIANT", "mobile").lower().strip()
    if ocr_model_variant not in {"mobile", "server"}:
        ocr_model_variant = "mobile"
    return Settings(
        data_dir=data_dir,
        ocr_lang=os.getenv("OCR_LANG", "en"),
        use_mock_ocr=use_mock_ocr,
        ocr_model_variant=ocr_model_variant,
    )
