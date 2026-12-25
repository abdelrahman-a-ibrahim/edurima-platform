"""Fixtures shared by the business modules' tests."""

from collections.abc import Iterator

import pytest

from edurima.core.config import DEFAULT_TENANT_ID
from edurima.core.tenancy import reset_current_tenant, set_current_tenant


@pytest.fixture(autouse=True)
def _default_tenant() -> Iterator[None]:
    """Work as Edurima: PostgreSQL refuses rows of an unnamed tenant (#37).

    This is for the tests' own queries. Requests and jobs still set their tenant.
    """
    token = set_current_tenant(DEFAULT_TENANT_ID)
    yield
    reset_current_tenant(token)
