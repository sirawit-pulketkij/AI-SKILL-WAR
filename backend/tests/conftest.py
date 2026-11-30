import os
import tempfile
from datetime import datetime

import pytest

os.environ.setdefault("APP_ENV", "test")
os.environ.setdefault("LLM_PROVIDER", "fake")
os.environ["ADMIN_TOKEN"] = "test-admin-token"
os.environ["DATABASE_PATH"] = os.path.join(tempfile.mkdtemp(prefix="citycal-test-"), "api.db")
os.environ["GOOGLE_CLIENT_ID"] = ""
os.environ["SYNC_ENABLED"] = "false"  # no live feed pulls during tests
os.environ["BACKFILL_ON_SIGNUP"] = "false"  # backfill is tested directly; API tests stay deterministic

from app.models import Household, Members  # noqa: E402
from app.pipeline.understand import BKK  # noqa: E402


def make_household(**kw) -> Household:
    base = dict(
        id="h1", name="บ้านทดสอบ", lat=13.78111, lng=100.61815, district="วังทองหลาง", road="ลาดพร้าว", soi_number=112,
        members=Members(adults=2, infants=1), needs=["infant"], ics_token="tok", created_at=datetime(2026, 11, 29, tzinfo=BKK),
    )
    base.update(kw)
    return Household(**base)


@pytest.fixture
def household():
    return make_household()
