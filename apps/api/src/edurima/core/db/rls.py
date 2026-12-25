"""Row-level security: PostgreSQL itself keeps academies apart (#37).

Every table with a ``tenant_id`` has a policy that shows and accepts only rows
of the tenant named in the transaction's ``app.tenant_id`` setting. Queries
still filter by tenant themselves; the policy is the second lock, for the day
one forgets. With no tenant set nothing is visible: it fails closed.

``core.db.session`` writes the settings at the start of every transaction.
They end with it, so a pooled connection never carries them to someone else.

The policies do not bind superusers. Production's role is an ordinary one; the
tests switch to one too (``tests/conftest.py``).
"""

from typing import Any

from sqlalchemy import event, text
from sqlalchemy.engine import Connection
from sqlalchemy.orm import Session, SessionTransaction

from edurima.core.tenancy import peek_tenant, sees_all_tenants

POLICY = "tenant_isolation"
_CONDITION = (
    "tenant_id = nullif(current_setting('app.tenant_id', true), '')::uuid "
    "OR current_setting('app.all_tenants', true) = 'on'"
)

# Tables with a tenant_id that only the queue's own code reads, for every tenant.
QUEUE_TABLES = frozenset({"jobs", "outbox_events"})


def enable_rls(table: str) -> list[str]:
    """The statements that protect ``table``; a migration runs them for each new table."""
    return [
        f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY",
        # Also for the table's owner, which is the role the application uses.
        f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY",
        f"CREATE POLICY {POLICY} ON {table} USING ({_CONDITION}) WITH CHECK ({_CONDITION})",
    ]


def disable_rls(table: str) -> list[str]:
    """The opposite, for downgrades."""
    return [
        f"DROP POLICY {POLICY} ON {table}",
        f"ALTER TABLE {table} NO FORCE ROW LEVEL SECURITY",
        f"ALTER TABLE {table} DISABLE ROW LEVEL SECURITY",
    ]


_SET_TENANT = text(
    "SELECT set_config('app.tenant_id', :tenant, true), set_config('app.all_tenants', :all, true)"
)


@event.listens_for(Session, "after_begin")
def _name_the_tenant(
    _session: Session, transaction: SessionTransaction, connection: Connection, *_: Any
) -> None:
    """Tell PostgreSQL, for this transaction only, which tenant is working."""
    # A savepoint is inside a transaction that already has the settings.
    if transaction.nested:
        return
    tenant = peek_tenant()
    connection.execute(
        _SET_TENANT,
        {"tenant": str(tenant or ""), "all": "on" if sees_all_tenants() else "off"},
    )
