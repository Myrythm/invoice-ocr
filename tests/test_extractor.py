from app.models import OcrBlock
from app.ocr.extractor import extract_fields, validate_extraction, _fuzzy_label_match


def test_extracts_invoice_fields_from_ocr_text() -> None:
    blocks = [
        OcrBlock(text="PT Alpha Supply"),
        OcrBlock(text="Invoice No INV-12345"),
        OcrBlock(text="Invoice Date 02/06/2026"),
        OcrBlock(text="PO No PO-9988"),
        OcrBlock(text="Subtotal IDR 1000000"),
        OcrBlock(text="PPN IDR 110000"),
        OcrBlock(text="Grand Total IDR 1110000"),
    ]

    extraction = extract_fields(blocks)

    assert extraction.vendor_name.value == "PT Alpha Supply"
    assert extraction.invoice_number.value == "INV-12345"
    assert extraction.purchase_order.value == "PO-9988"
    assert extraction.total.value == "1110000"


def test_validation_flags_missing_required_fields() -> None:
    extraction = extract_fields([OcrBlock(text="Only a random line")])

    findings = validate_extraction(extraction)

    assert any("invoice number" in finding.message for finding in findings)
    assert any("total" in finding.message for finding in findings)


def test_extracts_heygen_style_invoice() -> None:
    blocks = [
        OcrBlock(text="Invoice"),
        OcrBlock(text="HeyGen"),
        OcrBlock(text="Invoice number RII9NQJ5-0004"),
        OcrBlock(text="Date of issue"),
        OcrBlock(text="May 19, 2026"),
        OcrBlock(text="Date due"),
        OcrBlock(text="May 19, 2026"),
        OcrBlock(text="HeyGen Technology Inc."),
        OcrBlock(text="Thank you for our terms incorporated by reference."),
        OcrBlock(text="Qty"),
        OcrBlock(text="Unit price"),
        OcrBlock(text="Amount"),
        OcrBlock(text="Description"),
        OcrBlock(text="169"),
        OcrBlock(text="$0.12"),
        OcrBlock(text="$20.28"),
        OcrBlock(text="LiveAvatar - Starter"),
        OcrBlock(text="May 7-May 19, 2026"),
        OcrBlock(text="$20.28"),
        OcrBlock(text="Subtotal"),
        OcrBlock(text="$20.28"),
        OcrBlock(text="Total"),
        OcrBlock(text="$20.28 USD"),
        OcrBlock(text="Our EIN is 38-4235881."),
    ]

    extraction = extract_fields(blocks)

    assert extraction.vendor_name.value == "HeyGen Technology Inc."
    assert extraction.invoice_number.value == "RII9NQJ5-0004"
    assert extraction.invoice_date.value == "May 19, 2026"
    assert extraction.due_date.value == "May 19, 2026"
    assert extraction.purchase_order.value is None
    assert extraction.subtotal.value == "20.28"
    assert extraction.total.value == "20.28"
    assert extraction.currency.value == "USD"
    assert extraction.tax_id.value == "38-4235881"
    assert len(extraction.line_items) == 1
    assert extraction.line_items[0].description == "LiveAvatar - Starter May 7-May 19, 2026"
    assert extraction.line_items[0].quantity == "169"
    assert extraction.line_items[0].unit_price == "0.12"
    assert extraction.line_items[0].amount == "20.28"

    findings = validate_extraction(extraction)
    assert not any("invoice date" in finding.message for finding in findings)
    assert not any("total" in finding.message and "missing" in finding.message for finding in findings)


# --- Fuzzy label matching ---


def test_fuzzy_label_subtotal_variations() -> None:
    assert _fuzzy_label_match("Subtotal", ("subtotal",))
    assert _fuzzy_label_match("Sub total", ("subtotal",))
    assert _fuzzy_label_match("SUBTOTAL:", ("subtotal",))
    assert _fuzzy_label_match("sub-total", ("subtotal",))
    assert _fuzzy_label_match("Subtotal $20.28", ("subtotal",))


def test_fuzzy_label_total_with_ocr_noise() -> None:
    assert _fuzzy_label_match("Tota1", ("total",))
    assert _fuzzy_label_match("Grand Total:", ("grand total",))
    assert _fuzzy_label_match("grand-total", ("grand total",))


def test_fuzzy_label_does_not_match_unrelated() -> None:
    assert not _fuzzy_label_match("HeyGen Technology", ("subtotal",))
    assert not _fuzzy_label_match("Invoice No INV-123", ("total",))


# --- Vendor detection ---


def test_vendor_prefers_early_company_line() -> None:
    """Vendor name at line 2 should beat a company name at line 30."""
    blocks = [
        OcrBlock(text="Invoice"),
        OcrBlock(text="Acme Corp."),
        OcrBlock(text="Invoice No INV-999"),
        OcrBlock(text="Some other long text here for filler purposes"),
    ]
    extraction = extract_fields(blocks)
    assert extraction.vendor_name.value == "Acme Corp."


def test_vendor_skips_address_lines() -> None:
    blocks = [
        OcrBlock(text="Invoice"),
        OcrBlock(text="PT Maju Jaya"),
        OcrBlock(text="12130 Millennium Drive"),
        OcrBlock(text="Los Angeles, California 90094"),
        OcrBlock(text="support@company.com"),
    ]
    extraction = extract_fields(blocks)
    assert extraction.vendor_name.value == "PT Maju Jaya"


# --- Date parsing ---


def test_date_inline_with_label() -> None:
    """When label and date are on the same line, extract the date inline."""
    blocks = [
        OcrBlock(text="Some Company Inc."),
        OcrBlock(text="Invoice Date 15/03/2026"),
        OcrBlock(text="Due Date 30/03/2026"),
    ]
    extraction = extract_fields(blocks)
    assert extraction.invoice_date.value == "15/03/2026"
    assert extraction.due_date.value == "30/03/2026"


def test_date_iso_format() -> None:
    blocks = [
        OcrBlock(text="Some Company Inc."),
        OcrBlock(text="Invoice Date"),
        OcrBlock(text="2026-06-02"),
    ]
    extraction = extract_fields(blocks)
    assert extraction.invoice_date.value == "2026-06-02"


def test_date_ordinal_format() -> None:
    blocks = [
        OcrBlock(text="Some Company Inc."),
        OcrBlock(text="Invoice Date"),
        OcrBlock(text="May 19th, 2026"),
    ]
    extraction = extract_fields(blocks)
    assert extraction.invoice_date.value == "May 19th, 2026"


def test_date_dd_mmm_yyyy_format() -> None:
    blocks = [
        OcrBlock(text="Some Company Inc."),
        OcrBlock(text="Date of issue"),
        OcrBlock(text="02 Jun 2026"),
    ]
    extraction = extract_fields(blocks)
    assert extraction.invoice_date.value == "02 Jun 2026"





# --- Amount due edge case ---


def test_amount_due_without_value_does_not_break_total() -> None:
    """'Amount due' label appearing after total without its own value."""
    blocks = [
        OcrBlock(text="Some Company Inc."),
        OcrBlock(text="Total"),
        OcrBlock(text="$100.00 USD"),
        OcrBlock(text="Amount due"),
    ]
    extraction = extract_fields(blocks)
    assert extraction.total.value == "100.00"

