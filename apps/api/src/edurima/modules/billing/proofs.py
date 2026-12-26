"""Payment proofs: the screenshot of an InstaPay transfer (#152).

1. ``start_upload`` gives the student's browser a signed URL, and the image
   goes straight to private storage.
2. ``confirm_upload`` attaches it to the order as ``scanning`` and queues a job.
3. ``scan_proof`` (worker) checks that it really is an image and scans it for
   malware. Only then can an admin open it, through a short-lived signed URL.

An upload URL keeps working for a few minutes, so a student could replace the
file after the scan. The scan therefore records the file's ETag, and
``view_url`` refuses a file whose ETag has changed.
"""

from datetime import UTC, datetime, timedelta
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from edurima.core.antivirus import VirusScanner
from edurima.core.config import Settings, get_settings
from edurima.core.errors import ConflictError, NotFoundError
from edurima.core.logging import get_logger
from edurima.core.queue.jobs import enqueue_job
from edurima.core.storage import ObjectStorage
from edurima.core.tenancy import current_tenant
from edurima.modules.billing.models import Order
from edurima.modules.billing.service import get_order, tell_team
from edurima.modules.media import service as media

log = get_logger(__name__)

SCAN_JOB = "billing.scan_payment_proof"


async def _pending_order(session: AsyncSession, order_id: UUID, user_id: UUID) -> Order:
    """The caller's order, if it still waits for an InstaPay payment."""
    order = await get_order(session, order_id, user_id=user_id)
    if order.status != "pending" or order.provider != "instapay":
        raise ConflictError("This order is no longer waiting for payment.", reason=order.status)
    return order


async def start_upload(
    session: AsyncSession,
    storage: ObjectStorage,
    settings: Settings,
    order_id: UUID,
    *,
    user_id: UUID,
    content_type: str,
    size: int,
) -> media.UploadTicket:
    """Signed URL for one image of exactly this type and size."""
    order = await _pending_order(session, order_id, user_id)
    return media.create_proof_upload(
        storage,
        settings,
        tenant_id=order.tenant_id,
        order_id=order.id,
        content_type=content_type,
        size=size,
    )


async def confirm_upload(
    session: AsyncSession,
    storage: ObjectStorage,
    settings: Settings,
    order_id: UUID,
    *,
    user_id: UUID,
    key: str,
) -> Order:
    """Attach the uploaded image to the order and queue its scan."""
    order = await _pending_order(session, order_id, user_id)
    await media.verify_proof_upload(
        storage, settings, tenant_id=order.tenant_id, order_id=order.id, key=key
    )
    # Confirming the same upload twice changes nothing.
    if order.proof_key == key:
        return order
    # A new screenshot replaces the previous one.
    if order.proof_key:
        await storage.delete(order.proof_key)
    order.proof_key = key
    order.proof_status = "scanning"
    order.proof_etag = None
    order.proof_uploaded_at = datetime.now(UTC)
    await enqueue_job(
        session,
        SCAN_JOB,
        {"order_id": str(order.id), "key": key},
        tenant_id=order.tenant_id,
        dedupe_key=f"proof-scan:{key}",
    )
    return order


async def scan_proof(
    session: AsyncSession,
    storage: ObjectStorage,
    scanner: VirusScanner,
    settings: Settings,
    *,
    order_id: UUID,
    key: str,
) -> None:
    """Scan one uploaded proof and record the verdict; bad files are deleted.

    Raises:
        ScannerUnavailableError: No verdict; the job is retried and the order
            stays ``scanning``, so nobody can open the file meanwhile.
    """
    order = await session.scalar(
        select(Order).where(
            Order.tenant_id == current_tenant(), Order.id == order_id, Order.proof_key == key
        )
    )
    # Replaced or removed since: nothing to scan.
    if order is None:
        return
    stored = await storage.read(key, max_bytes=settings.payment_proof_max_bytes)
    # Missing, too large, or not an image, whatever its declared type says.
    if stored is None or media.image_type(stored.data) is None:
        verdict = "invalid"
    else:
        malware = await scanner.scan(stored.data)
        verdict = "infected" if malware else "clean"
        if malware:
            log.warning("payment_proof_infected", order_id=str(order_id), malware=malware)
    order.proof_status = verdict
    if verdict == "clean" and stored is not None:
        order.proof_etag = stored.etag
        # A refused file is nothing to look at, so the team hears after the scan (#464).
        if order.status == "pending":
            await tell_team(session, order)
    else:
        order.proof_key = None
        await storage.delete(key)


async def view_url(
    session: AsyncSession, storage: ObjectStorage, settings: Settings, order_id: UUID
) -> media.PlaybackTicket:
    """Short-lived URL for an admin to open a clean proof.

    Raises:
        NotFoundError: The order has no proof.
        ConflictError: Not scanned yet, or changed since the scan.
    """
    order = await get_order(session, order_id, user_id=None)
    if order.proof_key is None:
        raise NotFoundError()
    if order.proof_status != "clean":
        raise ConflictError("This file has not been scanned yet.", reason="scanning")
    info = await storage.head(order.proof_key)
    if info is None or info.etag != order.proof_etag:
        log.warning("payment_proof_changed_after_scan", order_id=str(order_id))
        raise ConflictError("This file changed after it was scanned.", reason="changed")
    return media.playback_ticket(storage, settings, order.proof_key)


async def forget_proofs(
    session: AsyncSession, *, user_id: UUID | None = None, limit: int = 200
) -> int:
    """Detach proofs and queue the deletion of their files; return how many.

    With ``user_id``: every proof of that person (account deletion). Without:
    proofs older than ``PAYMENT_PROOF_RETENTION_DAYS``. A bank screenshot shows
    names and account details, and is useless once the payment is settled.
    """
    query = select(Order).where(Order.tenant_id == current_tenant(), Order.proof_key.is_not(None))
    if user_id is not None:
        query = query.where(Order.user_id == user_id)
    else:
        days = get_settings().payment_proof_retention_days
        query = query.where(
            Order.proof_uploaded_at < datetime.now(UTC) - timedelta(days=days)
        ).limit(limit)
    orders = list(await session.scalars(query.with_for_update(skip_locked=user_id is None)))
    for order in orders:
        # A job deletes the file: it retries if storage is down, and it only
        # exists if this transaction commits.
        await enqueue_job(
            session,
            "billing.delete_payment_proof",
            {"key": order.proof_key},
            tenant_id=order.tenant_id,
            dedupe_key=f"proof-delete:{order.proof_key}",
        )
        order.proof_key = None
        order.proof_etag = None
        order.proof_status = None
    return len(orders)
