from __future__ import annotations

from app.models import OcrBlock
from app.ocr.postprocess import apply_postprocess, correct_common_ocr_errors, normalize_whitespace


# ---------------------------------------------------------------------------
# correct_common_ocr_errors
# ---------------------------------------------------------------------------


class TestCorrectLToIInUppercaseContext:
    """Rule 1: l → I when a token contains uppercase + digit."""

    def test_corrects_l_to_I_in_invoice_number(self) -> None:
        assert correct_common_ocr_errors("Invoice number Rll9NQJ5-0004") == (
            "Invoice number RII9NQJ5-0004"
        )

    def test_corrects_single_l_in_mixed_token(self) -> None:
        assert correct_common_ocr_errors("Al3") == "AI3"

    def test_preserves_lowercase_l_in_normal_text(self) -> None:
        assert correct_common_ocr_errors("hello world") == "hello world"
        assert correct_common_ocr_errors("label") == "label"

    def test_preserves_l_in_all_lowercase_token(self) -> None:
        assert correct_common_ocr_errors("flannel") == "flannel"

    def test_preserves_l_in_all_uppercase_no_digit(self) -> None:
        # Token has uppercase but no digit, so l should stay as-is
        assert correct_common_ocr_errors("HEllo") == "HEllo"


class TestCorrectOTo0InNumericContext:
    """Rule 2: O → 0 in numeric tokens."""

    def test_corrects_O_to_0_in_numeric_context(self) -> None:
        assert correct_common_ocr_errors("1O000") == "10000"

    def test_corrects_O_to_0_in_dollar_amount(self) -> None:
        assert correct_common_ocr_errors("$2O.28") == "$20.28"

    def test_does_not_change_O_in_alpha_context(self) -> None:
        assert correct_common_ocr_errors("HELLO") == "HELLO"


class TestCorrect0ToOInAlphaContext:
    """Rule 3: 0 → O in purely-alpha tokens."""

    def test_corrects_0_to_O_in_alpha_word(self) -> None:
        assert correct_common_ocr_errors("HELL0") == "HELLO"

    def test_does_not_change_0_in_numeric_context(self) -> None:
        assert correct_common_ocr_errors("10000") == "10000"


class TestCorrect1ToLInWordContext:
    """Rule 4: 1 → l at non-leading positions in alpha tokens."""

    def test_corrects_1_to_l_in_word(self) -> None:
        assert correct_common_ocr_errors("he1lo") == "hello"

    def test_does_not_correct_leading_1(self) -> None:
        # Leading 1 should NOT be replaced
        assert correct_common_ocr_errors("1abc") == "1abc"

    def test_does_not_change_1_in_numeric_token(self) -> None:
        assert correct_common_ocr_errors("12345") == "12345"


class TestPipeToI:
    """Rule 5: | → I when surrounded by letters."""

    def test_pipe_surrounded_by_letters(self) -> None:
        assert correct_common_ocr_errors("HE|LO") == "HEILO"

    def test_pipe_not_surrounded_by_letters(self) -> None:
        assert correct_common_ocr_errors("| hello") == "| hello"


# ---------------------------------------------------------------------------
# normalize_whitespace
# ---------------------------------------------------------------------------


class TestNormalizeWhitespace:
    def test_normalizes_whitespace(self) -> None:
        assert normalize_whitespace("  hello   world  ") == "hello world"

    def test_collapses_tabs(self) -> None:
        assert normalize_whitespace("hello\t\tworld") == "hello world"

    def test_empty_string(self) -> None:
        assert normalize_whitespace("") == ""

    def test_only_whitespace(self) -> None:
        assert normalize_whitespace("   \t  ") == ""


# ---------------------------------------------------------------------------
# apply_postprocess
# ---------------------------------------------------------------------------


class TestApplyPostprocess:
    def test_apply_postprocess_returns_new_blocks(self) -> None:
        originals = [
            OcrBlock(text="Rll9NQJ5", confidence=0.95),
            OcrBlock(text="  hello   world  ", confidence=0.8),
        ]

        result = apply_postprocess(originals)

        # Originals are not mutated
        assert originals[0].text == "Rll9NQJ5"
        assert originals[1].text == "  hello   world  "

        # New blocks have corrected text
        assert result[0].text == "RII9NQJ5"
        assert result[1].text == "hello world"

    def test_empty_list(self) -> None:
        assert apply_postprocess([]) == []

    def test_preserves_block_count(self) -> None:
        blocks = [OcrBlock(text="a"), OcrBlock(text="b"), OcrBlock(text="c")]
        assert len(apply_postprocess(blocks)) == 3
