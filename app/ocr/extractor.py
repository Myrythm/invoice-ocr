from __future__ import annotations

import re

from app.models import DocumentExtraction, ExtractedField, LineItem, OcrBlock, ValidationFinding

MONTH_NAMES = (
    "january|february|march|april|may|june|july|august|september|october|november|december"
    "|jan|feb|mar|apr|jun|jul|aug|sep|sept|oct|nov|dec"
)
DATE_VALUE = (
    rf"(?:(?:{MONTH_NAMES})\s+\d{{1,2}}(?:st|nd|rd|th)?,?\s+\d{{4}}"
    r"|\d{1,2}[\/\-.]\d{1,2}[\/\-.]\d{2,4}"
    r"|\d{4}[\-]\d{2}[\-]\d{2}"
    rf"|\d{{1,2}}\s+(?:{MONTH_NAMES})\s+\d{{4}})"
)
DATE_VALUE_RE = re.compile(DATE_VALUE, re.IGNORECASE)

MONEY_AMOUNT = r"[0-9][0-9,.]*"
MONEY_LINE_RE = re.compile(
    rf"^\s*(?:\$|€|£|Rp\.?)?\s*({MONEY_AMOUNT})\s*(USD|IDR|EUR|GBP)?\s*$",
    re.IGNORECASE,
)
CURRENCY_FIRST_RE = re.compile(
    rf"\b(USD|IDR|EUR|GBP)\s+({MONEY_AMOUNT})\b",
    re.IGNORECASE,
)

INVOICE_NUMBER_RE = re.compile(
    r"\binvoice\s*(?:number|no|#)\s*[:\s]*([A-Za-z0-9][A-Za-z0-9\-\/]{2,})",
    re.IGNORECASE,
)
INV_NO_RE = re.compile(
    r"\b(?:inv|invoice)\s*(?:no|#)\s*[:\.\s]+([A-Za-z0-9][A-Za-z0-9\-\/]{2,})",
    re.IGNORECASE,
)
PO_RE = re.compile(
    r"\b(?:PO|Purchase\s+Order)\s*(?:No\.?|Number|#)?\s*[:\s]*([A-Za-z0-9][A-Za-z0-9\-\/]{2,})",
    re.IGNORECASE,
)
TAX_ID_RE = re.compile(
    r"(?:npwp|tax\s*id|vat\s*id|ein)\s*(?:is)?\s*[:\s]*([0-9][0-9A-Z.\-]{7,})",
    re.IGNORECASE,
)

VENDOR_SKIP_RE = re.compile(
    r"^(invoice|bill\s+to|bill\s+from|ship\s+to|sold\s+by|remit\s+to|pay\s+online"
    r"|amount\s+due|description|qty|unit\s+price|payment\s+info|from|date|due|total"
    r"|subtotal|tax|ppn|vat|grand\s+total|bank|account|swift|routing|important)$",
    re.IGNORECASE,
)
VENDOR_COMPANY_RE = re.compile(
    r"\b(inc\.?|llc|ltd\.?|pt\b|cv\b|ud\b|gmbh|corp\.?|co\.?"
    r"|s\.?a\.?|b\.?v\.?|pte|sdn|bhd|tbk"
    r"|technology|nusantara|industri|enterprise|group|solutions|services)\b",
    re.IGNORECASE,
)
VENDOR_ADDRESS_RE = re.compile(
    r"(?:^\d+\s+\w+\s+(?:street|st|avenue|ave|drive|dr|road|rd|blvd|lane|ln|suite|ste)\b"
    r"|\b(?:california|new york|los angeles|indonesia|united states)\b"
    r"|\b\d{5}\b"
    r"|@|https?://|www\.)",
    re.IGNORECASE,
)

SUMMARY_LABELS = frozenset(
    {
        "subtotal",
        "sub total",
        "total",
        "grand total",
        "amount due",
        "tax",
        "vat",
        "ppn",
        "qty",
        "unit price",
        "amount",
        "description",
    }
)
QTY_RE = re.compile(r"^\d+$")

# --- Fuzzy label matching helpers ---

_LABEL_ALIAS: dict[str, re.Pattern[str]] = {
    "subtotal": re.compile(r"^\s*sub[\s\-]?tot(?:al|a[l1])?\s*[:.]?\s*$", re.IGNORECASE),
    "total": re.compile(r"^\s*tot(?:al|a[l1])?\s*[:.]?\s*$", re.IGNORECASE),
    "grand total": re.compile(r"^\s*grand[\s\-]?tot(?:al|a[l1])?\s*[:.]?\s*$", re.IGNORECASE),
    "amount due": re.compile(r"^\s*amount[\s\-]?due\s*[:.]?\s*$", re.IGNORECASE),
    "tax": re.compile(r"^\s*tax\s*[:.]?\s*$", re.IGNORECASE),
    "vat": re.compile(r"^\s*vat\s*[:.]?\s*$", re.IGNORECASE),
    "ppn": re.compile(r"^\s*ppn\s*[:.]?\s*$", re.IGNORECASE),
}


def _fuzzy_label_match(line: str, labels: tuple[str, ...]) -> bool:
    """Check whether *line* is (or starts with) one of *labels*, tolerating
    common OCR noise such as extra whitespace, hyphens, colons, and
    character-level substitutions (e.g. 'Tota1' for 'Total')."""
    normalized = line.lower().strip().rstrip(":.")
    # Exact / prefix match (fast path)
    if any(normalized == label or normalized.startswith(f"{label} ") for label in labels):
        return True
    # Fuzzy alias patterns
    for label in labels:
        pattern = _LABEL_ALIAS.get(label)
        if pattern and pattern.match(line):
            return True
        # Also try prefix: label + remaining chars (for "Subtotal $20")
        if normalized.startswith(label.replace(" ", "")):
            return True
    return False


def extract_fields(blocks: list[OcrBlock]) -> DocumentExtraction:
    text = "\n".join(block.text for block in blocks)
    lines = _lines(text)
    extraction = DocumentExtraction()

    extraction.vendor_name = _extract_vendor(lines)
    extraction.invoice_number = _extract_invoice_number(text)
    extraction.invoice_date = _extract_labeled_date(
        lines,
        (
            re.compile(rf"\bdate\s+of\s+issue\b[\s:\-]*({DATE_VALUE})?", re.IGNORECASE),
            re.compile(rf"\binvoice\s+date\b[\s:\-]*({DATE_VALUE})?", re.IGNORECASE),
            re.compile(rf"\bissue\s+date\b[\s:\-]*({DATE_VALUE})?", re.IGNORECASE),
            re.compile(rf"\bdate\b[\s:\-]*({DATE_VALUE})", re.IGNORECASE),
        ),
    )
    extraction.due_date = _extract_labeled_date(
        lines,
        (
            re.compile(rf"\bdate\s+due\b[\s:\-]*({DATE_VALUE})?", re.IGNORECASE),
            re.compile(rf"\bdue\s+date\b[\s:\-]*({DATE_VALUE})?", re.IGNORECASE),
            re.compile(rf"\bpayment\s+due\b[\s:\-]*({DATE_VALUE})?", re.IGNORECASE),
        ),
    )

    po_match = PO_RE.search(text)
    if po_match:
        extraction.purchase_order = ExtractedField(
            value=po_match.group(1),
            confidence=0.6,
            source_text=po_match.group(0),
        )

    tax_match = TAX_ID_RE.search(text)
    if tax_match:
        extraction.tax_id = ExtractedField(
            value=tax_match.group(1).rstrip(".,;"),
            confidence=0.6,
            source_text=tax_match.group(0),
        )

    subtotal, sub_currency, sub_source = _extract_amount_label(lines, ("subtotal",))
    if subtotal:
        extraction.subtotal = ExtractedField(value=subtotal, confidence=0.65, source_text=sub_source)
        if sub_currency:
            extraction.currency = ExtractedField(value=sub_currency, confidence=0.55, source_text=sub_source)

    tax_amount, tax_currency, tax_source = _extract_amount_label(lines, ("tax", "vat", "ppn"))
    if tax_amount:
        extraction.tax = ExtractedField(value=tax_amount, confidence=0.65, source_text=tax_source)
        if tax_currency and not extraction.currency.value:
            extraction.currency = ExtractedField(value=tax_currency, confidence=0.55, source_text=tax_source)

    total, total_currency, total_source = _extract_amount_label(
        lines,
        ("grand total", "total", "amount due"),
    )
    if total:
        extraction.total = ExtractedField(value=total, confidence=0.7, source_text=total_source)
        if total_currency and not extraction.currency.value:
            extraction.currency = ExtractedField(value=total_currency, confidence=0.55, source_text=total_source)

    if not extraction.currency.value:
        extraction.currency = _extract_currency_hint(text)

    extraction.line_items = extract_line_items(text)

    # Blend OCR machine confidence with heuristic confidence
    for attr_name in extraction.model_fields.keys():
        if attr_name == "line_items":
            for item in extraction.line_items:
                _blend_line_item_confidence(item, blocks)
            continue
        
        field = getattr(extraction, attr_name)
        if isinstance(field, ExtractedField):
            _blend_ocr_confidence(field, blocks)

    return extraction


def _blend_ocr_confidence(field: ExtractedField, blocks: list[OcrBlock]) -> None:
    if not field.value or not field.source_text or field.confidence == 0.0:
        return

    source_lower = field.source_text.lower()
    matched_confs = []
    
    # Try exact or partial matches between OCR blocks and the source text
    for b in blocks:
        b_text = b.text.lower()
        if b_text in source_lower or source_lower in b_text:
            if len(b_text) > 1: # Ignore tiny 1-char noise matches if possible
                matched_confs.append(b.confidence)
                
    if matched_confs:
        avg_ocr = sum(matched_confs) / len(matched_confs)
        field.confidence = round(field.confidence * avg_ocr, 3)
    else:
        # Penalize if not found in blocks
        field.confidence = round(field.confidence * 0.9, 3)


def _blend_line_item_confidence(item: LineItem, blocks: list[OcrBlock]) -> None:
    if item.confidence == 0.0:
        return
        
    matched_confs = []
    # Match based on description or amount
    targets = []
    if item.description:
        targets.append(item.description.lower())
    if item.amount:
        targets.append(item.amount.lower())
        
    for target in targets:
        for b in blocks:
            b_text = b.text.lower()
            if b_text in target or target in b_text:
                if len(b_text) > 1:
                    matched_confs.append(b.confidence)
                    
    if matched_confs:
        avg_ocr = sum(matched_confs) / len(matched_confs)
        item.confidence = round(item.confidence * avg_ocr, 3)
    else:
        item.confidence = round(item.confidence * 0.9, 3)


def _lines(text: str) -> list[str]:
    return [line.strip() for line in text.splitlines() if line.strip()]


def _extract_vendor(lines: list[str], max_scan_lines: int = 15) -> ExtractedField:
    """Detect vendor / company name from the first *max_scan_lines* lines.

    Heuristics:
    - Lines containing company suffixes (Inc., Ltd, PT, …) score highest.
    - Earlier lines get a small positional bonus.
    - Lines that look like addresses, emails, URLs, or known field labels
      are skipped.
    """
    best_line: str | None = None
    best_score = 0.0

    scan = lines[:max_scan_lines]
    for index, line in enumerate(scan):
        if VENDOR_SKIP_RE.match(line):
            continue
        if VENDOR_ADDRESS_RE.search(line):
            continue
        if len(line) < 3 or line[0].isdigit():
            continue

        score = 0.35
        if VENDOR_COMPANY_RE.search(line):
            score = 0.8
        elif len(line) >= 8 and line[0].isupper():
            score = 0.5

        # Positional bonus: earlier lines are more likely to be the vendor
        position_bonus = max(0.0, 0.1 * (1.0 - index / max(len(scan), 1)))
        score += position_bonus

        if score > best_score:
            best_score = score
            best_line = line

    if best_line:
        return ExtractedField(value=best_line[:120], confidence=min(best_score, 1.0), source_text=best_line)
    return ExtractedField()


def _extract_invoice_number(text: str) -> ExtractedField:
    for pattern in (INVOICE_NUMBER_RE, INV_NO_RE):
        match = pattern.search(text)
        if match:
            return ExtractedField(
                value=match.group(1),
                confidence=0.7,
                source_text=match.group(0),
            )
    return ExtractedField()


def _extract_labeled_date(lines: list[str], label_patterns: tuple[re.Pattern[str], ...]) -> ExtractedField:
    for index, line in enumerate(lines):
        for pattern in label_patterns:
            match = pattern.search(line)
            if not match:
                continue

            inline = match.group(match.lastindex) if match.lastindex else None
            if inline and DATE_VALUE_RE.fullmatch(inline.strip()):
                return ExtractedField(value=inline.strip(), confidence=0.7, source_text=line)

            for offset in (1, 2):
                if index + offset >= len(lines):
                    break
                candidate = lines[index + offset]
                date_match = DATE_VALUE_RE.search(candidate)
                if date_match:
                    value = date_match.group(0)
                    source = f"{line}\n{candidate}"
                    return ExtractedField(value=value, confidence=0.7, source_text=source)
    return ExtractedField()


def _extract_amount_label(
    lines: list[str],
    labels: tuple[str, ...],
) -> tuple[str | None, str | None, str | None]:
    ordered_labels = sorted(labels, key=len, reverse=True)

    for index, line in enumerate(lines):
        if not _fuzzy_label_match(line, ordered_labels):
            continue

        same_line = _parse_money_from_text(line)
        if same_line and not _line_is_label_only(line, ordered_labels):
            amount, currency = same_line
            return _normalize_amount(amount), currency, line

        for offset in range(1, 4):
            if index + offset >= len(lines):
                break
            next_line = lines[index + offset]
            if _is_summary_label(next_line):
                break
            parsed = _parse_money_from_text(next_line)
            if parsed:
                amount, currency = parsed
                source = f"{line}\n{next_line}"
                return _normalize_amount(amount), currency, source

    return None, None, None


def _line_is_label_only(line: str, labels: tuple[str, ...]) -> bool:
    normalized = line.lower().strip()
    if normalized in labels:
        return True
    for label in labels:
        if normalized.startswith(f"{label} "):
            remainder = normalized[len(label) :].strip(" :-\t")
            return not remainder or not any(char.isdigit() for char in remainder)
    return False


def _is_summary_label(line: str) -> bool:
    normalized = line.lower().strip().rstrip(":.")
    return normalized in SUMMARY_LABELS or any(
        p.match(line) for p in _LABEL_ALIAS.values()
    )


def _parse_money_from_text(text: str) -> tuple[str, str | None] | None:
    currency_first = CURRENCY_FIRST_RE.search(text)
    if currency_first:
        return currency_first.group(2).strip(), currency_first.group(1).upper()

    line_match = MONEY_LINE_RE.match(text.strip())
    if line_match:
        amount = line_match.group(1).strip()
        currency = line_match.group(2)
        return amount, currency.upper() if currency else None

    symbol_match = re.search(rf"(?:\$|€|£)\s*({MONEY_AMOUNT})", text)
    if symbol_match:
        trailing = re.search(r"\b(USD|IDR|EUR|GBP)\b", text, re.IGNORECASE)
        currency = trailing.group(1).upper() if trailing else None
        return symbol_match.group(1).strip(), currency

    return None


def _normalize_amount(amount: str) -> str:
    cleaned = amount.replace("$", "").replace("€", "").replace("£", "").strip()
    if "," in cleaned and "." in cleaned:
        if cleaned.rfind(",") > cleaned.rfind("."):
            cleaned = cleaned.replace(".", "").replace(",", ".")
        else:
            cleaned = cleaned.replace(",", "")
    else:
        cleaned = cleaned.replace(",", "")
    return cleaned


def _extract_currency_hint(text: str) -> ExtractedField:
    match = re.search(r"\b(USD|IDR|EUR|GBP)\b", text, re.IGNORECASE)
    if match:
        return ExtractedField(value=match.group(1).upper(), confidence=0.5, source_text=match.group(0))
    if "$" in text:
        return ExtractedField(value="USD", confidence=0.4, source_text="$")
    return ExtractedField()


def extract_line_items(text: str) -> list[LineItem]:
    """Text-only line item extraction (no bounding-box info)."""
    lines = _lines(text)
    items: list[LineItem] = []

    money = MONEY_AMOUNT
    single_line = re.compile(
        rf"^(.+?)[ \t]+([0-9]+(?:[,.][0-9]+)?)[ \t]+(\$?{money})[ \t]+(\$?{money})\s*$",
        re.IGNORECASE,
    )
    for line in lines:
        if _is_summary_label(line):
            continue
        match = single_line.match(line)
        if not match:
            continue
        items.append(
            LineItem(
                description=match.group(1).strip(),
                quantity=match.group(2),
                unit_price=_normalize_amount(match.group(3)),
                amount=_normalize_amount(match.group(4)),
                confidence=0.55,
            )
        )

    if not items:
        items.extend(_extract_multiline_line_items(lines))

    return items[:50]


def _extract_multiline_line_items(lines: list[str]) -> list[LineItem]:
    items: list[LineItem] = []
    index = 0

    while index < len(lines):
        if not QTY_RE.match(lines[index]):
            index += 1
            continue

        quantity = lines[index]
        if index + 2 >= len(lines):
            break

        unit_parsed = _parse_money_from_text(lines[index + 1])
        amount_parsed = _parse_money_from_text(lines[index + 2])
        if not unit_parsed or not amount_parsed:
            index += 1
            continue

        unit_price, _ = unit_parsed
        amount, _ = amount_parsed

        description_parts: list[str] = []
        cursor = index + 3
        while cursor < len(lines):
            candidate = lines[cursor]
            lower = candidate.lower()
            if _is_summary_label(candidate):
                break
            if QTY_RE.match(candidate):
                break
            parsed_money = _parse_money_from_text(candidate)
            if parsed_money and parsed_money[0] == amount and cursor + 1 < len(lines):
                if _is_summary_label(lines[cursor + 1]):
                    break
            if parsed_money and not description_parts:
                break
            if not parsed_money:
                description_parts.append(candidate)
            cursor += 1

        description = " ".join(description_parts).strip() or None
        items.append(
            LineItem(
                description=description,
                quantity=quantity,
                unit_price=_normalize_amount(unit_price),
                amount=_normalize_amount(amount),
                confidence=0.55,
            )
        )
        index = cursor

    return items


def validate_extraction(extraction: DocumentExtraction) -> list[ValidationFinding]:
    findings: list[ValidationFinding] = []
    required_fields = {
        "vendor_name": extraction.vendor_name.value,
        "invoice_number": extraction.invoice_number.value,
        "invoice_date": extraction.invoice_date.value,
        "total": extraction.total.value,
    }
    for name, value in required_fields.items():
        if not value:
            findings.append(
                ValidationFinding(
                    severity="warning",
                    message=f"Required field is missing: {name.replace('_', ' ')}",
                )
            )

    if not extraction.line_items:
        findings.append(
            ValidationFinding(
                severity="info",
                message="No line items were detected. Use table recognition or manual review for item-level validation.",
            )
        )

    if extraction.total.value and extraction.subtotal.value and extraction.tax.value:
        try:
            # Parse values to floats
            subtotal_val = float(extraction.subtotal.value)
            tax_val = float(extraction.tax.value)
            total_val = float(extraction.total.value)
            
            # Check if subtotal + tax = total (with small tolerance for floating point)
            if abs((subtotal_val + tax_val) - total_val) < 0.05:
                # Math adds up! Boost confidence.
                extraction.subtotal.confidence = min(1.0, extraction.subtotal.confidence + 0.15)
                extraction.tax.confidence = min(1.0, extraction.tax.confidence + 0.15)
                extraction.total.confidence = min(1.0, extraction.total.confidence + 0.15)
                
                findings.append(
                    ValidationFinding(
                        severity="info",
                        message="Numeric reconciliation successful: Subtotal + Tax = Total.",
                    )
                )
            else:
                findings.append(
                    ValidationFinding(
                        severity="warning",
                        message=f"Numeric reconciliation failed: Subtotal ({subtotal_val}) + Tax ({tax_val}) != Total ({total_val}).",
                    )
                )
        except ValueError:
            findings.append(
                ValidationFinding(
                    severity="warning",
                    message="Could not parse subtotal, tax, or total as numbers for reconciliation.",
                )
            )

    return findings
