"""Turn off two-step sign-in for one account that lost its phone and recovery codes.

Ops tool, run by an operator after checking the person's identity out of band
(never on a request by email alone). It ends all of the account's sessions; an
admin or instructor is asked to set up a new authenticator at the next login.

    uv run python scripts/reset_mfa.py someone@example.com
    uv run python scripts/reset_mfa.py someone@example.com --tenant <tenant uuid>

In the cluster, run it inside the API pod so it uses the production settings.
"""

import argparse
import asyncio
import sys
from uuid import UUID

from edurima.core.config import DEFAULT_TENANT_ID, get_settings
from edurima.core.db.session import create_database
from edurima.core.tenancy import reset_current_tenant, set_current_tenant
from edurima.models import import_all_models
from edurima.modules.auth import service


async def main(email: str, tenant_id: UUID) -> int:
    """Reset MFA for ``email`` in ``tenant_id``; returns the process exit code."""
    # Register every table so foreign keys resolve, as the app does at start.
    import_all_models()
    database = create_database(get_settings())
    # Every query is tenant-scoped, as in a request.
    token = set_current_tenant(tenant_id)
    try:
        # One transaction: either everything is reset or nothing is.
        async with database.write_factory() as session, session.begin():
            found = await service.mfa_reset(session, email.strip().lower())
    finally:
        reset_current_tenant(token)
        await database.dispose()
    # Say what happened without printing anything secret.
    if not found:
        print(f"No account with email {email} in tenant {tenant_id}.", file=sys.stderr)
        return 1
    print(f"Two-step sign-in reset for {email}; all their sessions ended.")
    return 0


if __name__ == "__main__":
    # Arguments: the email, and optionally the tenant (defaults to Edurima's own).
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("email")
    parser.add_argument("--tenant", type=UUID, default=DEFAULT_TENANT_ID)
    args = parser.parse_args()
    sys.exit(asyncio.run(main(args.email, args.tenant)))
