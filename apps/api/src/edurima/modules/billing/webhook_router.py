"""Paymob's payment webhook (#102).

Paymob posts every transaction here and signs it: ``?hmac=`` is an HMAC-SHA512
over fixed fields with a secret only the two of us know. A genuine result is
put on the queue and answered at once; the worker applies it
(``settlement.settle``).

Replies: 200 for every genuine call, also ones we ignore, because repeating
them would not change the answer. 401 for a missing or wrong signature. 404
while Paymob is not configured.
"""

from dataclasses import asdict
from typing import Annotated, Any

from fastapi import APIRouter, Query
from pydantic import BaseModel, ConfigDict

from edurima.adapters.paymob import read_transaction, signature_is_valid
from edurima.core.db.deps import WriteSession
from edurima.core.errors import NotFoundError, UnauthorizedError
from edurima.core.logging import get_logger
from edurima.core.observability import WEBHOOK_REJECTIONS
from edurima.core.queue.jobs import enqueue_job
from edurima.core.tenancy import current_tenant
from edurima.modules.auth.deps import AppSettings
from edurima.modules.billing.settlement import SETTLE_JOB

router = APIRouter(prefix="/webhooks", tags=["integrations"], include_in_schema=False)
log = get_logger(__name__)


class PaymobCallback(BaseModel):
    """What Paymob posts; ``obj`` is the transaction."""

    model_config = ConfigDict(extra="ignore")
    type: str
    obj: dict[str, Any]


@router.post("/paymob")
async def paymob_callback(
    body: PaymobCallback,
    session: WriteSession,
    settings: AppSettings,
    hmac: Annotated[str, Query(max_length=200)] = "",
) -> dict[str, str]:
    """Check the signature, then queue the result of the payment."""
    if not settings.paymob_enabled or settings.paymob_hmac_secret is None:
        raise NotFoundError()
    # Saved-card notices have another signature, and we save no cards.
    if body.type != "TRANSACTION":
        return {"status": "ignored"}
    if not signature_is_valid(settings.paymob_hmac_secret, body.obj, hmac):
        WEBHOOK_REJECTIONS.labels("paymob").inc()
        raise UnauthorizedError()

    result = read_transaction(body.obj, settings.paymob_integration_ids)
    if result is None:
        # Genuine, but not for an order of ours or not final yet.
        log.info("paymob_callback_ignored", transaction_id=str(body.obj.get("id")))
        return {"status": "ignored"}
    # The same news twice is one job; a later refund of the payment is other news.
    await enqueue_job(
        session,
        SETTLE_JOB,
        asdict(result),
        tenant_id=current_tenant(),
        dedupe_key=f"paymob:{result.payment_id}:{result.outcome}",
    )
    return {"status": "accepted"}
