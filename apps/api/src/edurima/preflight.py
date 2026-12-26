"""Checks whether this environment is ready for real students (#126).

Checks what the settings alone can't prove: that every service answers, does its
job, and refuses what it must refuse. Part of the cutover runbook
(``docs/runbooks/production-cutover.md``).

Usage:
    python -m edurima.preflight              in an api pod: database, storage, email, ...
    python -m edurima.preflight --outside    from any computer: pages, certificates, headers

It changes nothing that stays: one small test object is stored and deleted again,
and no email is sent. Exits with 1 when a check fails. Secrets are never printed.
"""

import argparse
import asyncio
import contextlib
import ssl
import sys
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Literal

import aiosmtplib
import httpx
from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from edurima.core.antivirus import EICAR, create_scanner
from edurima.core.cache import create_store
from edurima.core.config import Settings, get_settings
from edurima.core.db.rls import QUEUE_TABLES
from edurima.core.db.session import create_database
from edurima.core.ids import new_id
from edurima.core.queue.models import Job, OutboxEvent
from edurima.core.storage import create_storage
from edurima.core.tenancy import reset_current_tenant, set_current_tenant
from edurima.modules.auth.models import User
from edurima.modules.cohorts.models import Cohort
from edurima.modules.notifications.models import TeamInbox

# "fail" stops the launch; "warn" is a choice somebody should have made on purpose.
Status = Literal["ok", "warn", "fail"]
_MARKS: dict[Status, str] = {"ok": "ok  ", "warn": "WARN", "fail": "FAIL"}
# A service that needs longer than this is not ready either.
_CHECK_SECONDS = 30
_CERTIFICATE_DAYS = 14


@dataclass(frozen=True)
class Finding:
    """One line of the report."""

    status: Status
    detail: str


type Check = Callable[[], Awaitable[list[Finding]]]
type Sessions = async_sessionmaker[AsyncSession]


def expect(good: bool, detail: str, problem: str, *, otherwise: Status = "fail") -> Finding:
    """``detail`` when things are as they should be, else ``problem``."""
    return Finding("ok", detail) if good else Finding(otherwise, problem)


async def run(checks: dict[str, Check]) -> bool:
    """Run every check, print the report, and say whether nothing failed."""
    failed = 0
    for name, check in checks.items():
        try:
            async with asyncio.timeout(_CHECK_SECONDS):
                findings = await check()
        except Exception as error:  # noqa: BLE001 (one broken service must not hide the others)
            # Only the kind of error: its text can contain addresses with passwords.
            findings = [Finding("fail", f"no answer ({type(error).__name__})")]
        for finding in findings:
            failed += finding.status == "fail"
            print(f"{_MARKS[finding.status]}  {name}: {finding.detail}")
    print(f"\n{failed} failed" if failed else "\nNothing failed.")
    return not failed


# --- Inside the cluster ---------------------------------------------------------------------
def check_settings(settings: Settings) -> list[Finding]:
    """Values that have a default which is wrong for real students."""
    return [
        expect(
            settings.is_production,
            "production mode",
            f"EDURIMA_ENV is {settings.edurima_env}",
            otherwise="warn",
        ),
        # The built-in address is an example, so production doesn't sell with it.
        expect(
            "instapay_handle" in settings.model_fields_set and settings.instapay_enabled,
            f"students transfer to {settings.instapay_handle}",
            "INSTAPAY_HANDLE is not set: production refuses InstaPay orders",
        ),
        expect(
            settings.paymob_enabled,
            "Paymob is on",
            "Paymob is off: InstaPay only",
            otherwise="warn",
        ),
        expect(
            settings.google_enabled,
            "Google sign-in is on",
            "Google sign-in is off",
            otherwise="warn",
        ),
    ]


async def check_database(sessions: Sessions, migrations: Path) -> list[Finding]:
    """Latest schema, an ordinary role, and row-level security on every tenant table."""
    config = Config()
    config.set_main_option("script_location", str(migrations))
    newest = ScriptDirectory.from_config(config).get_current_head()
    async with sessions() as session:
        version = await session.scalar(text("SELECT version_num FROM alembic_version"))
        # Neither of these roles is bound by row-level security.
        above = await session.scalar(
            text("SELECT rolsuper OR rolbypassrls FROM pg_roles WHERE rolname = current_user")
        )
        tables = (
            await session.scalars(
                text(
                    "SELECT c.relname FROM pg_class c JOIN pg_attribute a ON a.attrelid = c.oid "
                    "WHERE c.relkind = 'r' AND c.relnamespace = 'public'::regnamespace "
                    "AND a.attname = 'tenant_id' AND NOT a.attisdropped "
                    "AND NOT (c.relrowsecurity AND c.relforcerowsecurity)"
                )
            )
        ).all()
        # Without this every sign-in reads the whole users table (cluster-*.yaml).
        leakproof = await session.scalar(
            text("SELECT bool_and(proleakproof) FROM pg_proc WHERE proname = 'citext_eq'")
        )
    open_tables = sorted(set(tables) - QUEUE_TABLES)
    return [
        expect(
            version == newest, f"schema {version}", f"schema {version}, the code needs {newest}"
        ),
        expect(not above, "ordinary role", "the role ignores row-level security"),
        expect(
            not open_tables,
            "academies are kept apart",
            f"no row-level security on {', '.join(open_tables)}",
        ),
        expect(
            bool(leakproof),
            "email lookups use the index",
            "citext_eq is not LEAKPROOF: sign-in gets slower with every user",
            otherwise="warn",
        ),
    ]


async def check_people_and_courses(sessions: Sessions) -> list[Finding]:
    """An admin who can work, and something to buy."""
    async with sessions() as session:
        admins = (
            await session.scalars(
                select(User.mfa_enabled).where(User.role == "admin", User.is_active.is_(True))
            )
        ).all()
        # Booking closes by itself before the first lecture. The admin panel already
        # refuses to open a group without a price or lectures.
        on_sale = (
            await session.scalar(
                select(func.count()).where(
                    Cohort.status == "open", Cohort.starts_on >= datetime.now(UTC).date()
                )
            )
            or 0
        )
        inbox = await session.scalar(select(TeamInbox.id).limit(1))
    return [
        expect(bool(admins), f"{len(admins)} admin(s)", "no active admin account"),
        expect(all(admins), "every admin has two-step login", "an admin has no two-step login"),
        expect(on_sale > 0, f"{on_sale} group(s) on sale", "no coming group is open for booking"),
        expect(
            inbox is not None,
            "the team has an inbox",
            "no team email in the admin settings: nobody hears about payments or requests",
            otherwise="warn",
        ),
    ]


async def check_worker(sessions: Sessions) -> list[Finding]:
    """Emails, reminders and enrollments all wait for the worker."""
    now = datetime.now(UTC)
    late = now - timedelta(minutes=5)
    async with sessions() as session:
        waiting = (
            await session.scalar(
                select(func.count()).where(
                    OutboxEvent.published_at.is_(None), OutboxEvent.created_at < late
                )
            )
            or 0
        )
        waiting += (
            await session.scalar(
                select(func.count()).where(Job.status == "queued", Job.run_at < late)
            )
            or 0
        )
        dead = await session.scalar(
            select(func.count()).where(
                Job.status == "dead", Job.updated_at > now - timedelta(days=1)
            )
        )
    return [
        expect(not waiting, "nothing is waiting", f"{waiting} job(s) wait for over 5 minutes"),
        expect(
            not dead,
            "no job gave up today",
            f"{dead} job(s) gave up in the last day",
            otherwise="warn",
        ),
    ]


async def check_cache(settings: Settings) -> list[Finding]:
    """Valkey, which shares the rate limits between the pods."""
    if not settings.redis_url:
        return [Finding("warn", "REDIS_URL is not set")]
    store = create_store(settings)
    return [expect(await store.ping(), "answers", "does not answer")]


async def check_storage(settings: Settings) -> list[Finding]:
    """Store, read with a signed link, be refused without one, delete."""
    storage = create_storage(settings)
    key, data = f"preflight/{new_id()}.txt", b"preflight"
    async with httpx.AsyncClient(timeout=15) as http:
        put = await http.put(
            storage.presign_put(key, content_type="text/plain", expires_in=60),
            content=data,
            headers={"content-type": "text/plain"},
        )
        if put.is_error:
            return [Finding("fail", f"storing a file was refused ({put.status_code})")]
        try:
            link = storage.presign_get(key, expires_in=60)
            signed = await http.get(link)
            # The same address without its signature: what a public bucket would serve.
            public = await http.get(link.split("?", 1)[0])
        finally:
            await storage.delete(key)
    return [
        expect(signed.content == data, "signed links work", f"signed link: {signed.status_code}"),
        expect(public.is_error, "the bucket is private", "THE BUCKET IS PUBLIC"),
        expect(
            await storage.head(key) is None, "files can be deleted", "the test file is still there"
        ),
    ]


async def check_antivirus(settings: Settings) -> list[Finding]:
    """It must find the harmless test virus and pass a clean file."""
    scanner = create_scanner(settings)
    return [
        expect(await scanner.scan(EICAR) is not None, "finds a virus", "missed the test virus"),
        expect(await scanner.scan(b"hello") is None, "passes a clean file", "blocks a clean file"),
    ]


async def check_email(settings: Settings) -> list[Finding]:
    """Sign in to the mail relay, and hang up."""
    if settings.mail_backend != "smtp":
        return [Finding("fail", "MAIL_BACKEND does not send anything")]
    client = aiosmtplib.SMTP(
        hostname=settings.smtp_host,
        port=settings.smtp_port,
        username=settings.smtp_username,
        password=settings.smtp_password,
        start_tls=settings.smtp_starttls,
        timeout=15,
    )
    async with client:
        pass
    return [
        expect(
            bool(settings.smtp_username) and settings.smtp_starttls,
            "the relay accepts our sign-in",
            "the relay answers, but without sign-in and encryption",
            otherwise="warn",
        )
    ]


async def inside(settings: Settings, migrations: Path) -> bool:
    """Everything the api needs, with the api's own settings."""
    database = create_database(settings)
    tenant = set_current_tenant(settings.default_tenant_id)
    sessions = database.write_factory

    async def settings_check() -> list[Finding]:
        """The settings, in the shape of the other checks."""
        return check_settings(settings)

    try:
        return await run(
            {
                "settings": settings_check,
                "database": lambda: check_database(sessions, migrations),
                "content": lambda: check_people_and_courses(sessions),
                "worker": lambda: check_worker(sessions),
                "cache": lambda: check_cache(settings),
                "storage": lambda: check_storage(settings),
                "antivirus": lambda: check_antivirus(settings),
                "email": lambda: check_email(settings),
            }
        )
    finally:
        reset_current_tenant(tenant)
        await database.dispose()


# --- From the outside -----------------------------------------------------------------------
async def certificate_days(host: str) -> int:
    """Days until the certificate of ``host`` ends; raises when it isn't valid."""
    _, writer = await asyncio.open_connection(host, 443, ssl=ssl.create_default_context())
    try:
        certificate = writer.get_extra_info("peercert")
    finally:
        writer.close()
        with contextlib.suppress(OSError):
            await writer.wait_closed()
    ends = ssl.cert_time_to_seconds(certificate["notAfter"])
    return int((ends - datetime.now(UTC).timestamp()) // 86400)


async def check_site(http: httpx.AsyncClient, web: str) -> list[Finding]:
    """The public pages, as a visitor and a search engine get them."""
    findings = []
    # Both languages, the page people buy from, and the pages the law asks for.
    for path in (
        "ar",
        "en",
        "ar/courses/workshops",
        "ar/legal/terms",
        "ar/legal/privacy",
        "ar/login",
    ):
        page = await http.get(f"https://{web}/{path}")
        findings.append(
            expect(page.status_code == 200, f"/{path}", f"/{path} answers {page.status_code}")
        )
    home = await http.get(f"https://{web}/ar")
    policy = home.headers.get("content-security-policy", "")
    media = next((p for p in policy.split(";") if p.strip().startswith("media-src")), "")
    plain = await http.get(f"http://{web}/ar")
    robots = await http.get(f"https://{web}/robots.txt")
    return [
        *findings,
        expect(plain.is_redirect, "http moves to https", "http is answered without https"),
        expect("strict-transport-security" in home.headers, "HSTS is on", "no HSTS header"),
        # Without STORAGE_ORIGIN the browser refuses to play any recording.
        expect("https://" in media, "recordings may play", "STORAGE_ORIGIN is not set (web.yaml)"),
        expect(
            "Disallow: /\n" not in f"{robots.text}\n"
            and "noindex" not in home.headers.get("x-robots-tag", ""),
            "search engines may read it",
            "search engines are told to stay away",
        ),
    ]


async def check_api(http: httpx.AsyncClient, api: str, web: str) -> list[Finding]:
    """The API is up, and shows strangers nothing."""
    ready = await http.get(f"https://{api}/readyz")
    findings = [expect(ready.status_code == 200, "ready", f"/readyz answers {ready.status_code}")]
    for path in ("docs", "openapi.json", "metrics"):
        page = await http.get(f"https://{api}/{path}")
        findings.append(expect(page.status_code == 404, f"/{path} is hidden", f"/{path} IS PUBLIC"))
    # A page on another site must not read answers with the visitor's cookies.
    for origin, allowed in ((f"https://{web}", True), ("https://example.org", False)):
        reply = await http.get(f"https://{api}/healthz", headers={"origin": origin})
        got = reply.headers.get("access-control-allow-origin") == origin
        findings.append(
            expect(
                got == allowed,
                f"{origin} is {'allowed' if allowed else 'refused'}",
                f"{origin} is {'refused' if allowed else 'ALLOWED'} (CORS_ORIGINS)",
            )
        )
    return findings


async def outside(web: str, api: str, meet: str) -> bool:
    """What the public can see, without any account."""
    async with httpx.AsyncClient(timeout=15) as http:

        async def certificates() -> list[Finding]:
            """Valid for all three names, and not about to end."""
            found = []
            for host in (web, api, meet):
                days = await certificate_days(host)
                detail = f"{host}: {days} days left"
                found.append(expect(days >= _CERTIFICATE_DAYS, detail, detail))
            return found

        async def rooms() -> list[Finding]:
            """The lecture server answers."""
            page = await http.get(f"https://{meet}/config.js")
            return [expect(page.status_code == 200, "answers", f"answers {page.status_code}")]

        return await run(
            {
                "certificates": certificates,
                "site": lambda: check_site(http, web),
                "api": lambda: check_api(http, api, web),
                "meet": rooms,
            }
        )


def main() -> None:
    """Parse the command line and exit with 1 when something failed."""
    parser = argparse.ArgumentParser(prog="edurima.preflight", description=__doc__.split("\n")[0])
    parser.add_argument("--outside", action="store_true", help="check the public addresses instead")
    parser.add_argument("--web", default="www.edurima.com")
    parser.add_argument("--api", default="api.edurima.com")
    parser.add_argument("--meet", default="meet.edurima.com")
    parser.add_argument("--migrations", type=Path, default=Path("migrations"))
    args = parser.parse_args()
    good = asyncio.run(
        outside(args.web, args.api, args.meet)
        if args.outside
        else inside(get_settings(), args.migrations)
    )
    sys.exit(0 if good else 1)


if __name__ == "__main__":
    main()
