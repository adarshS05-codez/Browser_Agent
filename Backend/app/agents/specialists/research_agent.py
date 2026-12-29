"""Research & Multi-Tab Extraction Agent specialist."""

import json
import re
from typing import Any, Dict, List

from langchain_core.messages import HumanMessage, SystemMessage
from langchain_groq import ChatGroq

from app.agents.prompts import RESEARCH_AGENT_PROMPT
from app.browser.dom_tools import summarize_dom_snapshot
from app.core.config import get_settings
from app.utils.json_utils import extract_json_object
from app.utils.logger import get_logger

logger = get_logger(__name__)


def _parse_research_json(text: str) -> Dict[str, Any]:
    """Parse structured JSON output from the Research LLM, falling back to plain text."""
    try:
        parsed = extract_json_object(text)
        if "summary" in parsed:
            return {
                "title": str(parsed.get("title") or "Pisuke Research Report"),
                "summary": str(parsed.get("summary") or "").strip(),
                "items": parsed.get("items") if isinstance(parsed.get("items"), list) else [],
            }
    except Exception:
        pass
    return {
        "title": "Pisuke Research Report",
        "summary": text.strip(),
        "items": [],
    }


async def analyze_page_content(
    command_text: str,
    dom_snapshot: Dict[str, Any],
) -> str:
    """Summarize a single page DOM snapshot and return its text summary."""
    result = await analyze_multi_tab_content(
        command_text=command_text,
        tab_snapshots=[dom_snapshot],
    )
    return result["summary"]


async def analyze_multi_tab_content(
    command_text: str,
    tab_snapshots: List[Dict[str, Any]],
) -> Dict[str, Any]:
    """Extract structured records and a unified summary across one or more Chrome tabs."""
    settings = get_settings()
    if not settings.GROQ_API_KEY or not settings.GROQ_API_KEY.strip():
        raise RuntimeError(
            "GROQ_API_KEY is missing. Set a valid GROQ_API_KEY in Backend/.env."
        )

    llm = ChatGroq(
        api_key=settings.GROQ_API_KEY,
        model=settings.GROQ_MODEL,
        temperature=0.2,
    )

    sections: List[str] = []
    raw_items: List[Dict[str, Any]] = []
    for idx, snap in enumerate(tab_snapshots, start=1):
        if not snap:
            continue
        sections.append(f"--- TAB {idx} ---\n{summarize_dom_snapshot(snap)}")
        for row in snap.get("structured_items", [])[:15]:
            if isinstance(row, dict):
                raw_items.append({"Tab": snap.get("title", f"Tab {idx}")[:40], **row})

    combined_snapshots = "\n\n".join(sections) if sections else "No DOM snapshots available."
    prompt = (
        f"User Request: {command_text}\n\n"
        f"Inspected Tab Snapshots ({len(sections)} tabs):\n{combined_snapshots}"
    )

    response = await llm.ainvoke(
        [
            SystemMessage(content=RESEARCH_AGENT_PROMPT),
            HumanMessage(content=prompt),
        ]
    )
    parsed = _parse_research_json(str(response.content))
    if not parsed["items"] and raw_items:
        parsed["items"] = raw_items
    return parsed
