"""In-memory cache of permitted Chrome tabs reported by each user's extension."""

from typing import Dict, List, Optional

from app.schemas.browser_schema import TabInfo


class TabManager:
    """Tracks discovered tabs and the user's currently selected tab."""

    def __init__(self) -> None:
        self._user_tabs: Dict[int, List[TabInfo]] = {}
        self._active_tab: Dict[int, int] = {}

    def update_tabs(self, user_id: int, raw_tabs: List[dict]) -> List[TabInfo]:
        """Replace cached tabs for a user from extension-reported tab data."""
        tabs = [
            TabInfo(
                id=tab["id"],
                title=tab.get("title", ""),
                url=tab.get("url", ""),
                active=bool(tab.get("active", False)),
                window_id=tab.get("windowId") or tab.get("window_id"),
            )
            for tab in raw_tabs
            if "id" in tab
        ]
        self._user_tabs[user_id] = tabs

        # Clear stale active tab ID if that tab was closed
        valid_ids = {t.id for t in tabs}
        current_active = self._active_tab.get(user_id)
        if current_active is not None and current_active not in valid_ids:
            self._active_tab.pop(user_id, None)

        # Track whichever tab Chrome currently marks active if none was pinned
        if user_id not in self._active_tab:
            for tab in tabs:
                if tab.active:
                    self._active_tab[user_id] = tab.id
                    break
        return tabs

    def get_tabs(self, user_id: int) -> List[TabInfo]:
        """Return cached permitted tabs for the user."""
        return self._user_tabs.get(user_id, [])

    def set_active_tab(self, user_id: int, tab_id: int) -> None:
        """Pin a specific tab as the active target for subsequent actions."""
        self._active_tab[user_id] = tab_id

    def get_active_tab_id(self, user_id: int) -> Optional[int]:
        """Return the currently selected tab ID for the user, if any."""
        return self._active_tab.get(user_id)

    def clear_user(self, user_id: int) -> None:
        """Clear cached tabs when a user's extension disconnects."""
        self._user_tabs.pop(user_id, None)
        self._active_tab.pop(user_id, None)


tab_manager = TabManager()
