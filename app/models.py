from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Literal

from pydantic import BaseModel, Field


class OcrBlock(BaseModel):
    text: str
    confidence: float = 0.0


class ExtractedField(BaseModel):
    value: str | None = None
    confidence: float = 0.0
    source_text: str | None = None


class LineItem(BaseModel):
    description: str | None = None
    quantity: str | None = None
    unit_price: str | None = None
    amount: str | None = None
    confidence: float = 0.0


class DocumentExtraction(BaseModel):
    vendor_name: ExtractedField = Field(default_factory=ExtractedField)
    invoice_number: ExtractedField = Field(default_factory=ExtractedField)
    invoice_date: ExtractedField = Field(default_factory=ExtractedField)
    due_date: ExtractedField = Field(default_factory=ExtractedField)
    purchase_order: ExtractedField = Field(default_factory=ExtractedField)
    tax_id: ExtractedField = Field(default_factory=ExtractedField)
    currency: ExtractedField = Field(default_factory=ExtractedField)
    subtotal: ExtractedField = Field(default_factory=ExtractedField)
    tax: ExtractedField = Field(default_factory=ExtractedField)
    total: ExtractedField = Field(default_factory=ExtractedField)
    line_items: list[LineItem] = Field(default_factory=list)


class ValidationFinding(BaseModel):
    severity: Literal["info", "warning", "error"]
    message: str


class DocumentResult(BaseModel):
    id: str
    filename: str
    status: Literal["queued", "processing", "completed", "failed"] = "queued"
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    ocr_engine: str | None = None
    raw_text: str = ""
    blocks: list[OcrBlock] = Field(default_factory=list)
    extraction: DocumentExtraction = Field(default_factory=DocumentExtraction)
    findings: list[ValidationFinding] = Field(default_factory=list)
    error: str | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)

    def touch(self) -> None:
        self.updated_at = datetime.now(timezone.utc)
