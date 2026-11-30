from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=(ROOT / ".env", ROOT / "backend" / ".env"), extra="ignore")

    app_env: Literal["development", "production", "test"] = "development"

    # LLM: primary is always live Gemini. Fallback is a second live model (another Gemini model,
    # or any OpenAI-compatible endpoint). "fake" exists for tests only and is refused in production.
    llm_provider: Literal["gemini", "fake"] = "gemini"
    gemini_api_key: str = ""
    gemini_model: str = "gemini-3.8-flash"
    gemini_base_url: str = "https://generativelanguage.googleapis.com/v1beta"
    gemini_thinking_budget: int | None = None

    fallback_provider: Literal["gemini", "openai", "none"] = "gemini"
    fallback_model: str = "gemini-3.5-flash-lite"
    fallback_api_key: str = ""  # empty = reuse GEMINI_API_KEY when fallback_provider=gemini
    fallback_base_url: str = ""  # required when fallback_provider=openai, e.g. https://api.openai.com/v1

    llm_timeout_s: float = 30.0
    geocode_max_steps: int = 12
    ground_budget_s: float = 90.0  # hard cap for the map-grounding step; matching falls back to road + soi number

    # OSM reference lookups (static reference data, cached on disk)
    overpass_url: str = "https://overpass-api.de/api/interpreter,https://overpass.kumi.systems/api/interpreter,https://overpass.private.coffee/api/interpreter"  # comma-separated, tried in order
    nominatim_url: str = "https://nominatim.openstreetmap.org"
    photon_url: str = "https://photon.komoot.io/api/"  # OSM search built for search-as-you-type
    osm_user_agent: str = "bangkok-city-calendar/0.1 (hackathon prototype)"
    osm_cache_dir: Path = ROOT / "data" / "osm_cache"

    # PM2.5 live readings (Air4Thai, Pollution Control Department public JSON)
    air4thai_url: str = "http://air4thai.pcd.go.th/services/getNewAQI_JSON.php"
    aq_alert_ugm3: float = 37.5  # at or below this, no household gets anything
    aq_max_station_km: float = 10.0  # nearest station farther than this = no reading for that household
    air4thai_extra_ca: Path = ROOT / "data" / "certs" / "lets-encrypt-yr1.pem"  # server omits this intermediate
    aq_max_age_h: float = 4.0  # ignore stations whose last reading is older than this

    # Storage
    database_path: Path = ROOT / "backend" / ".data" / "citycal.db"

    # Public URL the phone opens (Next.js origin; it proxies /api to this backend)
    public_url: str = "http://localhost:3000"

    # Admin bearer token for notice intake, feed sync and the full notice view.
    # Empty = every admin endpoint answers 401.
    admin_token: str = ""
    sync_enabled: bool = True  # pull the live feeds below on their own schedule
    sync_tick_s: int = 30
    sync_max_new_per_run: int = 5  # new notices sent to the AI per feed per run; the rest wait for the next run
    sync_concurrency: int = 2  # feed notices read by the AI at the same time
    mwa_feed_url: str = "https://gisonline.mwa.co.th/GIS1125/SRC/src/06-Map%20MWA/rest/services/content-proxy-search.php"
    mea_feed_url: str = "https://www.mea.or.th/public-relations/power-outage-notifications/power-outage-maintainence-announcement"
    longdo_feed_url: str = "https://event.longdo.com/feed/json"
    backfill_on_signup: bool = True  # match new/edited households against notices already in force

    # Google Calendar (optional; .ics works without it)
    google_client_id: str = ""
    google_client_secret: str = ""
    session_secret: str = "dev-only-change-me"
    token_enc_key: str = ""  # Fernet key

    # LINE family-group alerts (optional). Empty secret = the webhook answers 401 to everything.
    line_channel_secret: str = ""
    line_channel_access_token: str = ""
    line_basic_id: str = ""  # e.g. @123abcde (the leading @ is optional)
    line_api_url: str = "https://api.line.me"
    line_dispatch_tick_s: int = 60  # how often due alerts are sent
    line_pair_ttl_min: int = 15

    # Matching thresholds (metres)
    match_near_m: float = 150.0
    match_maybe_m: float = 600.0
    default_reminder_time: str = "20:00"

    @model_validator(mode="after")
    def _refuse_fake_in_production(self) -> "Settings":
        if self.app_env == "production" and self.llm_provider == "fake":
            raise ValueError("LLM_PROVIDER=fake is only allowed in tests; refusing to start in production")
        return self

    @property
    def google_enabled(self) -> bool:
        return bool(self.google_client_id and self.google_client_secret and self.token_enc_key)

    @property
    def line_enabled(self) -> bool:
        return bool(self.line_channel_secret and self.line_channel_access_token)

    @property
    def line_basic_id_clean(self) -> str:
        return self.line_basic_id.strip().lstrip("@")

    @property
    def google_redirect_uri(self) -> str:
        return f"{self.public_url.rstrip('/')}/api/auth/google/callback"


@lru_cache
def get_settings() -> Settings:
    return Settings()
