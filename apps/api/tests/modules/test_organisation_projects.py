"""Following a project with an organisation in the admin panel (#385)."""

from datetime import timedelta
from typing import Any
from uuid import uuid4

from fastapi.testclient import TestClient

from edurima.core.storage import MemoryStorage
from edurima.modules.organisations.dates import today
from tests.conftest import requires_db
from tests.modules.test_billing import app_settings  # noqa: F401
from tests.modules.test_organisations import admin, new_organisation
from tests.modules.test_waitlist import make_student

pytestmark = requires_db

__all__ = ["admin", "make_student"]


def new_project(admin: TestClient, organisation_id: str, **fields: Any) -> dict[str, Any]:  # noqa: F811
    """A project in the admin panel."""
    body = {"title": "Curriculum, grades 7 to 9", **fields}
    r = admin.post(f"/admin/organisations/{organisation_id}/projects", json=body)
    assert r.status_code == 201, r.text
    return r.json()  # type: ignore[no-any-return]


def add_file(admin: TestClient, project_id: str, name: str = "plan.pdf") -> Any:  # noqa: F811
    """Upload a file the way the browser does."""
    base = f"/admin/projects/{project_id}/files"
    ticket = admin.post(f"{base}/upload", json={"name": name, "size": 4}).json()
    storage = admin.app.state.storage  # type: ignore[attr-defined]
    assert isinstance(storage, MemoryStorage)
    storage.put(ticket["key"], b"plan", "application/octet-stream")
    return admin.post(base, json={"name": name, "key": ticket["key"]})


def test_a_project_from_plan_to_delivery(admin: TestClient) -> None:  # noqa: F811
    school = new_organisation(admin)["id"]
    made = new_project(admin, school, notes="Call on Sunday")
    assert made["stage"] == "planning" and not made["late"] and made["files"] == []
    url = f"/admin/projects/{made['id']}"
    form = {"title": made["title"], "notes": "Unit 1 sent", "stage": "work"}

    # Past its date it is late, until it is delivered.
    form["due_on"] = (today() - timedelta(days=1)).isoformat()
    assert admin.put(url, json=form).json()["late"]
    form["stage"] = "delivered"
    saved = admin.put(url, json=form).json()
    assert not saved["late"] and saved["notes"] == "Unit 1 sent"
    form["starts_on"] = today().isoformat()
    assert admin.put(url, json=form).status_code == 422
    assert admin.put(url, json={**form, "stage": "lost"}).status_code == 422

    # Open projects come first; another organisation's are not in this list.
    second = new_project(admin, school)
    new_project(admin, new_organisation(admin)["id"])
    listed = admin.get("/admin/projects", params={"organisation_id": school}).json()
    assert [p["id"] for p in listed] == [second["id"], made["id"]]
    assert len(admin.get("/admin/projects").json()) >= 3

    # The log says what changed, without the notes.
    log = admin.get("/admin/audit-log", params={"target_type": "project"}).json()
    entries = [e for e in log if e["target_id"] == made["id"]]
    assert {e["action"] for e in entries} == {"project.create", "project.update"}
    assert "Unit 1 sent" not in str(entries) and "Call on Sunday" not in str(entries)


def test_files_of_a_project(admin: TestClient) -> None:  # noqa: F811
    project = new_project(admin, new_organisation(admin)["id"])
    added = add_file(admin, project["id"])
    assert added.status_code == 201, added.text
    [file] = added.json()["files"]
    assert (file["name"], file["bytes"]) == ("plan.pdf", 4)
    assert "plan.pdf" in admin.get(f"/admin/project-files/{file['id']}/download").json()["url"]

    # A program, a file that never arrived, and one from another project.
    base = f"/admin/projects/{project['id']}/files"
    refused = admin.post(f"{base}/upload", json={"name": "run.exe", "size": 4})
    assert refused.json()["reason"] == "attachment_type"
    ticket = admin.post(f"{base}/upload", json={"name": "b.pdf", "size": 4}).json()
    missing = {"name": "b.pdf", "key": ticket["key"]}
    assert admin.post(base, json=missing).status_code == 400
    other = new_project(admin, new_organisation(admin)["id"])
    storage = admin.app.state.storage  # type: ignore[attr-defined]
    storage.put(ticket["key"], b"plan", "application/octet-stream")
    assert admin.post(f"/admin/projects/{other['id']}/files", json=missing).status_code == 400
    # The same upload counts once.
    assert admin.post(base, json=missing).status_code == 201
    assert admin.post(base, json=missing).json()["reason"] == "file_exists"

    left = admin.delete(f"/admin/project-files/{file['id']}").json()["files"]
    assert [f["name"] for f in left] == ["b.pdf"]
    assert admin.get(f"/admin/project-files/{file['id']}/download").status_code == 404


def test_only_for_admins(admin: TestClient, make_student: Any) -> None:  # noqa: F811
    school = new_organisation(admin)["id"]
    project = new_project(admin, school)
    file = add_file(admin, project["id"]).json()["files"][0]
    student = make_student().client
    body = {"title": "Mine"}
    for r in (
        student.get("/admin/projects"),
        student.post(f"/admin/organisations/{school}/projects", json=body),
        student.put(f"/admin/projects/{project['id']}", json=body),
        student.get(f"/admin/project-files/{file['id']}/download"),
        student.delete(f"/admin/project-files/{file['id']}"),
    ):
        assert r.status_code == 403
    assert admin.put(f"/admin/projects/{uuid4()}", json=body).status_code == 404
