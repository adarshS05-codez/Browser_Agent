"""Browser control routes for inspecting tabs and dispatching direct actions."""

from fastapi import APIRouter, Depends, HTTPException, status

from app.browser.tab_manager import tab_manager
from app.core.security import get_current_user_id
from app.core.websocket_manager import ws_manager
from app.schemas.browser_schema import BrowserActionRequest, BrowserStatusResponse
from app.services.extension_service import extension_service

router = APIRouter(prefix="/api/browser", tags=["Browser"])


@router.get("/status", response_model=BrowserStatusResponse)
async def get_browser_status(
    user_id: int = Depends(get_current_user_id),
) -> BrowserStatusResponse:
    """Return extension connection state and known permitted tabs."""
    status_data = await extension_service.get_status(user_id)
    return BrowserStatusResponse(**status_data)


@router.post("/tabs/refresh", response_model=BrowserStatusResponse)
async def refresh_tabs(
    user_id: int = Depends(get_current_user_id),
) -> BrowserStatusResponse:
    """Ask the Chrome Extension to report its current permitted tabs."""
    if not ws_manager.is_extension_connected(user_id):
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Chrome Extension is not connected.",
        )
    tabs = await extension_service.refresh_tabs(user_id)
    return BrowserStatusResponse(
        connected=True,
        tabs=tabs,
        active_tab_id=tab_manager.get_active_tab_id(user_id),
    )


@router.post("/tabs/{tab_id}/select")
async def select_tab(
    tab_id: int,
    user_id: int = Depends(get_current_user_id),
) -> dict:
    """Pin a specific tab ID as the active target for the agent."""
    tab_manager.set_active_tab(user_id, tab_id)
    return {"ok": True, "active_tab_id": tab_id}


@router.post("/action")
async def run_browser_action(
    payload: BrowserActionRequest,
    user_id: int = Depends(get_current_user_id),
) -> dict:
    """Dispatch a single manual browser action to the connected extension."""
    return await extension_service.send_command(
        user_id=user_id,
        action=payload.action,
        params=payload.params,
        tab_id=payload.tab_id,
    )
