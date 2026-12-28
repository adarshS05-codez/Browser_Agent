"""Research Agent specialist that extracts and summarizes webpage information."""

from typing import Any, Dict

from langchain_core.messages import HumanMessage, SystemMessage
from langchain_groq import ChatGroq

from app.agents.prompts import RESEARCH_AGENT_PROMPT
from app.browser.dom_tools import summarize_dom_snapshot
from app.core.config import get_settings
from app.utils.logger import get_logger

logger = get_logger(__name__)


async def analyze_page_content(
    command_text: str,
    dom_snapshot: Dict[str, Any],
) -> str:
    """Use Groq LLM to answer the user's question from the page DOM snapshot."""
    settings = get_settings()
    if not settings.GROQ_API_KEY or not settings.GROQ_API_KEY.strip():
        raise RuntimeError("GROQ_API_KEY is missing. Set a valid GROQ_API_KEY in Backend/.env.")

    llm = ChatGroq(
        api_key=settings.GROQ_API_KEY,
        model=settings.GROQ_MODEL,
        temperature=0.2,
    )
    dom_summary = summarize_dom_snapshot(dom_snapshot)
    prompt = f"User Request: {command_text}\n\nPage Snapshot:\n{dom_summary}"

    response = await llm.ainvoke(
        [
            SystemMessage(content=RESEARCH_AGENT_PROMPT),
            HumanMessage(content=prompt),
        ]
    )
    return str(response.content).strip()
