"""Account settings: the caller edits their own name and email language (#226)."""

from fastapi.testclient import TestClient

from tests.conftest import requires_db
from tests.modules.test_billing import app_settings, student  # noqa: F401

pytestmark = requires_db


def test_student_changes_email_language_and_name(student: TestClient) -> None:  # noqa: F811
    # Only what is sent changes.
    r = student.patch("/me", json={"locale": "en"})
    assert (r.status_code, r.json()["locale"], r.json()["full_name"]) == (200, "en", "Ahmed")
    assert student.patch("/me", json={"full_name": "منى أحمد"}).json()["locale"] == "en"
    assert student.get("/me").json()["full_name"] == "منى أحمد"


def test_profile_validation_and_protected_fields(student: TestClient) -> None:  # noqa: F811
    assert student.patch("/me", json={"locale": "fr"}).status_code == 422
    assert student.patch("/me", json={"full_name": ""}).status_code == 422
    assert student.patch("/me", json={"full_name": None}).status_code == 422
    # Role and email can't be changed through the profile.
    me = student.patch("/me", json={"role": "admin", "email": "x@y.com"}).json()
    assert me["role"] == "student" and me["email"] != "x@y.com"
    # The CSRF header is required.
    assert (
        student.patch("/me", json={"locale": "en"}, headers={"X-CSRF-Token": ""}).status_code == 403
    )
