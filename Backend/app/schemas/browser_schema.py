"""Pydantic schemas for browser tabs, DOM state, and extension actions."""

from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


class TabInfo(BaseModel):
    """Metadata for a single Chrome tab reported by the extension."""

    id: int
    title: str = ""
    url: str = ""
    active: bool = False
    window_id: Optional[int] = None


class BrowserStatusResponse(BaseModel):
    """Current connection state of the user's Chrome Extension."""

    connected: bool
    tabs: List[TabInfo] = Field(default_factory=list)
    active_tab_id: Optional[int] = None
    extension_version: Optional[str] = None
    extension_outdated: bool = False


class BrowserActionRequest(BaseModel):
    """Direct browser action payload sent to the extension."""

    action: str
    tab_id: Optional[int] = None
    params: Dict[str, Any] = Field(default_factory=dict)
