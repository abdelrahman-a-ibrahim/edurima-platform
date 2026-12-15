"""Admin view of who is enrolled in each cohort, with CSV export (#115). Admin only.

The CSV is UTF-8 with a byte-order mark, so Excel shows Arabic names
correctly, and cells that start like a formula are neutralised (CSV
injection, OWASP).
"""

import csv
import io
from datetime import datetime
from typing import Annotated
from uuid import UUID
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends
from fastapi.responses import Response
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from edurima.core.db.deps import ReadSession
from edurima.modules.auth.deps import Principal, require_role
from edurima.modules.auth.service import get_user_contacts
from edurima.modules.cohorts.service import CohortInfo, get_cohort
from edurima.modules.learning.service import list_cohort_enrollments

router = APIRouter(prefix="/admin", tags=["admin"])
AdminUser = Annotated[Principal, Depends(require_role("admin"))]


class AdminEnrollmentOut(BaseModel):
    """One enrolled student."""

    user_id: UUID
    name: str
    email: str
    status: str
    # "paid", "manual", "comp"…
    source: str
    order_number: str | None
    enrolled_at: datetime


async def _rows(
    session: AsyncSession, cohort_id: UUID
) -> tuple[CohortInfo, list[AdminEnrollmentOut]]:
    """The cohort and its enrollments with names and emails (batched lookup)."""
    cohort = await get_cohort(session, cohort_id)
    enrollments = await list_cohort_enrollments(session, cohort_id)
    contacts = await get_user_contacts(session, {e.user_id for e in enrollments})
    out = []
    for e in enrollments:
        contact = contacts.get(e.user_id)
        out.append(
            AdminEnrollmentOut(
                user_id=e.user_id,
                name=contact.full_name if contact else "",
                email=contact.email if contact else "",
                status=e.status,
                source=e.source,
                order_number=e.order_id.hex[-8:].upper() if e.order_id else None,
                enrolled_at=e.enrolled_at,
            )
        )
    return cohort, out


def _safe_cell(value: str) -> str:
    """Stop spreadsheet apps from running a cell as a formula (=, +, -, @, tab, CR)."""
    return f"'{value}" if value[:1] in ("=", "+", "-", "@", "\t", "\r") else value


@router.get("/cohorts/{cohort_id}/enrollments")
async def admin_list_enrollments(
    cohort_id: UUID, admin_user: AdminUser, session: ReadSession
) -> list[AdminEnrollmentOut]:
    """Everyone enrolled in a cohort (any status), oldest first."""
    _, rows = await _rows(session, cohort_id)
    return rows


@router.get("/cohorts/{cohort_id}/enrollments.csv", response_class=Response)
async def admin_export_enrollments(
    cohort_id: UUID, admin_user: AdminUser, session: ReadSession
) -> Response:
    """The same list as a CSV file for Excel (UTF-8 with BOM, cohort's time zone)."""
    cohort, rows = await _rows(session, cohort_id)
    tz = ZoneInfo(cohort.timezone)
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(
        ["Name", "Email", "Status", "Source", "Order number", f"Enrolled at ({cohort.timezone})"]
    )
    for r in rows:
        writer.writerow(
            [
                _safe_cell(r.name),
                _safe_cell(r.email),
                r.status,
                r.source,
                r.order_number or "",
                r.enrolled_at.astimezone(tz).strftime("%Y-%m-%d %H:%M"),
            ]
        )
    # The BOM tells Excel the file is UTF-8 (otherwise Arabic shows as mojibake).
    body = "﻿" + buffer.getvalue()
    return Response(
        content=body.encode("utf-8"),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{cohort.slug}-enrollments.csv"'},
    )
