"""Payment screenshots (#152): signed upload, scan before viewing, retention."""

import asyncio
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, update

from edurima.adapters.s3 import S3Storage
from edurima.core.antivirus import EICAR, ScannerUnavailableError, TestStringScanner
from edurima.core.config import Settings
from edurima.core.queue.models import Job
from edurima.core.storage import MemoryStorage
from edurima.main import create_app
from edurima.modules.billing import proofs
from edurima.modules.billing.models import Order
from tests.conftest import requires_db
from tests.modules.test_billing import (  # noqa: F401
    _admin_headers,
    _buy,
    _db,
    _student,
    app_settings,
)
from tests.modules.test_catalog_and_seats import _make_cohort

pytestmark = requires_db

PNG = b"\x89PNG\r\n\x1a\n" + b"\0" * 500


class DownScanner:
    """A scanner that cannot be reached."""

    async def scan(self, data: bytes) -> str | None:
        raise ScannerUnavailableError("down")


class Shop:
    """A student with a pending order, an admin, and the storage between them."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.student = _student(settings)
        _, cohort_id = asyncio.run(_make_cohort())
        self.order_id = _buy(self.student, cohort_id).json()["id"]
        self.storage: MemoryStorage = self.student.app.state.storage  # type: ignore[attr-defined]
        self.path = f"/orders/{self.order_id}/payment-proof"

    def upload(self, data: bytes = PNG, content_type: str = "image/png") -> str:
        """Upload and confirm one file, as the browser does; return its key."""
        ticket = self.student.post(
            f"{self.path}/upload", json={"content_type": content_type, "size": len(data)}
        )
        assert ticket.status_code == 200, ticket.text
        key = str(ticket.json()["key"])
        self.storage.put(key, data, content_type)
        confirmed = self.student.put(self.path, json={"key": key})
        assert confirmed.status_code == 200, confirmed.text
        assert confirmed.json()["proof_status"] == "scanning"
        return key

    def scan(self, key: str, scanner: Any = None) -> None:
        """Run the scan job's work."""
        _db(
            lambda s: proofs.scan_proof(
                s,
                self.storage,
                scanner or TestStringScanner(),
                self.settings,
                order_id=UUID(self.order_id),
                key=key,
            )
        )

    def status(self) -> str | None:
        """What the student sees."""
        return self.student.get(f"/orders/{self.order_id}").json()["proof_status"]

    def admin_view(self) -> Any:
        """The admin asks to open the screenshot."""
        with TestClient(create_app(self.settings)) as admin:
            admin.app.state.storage = self.storage  # type: ignore[attr-defined]
            return admin.get(f"/admin{self.path}", headers=_admin_headers(self.settings))


@pytest.fixture
def shop(app_settings: Settings) -> Iterator[Shop]:  # noqa: F811
    shop = Shop(app_settings)
    yield shop
    shop.student.__exit__(None, None, None)


def test_admin_opens_a_proof_only_after_a_clean_scan(shop: Shop) -> None:
    assert shop.admin_view().status_code == 404  # nothing uploaded
    key = shop.upload()
    waiting = shop.admin_view()
    assert (waiting.status_code, waiting.json()["reason"]) == (409, "scanning")
    shop.scan(key)
    assert shop.status() == "clean"
    assert shop.admin_view().json()["url"].startswith("memory://get/")
    # Students never get the link, not even the owner.
    assert shop.student.get(f"/admin{shop.path}").status_code == 403


def test_eicar_file_is_flagged_and_deleted(shop: Shop) -> None:
    key = shop.upload(PNG + EICAR)
    shop.scan(key)
    assert shop.status() == "infected"
    assert key not in shop.storage.objects
    assert shop.admin_view().status_code == 404
    # The student can send a proper screenshot afterwards.
    shop.scan(shop.upload())
    assert shop.status() == "clean"


def test_a_file_that_only_claims_to_be_an_image_is_refused(shop: Shop) -> None:
    key = shop.upload(b"<svg onload=alert(1)>")
    shop.scan(key)
    assert shop.status() == "invalid"
    assert key not in shop.storage.objects


def test_scanner_outage_keeps_the_file_closed(shop: Shop) -> None:
    key = shop.upload()
    with pytest.raises(ScannerUnavailableError):
        shop.scan(key, DownScanner())
    assert shop.status() == "scanning"
    assert shop.admin_view().status_code == 409


def test_a_file_swapped_after_the_scan_is_not_opened(shop: Shop) -> None:
    key = shop.upload()
    shop.scan(key)
    # The upload URL still works for a few minutes: the student overwrites it.
    shop.storage.put(key, PNG + EICAR, "image/png")
    swapped = shop.admin_view()
    assert (swapped.status_code, swapped.json()["reason"]) == (409, "changed")


def test_replacing_a_proof_deletes_the_old_file_and_ignores_its_scan(shop: Shop) -> None:
    first = shop.upload()
    second = shop.upload(PNG + b"2")
    assert first not in shop.storage.objects
    # The first file's scan arrives late: the new file is still waiting.
    shop.scan(first)
    assert shop.status() == "scanning"
    shop.scan(second)
    assert shop.status() == "clean"


def test_upload_limits_and_ownership(shop: Shop, app_settings: Settings) -> None:  # noqa: F811
    def start(content_type: str, size: int) -> int:
        body = {"content_type": content_type, "size": size}
        return shop.student.post(f"{shop.path}/upload", json=body).status_code

    assert start("image/svg+xml", 10) == 422
    assert start("image/png", app_settings.payment_proof_max_bytes + 1) == 400
    # Another order's key, and someone else's order.
    foreign = f"tenants/x/payment-proofs/{uuid4()}/a.png"
    assert shop.student.put(shop.path, json={"key": foreign}).status_code == 400
    other = _student(app_settings)
    body = {"content_type": "image/png", "size": 10}
    assert other.post(f"{shop.path}/upload", json=body).status_code == 404


def test_old_proofs_are_forgotten_and_their_files_queued_for_deletion(shop: Shop) -> None:
    key = shop.upload()
    shop.scan(key)
    long_ago = datetime.now(UTC) - timedelta(days=shop.settings.payment_proof_retention_days + 1)
    _db(
        lambda s: s.execute(
            update(Order).where(Order.id == UUID(shop.order_id)).values(proof_uploaded_at=long_ago)
        )
    )
    assert _db(proofs.forget_proofs) >= 1
    assert shop.status() is None
    job = _db(lambda s: s.scalar(select(Job).where(Job.dedupe_key == f"proof-delete:{key}")))
    assert job.payload == {"key": key}


def test_upload_url_signs_type_and_size(settings: Settings) -> None:
    storage = S3Storage(settings.model_copy(update={"storage_backend": "s3"}))
    url = storage.presign_put("k.png", content_type="image/png", expires_in=60, size=123)
    assert "content-length%3Bcontent-type%3Bhost" in url
