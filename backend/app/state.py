from dataclasses import dataclass, field

from .calendar.google import GoogleCalendar
from .config import Settings
from .db import Database
from .line.client import LineClient
from .llm.base import LLMError
from .llm.router import LLMRouter, build_router
from .pipeline.osm import OSMClient


@dataclass
class AppState:
    settings: Settings
    db: Database
    osm: OSMClient
    google: GoogleCalendar | None
    line: LineClient | None = None
    _router: LLMRouter | None = field(default=None, repr=False)

    def router(self) -> LLMRouter:
        if self._router is None:
            try:
                self._router = build_router(self.settings)
            except LLMError as e:
                raise LLMError(f"LLM ยังไม่พร้อม: {e}") from e
        return self._router


def build_state(settings: Settings) -> AppState:
    db = Database(settings.database_path)
    return AppState(
        settings=settings, db=db, osm=OSMClient(settings),
        google=GoogleCalendar(settings, db) if settings.google_enabled else None,
        line=LineClient(settings) if settings.line_enabled else None,
    )
