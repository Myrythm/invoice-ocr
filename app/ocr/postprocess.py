from __future__ import annotations

import re

from app.models import OcrBlock


def correct_common_ocr_errors(text: str) -> str:
    """Fix common OCR character substitution errors contextually.

    Processes the input text token-by-token (split on whitespace) and applies
    the following corrections:

    1. ``l`` → ``I`` in uppercase/digit contexts (e.g. ``Rll9NQJ5`` → ``RII9NQJ5``).
    2. ``O`` → ``0`` in numeric contexts (e.g. ``1O000`` → ``10000``).
    3. ``0`` → ``O`` in purely-alpha contexts (e.g. ``HELL0`` → ``HELLO``).
    4. ``1`` → ``l`` in word contexts at non-leading positions.
    5. ``|`` → ``I`` when surrounded by letters.
    """
    tokens = text.split(" ")
    corrected: list[str] = []

    for token in tokens:
        token = _correct_token(token)
        corrected.append(token)

    result = " ".join(corrected)

    # Normalize pipe surrounded by letters → I  (operates on full string so
    # it can span across token boundaries that were already joined).
    result = re.sub(r"(?<=[A-Za-z])\|(?=[A-Za-z])", "I", result)

    return result


def _correct_token(token: str) -> str:
    """Apply per-token OCR corrections.

    Non-alphanumeric leading/trailing characters (like ``$``, ``-``, etc.) are
    stripped before analysis and re-attached afterwards so that ``$2O.28``
    is correctly handled as ``$20.28``.
    """
    # Split token into sub-parts separated by common punctuation so that
    # compound tokens like ``RII9NQJ5-0004`` are handled piece-by-piece.
    parts = re.split(r"([^A-Za-z0-9lOI|]+)", token)
    return "".join(_correct_fragment(p) for p in parts)


def _correct_fragment(fragment: str) -> str:
    """Correct a single alphanumeric fragment."""
    if not fragment or not re.search(r"[A-Za-z0-9]", fragment):
        return fragment

    has_upper = bool(re.search(r"[A-Z]", fragment))
    has_digit = bool(re.search(r"[0-9]", fragment))
    has_lower_l = "l" in fragment

    # Rule 1: l → I in ID/code-like tokens (contains uppercase AND digit)
    if has_upper and has_digit and has_lower_l:
        fragment = fragment.replace("l", "I")

    # Rule 2: O → 0 in numeric context
    # If the fragment is all digits except for 'O', replace O → 0.
    stripped_o = fragment.replace("O", "")
    if "O" in fragment and len(fragment) >= 2 and stripped_o.isdigit() and len(stripped_o) > 0:
        fragment = fragment.replace("O", "0")

    # Rule 3: 0 → O in alpha context
    # If the fragment is all alpha except for '0', replace 0 → O.
    stripped_zero = fragment.replace("0", "")
    if "0" in fragment and len(fragment) >= 2 and stripped_zero.isalpha() and len(stripped_zero) > 0:
        fragment = fragment.replace("0", "O")

    # Rule 4: 1 → l in word context at non-leading positions
    # If the fragment is all alpha except for '1' appearing after position 0.
    if "1" in fragment and len(fragment) >= 2:
        stripped_one = fragment.replace("1", "")
        if stripped_one.isalpha() and len(stripped_one) > 0 and fragment[0] != "1":
            fragment = fragment.replace("1", "l")

    return fragment


def normalize_whitespace(text: str) -> str:
    """Collapse multiple spaces/tabs into a single space and strip edges.

    Returns:
        The cleaned text with normalised whitespace.
    """
    return re.sub(r"[ \t]+", " ", text).strip()


def apply_postprocess(blocks: list[OcrBlock]) -> list[OcrBlock]:
    """Apply OCR post-processing corrections to a list of blocks.

    Each block's ``.text`` is run through :func:`correct_common_ocr_errors` and
    :func:`normalize_whitespace`.  Original blocks are **not** mutated; new
    copies are returned with the corrected text and all other fields preserved.
    """
    result: list[OcrBlock] = []
    for block in blocks:
        corrected = normalize_whitespace(correct_common_ocr_errors(block.text))
        result.append(block.model_copy(update={"text": corrected}))
    return result
