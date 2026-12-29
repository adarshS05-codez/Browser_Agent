"""Resilient JSON extraction and repair utilities for LLM structured outputs."""

import json
import re
from typing import Any, Dict


def _strip_markdown_fences(text: str) -> str:
    """Remove optional ```json ... ``` wrappers around LLM output."""
    cleaned = text.strip()
    fence = re.search(r"```(?:json)?\s*(.*?)\s*```", cleaned, re.DOTALL)
    if fence:
        return fence.group(1).strip()
    return cleaned


def _repair_common_json_issues(raw: str) -> str:
    """Fix trailing commas and smart quotes commonly produced by LLMs."""
    fixed = (
        raw.replace("\u201c", '"')
        .replace("\u201d", '"')
        .replace("\u2018", "'")
        .replace("\u2019", "'")
    )
    # Remove trailing commas before closing } or ]
    fixed = re.sub(r",\s*([}\]])", r"\1", fixed)
    return fixed


def extract_json_object(text: str) -> Dict[str, Any]:
    """Parse the first balanced JSON object from LLM text, handling prose/trailing data.

    Raises json.JSONDecodeError if no valid JSON object can be recovered.
    """
    cleaned = _strip_markdown_fences(text)
    decoder = json.JSONDecoder()

    # 1. Direct parse if clean
    try:
        parsed = json.loads(cleaned)
        if isinstance(parsed, dict):
            return parsed
    except json.JSONDecodeError:
        pass

    # 2. Scan from each '{' using raw_decode so extra text / multiple blocks don't fail
    for candidate in (cleaned, _repair_common_json_issues(cleaned)):
        start = candidate.find("{")
        while start != -1:
            try:
                obj, _ = decoder.raw_decode(candidate[start:])
                if isinstance(obj, dict):
                    return obj
            except json.JSONDecodeError:
                pass
            start = candidate.find("{", start + 1)

    # 3. Last resort: relaxed strict=False parse on repaired object slice
    repaired = _repair_common_json_issues(cleaned)
    first_brace = repaired.find("{")
    last_brace = repaired.rfind("}")
    if first_brace != -1 and last_brace > first_brace:
        obj = json.loads(repaired[first_brace : last_brace + 1], strict=False)
        if isinstance(obj, dict):
            return obj

    raise json.JSONDecodeError("Could not extract valid JSON object.", text, 0)
