from app.models import OcrBlock
from app.ocr.engine import _parse_paddle_result


def test_parse_paddle_v3_page_result() -> None:
    raw = [
        {
            "rec_texts": ["Invoice No INV-2026-0001", "Total IDR 3330000"],
            "rec_scores": [0.95, 0.88],
        }
    ]

    blocks = _parse_paddle_result(raw)

    assert len(blocks) == 2
    assert blocks[0].text == "Invoice No INV-2026-0001"
    assert blocks[0].confidence == 0.95
    assert blocks[1].text == "Total IDR 3330000"


def test_parse_paddle_v2_line_result() -> None:
    raw = [
        [
            [[[0, 0], [100, 0], [100, 20], [0, 20]], ("Hello", 0.9)],
            [[[0, 30], [120, 30], [120, 50], [0, 50]], ("World", 0.8)],
        ]
    ]

    blocks = _parse_paddle_result(raw)

    assert [block.text for block in blocks] == ["Hello", "World"]
