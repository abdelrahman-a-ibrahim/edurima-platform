"""Images in community posts (#357): signed upload, scan, clean copy, clean-up."""

import struct
import zlib
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID, uuid4

import pytest
import pyvips
from fastapi.testclient import TestClient
from sqlalchemy import select, update

from edurima.core.antivirus import EICAR, ScannerUnavailableError, TestStringScanner
from edurima.core.config import Settings
from edurima.core.privacy import erase_user_data, export_user_data
from edurima.core.queue.models import Job
from edurima.core.storage import MemoryStorage
from edurima.modules.community import images
from edurima.modules.community.models import CommunityImage
from edurima.modules.media.images import MAX_SIDE, NotAnImageError, clean_image
from tests.conftest import requires_db
from tests.modules.test_billing import _db, app_settings  # noqa: F401
from tests.modules.test_community import Make, _clean, _id, _post, _read, _space, make  # noqa: F401


def _photo(width: int = 60, height: int = 40, *, kind: str = "jpg", turned: bool = False) -> bytes:
    """A picture, left half red, with a GPS position and a camera in its notes."""
    blue = pyvips.Image.black(width, height, bands=3).copy(interpretation="srgb") + [0, 0, 255]
    image = blue.draw_rect([255, 0, 0], 0, 0, width // 2, height, fill=True).cast("uchar")
    image = image.copy()
    text = pyvips.GValue.gstr_type
    image.set_type(text, "exif-ifd0-Model", "SecretCamera")
    image.set_type(text, "exif-ifd3-GPSLatitude", "30/1 2/1 40/1")
    if turned:
        image.set_type(pyvips.GValue.gint_type, "orientation", 6)
    return bytes(image.write_to_buffer(f".{kind}"))


def _open(data: bytes) -> pyvips.Image:
    """The image in a file."""
    return pyvips.Image.new_from_buffer(data, "")


# --- The clean copy --------------------------------------------------------------------------
@pytest.mark.parametrize("kind", ["jpg", "png", "webp"])
def test_a_photo_loses_its_gps_position_and_camera(kind: str) -> None:
    data = _photo(kind=kind)
    assert "exif-ifd3-GPSLatitude" in _open(data).get_fields()  # it was there
    assert b"SecretCamera" in data
    clean = clean_image(data + b"hidden payload")
    copy = _open(clean.data)
    assert copy.get("vips-loader") == "webpload_buffer"
    assert (copy.width, copy.height) == (clean.width, clean.height) == (60, 40)
    assert not [f for f in copy.get_fields() if f.startswith(("exif", "xmp", "icc"))]
    assert b"SecretCamera" not in clean.data and b"hidden payload" not in clean.data


def test_a_sideways_photo_is_turned_and_a_big_one_shrunk() -> None:
    turned = clean_image(_photo(turned=True))
    assert (turned.width, turned.height) == (40, 60)
    red = _open(turned.data)(20, 5)
    assert red[0] > 200 and red[2] < 60
    big = clean_image(_photo(6000, 3000))
    assert (big.width, big.height) == (MAX_SIDE, MAX_SIDE // 2)


def test_see_through_areas_become_white() -> None:
    clear = pyvips.Image.black(10, 10, bands=4).copy(interpretation="srgb")
    copy = _open(clean_image(clear.pngsave_buffer()).data)
    assert not copy.hasalpha() and min(copy(5, 5)) > 250


@pytest.mark.parametrize("suffix", [".jpg", ".png"])
def test_grey_and_cmyk_and_16_bit_files_work(suffix: str) -> None:
    grey = pyvips.Image.black(20, 10) + 128
    # PNG keeps 16 bits per colour; JPEG can hold print colours (CMYK).
    odd = (
        (grey * 256).cast("ushort").copy(interpretation="grey16")
        if suffix == ".png"
        else grey.cast("uchar").colourspace("srgb").colourspace("cmyk")
    )
    copy = _open(clean_image(odd.write_to_buffer(suffix)).data)
    assert (copy.width, copy.height, copy.bands, copy.format) == (20, 10, 3, "uchar")
    assert all(abs(value - 128) < 25 for value in copy(5, 5))


def test_broken_and_bomb_files_are_refused() -> None:
    def chunk(name: bytes, body: bytes) -> bytes:
        """One PNG chunk."""
        crc = struct.pack(">I", zlib.crc32(name + body))
        return struct.pack(">I", len(body)) + name + body + crc

    # A few bytes that announce 50,000 x 50,000 pixels.
    bomb = (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", struct.pack(">IIBBBBB", 50_000, 50_000, 8, 2, 0, 0, 0))
        + chunk(b"IDAT", zlib.compress(b"\0" * 100))
        + chunk(b"IEND", b"")
    )
    # Real images of types we don't accept: their readers are blocked.
    small = pyvips.Image.black(5, 5)
    others = [small.gifsave_buffer(), small.tiffsave_buffer()]
    svg = b'<svg xmlns="http://www.w3.org/2000/svg" width="5" height="5"/>'
    # Cut in the middle: the header is fine, the pixels are not.
    whole = _photo(600, 400)
    for bad in (bomb, whole[: len(whole) // 2], b"\xff\xd8\xff", b"", svg, *others):
        with pytest.raises(NotAnImageError):
            clean_image(bad)


# --- From the browser to the post ------------------------------------------------------------
class DownScanner:
    """A scanner that cannot be reached."""

    async def scan(self, data: bytes) -> str | None:
        raise ScannerUnavailableError("down")


def _files(client: TestClient) -> MemoryStorage:
    """The storage behind this client."""
    return client.app.state.storage  # type: ignore[attr-defined,no-any-return]


def _row(image_id: str) -> CommunityImage:
    """The image in the database."""
    return _db(  # type: ignore[no-any-return]
        lambda s: s.scalar(select(CommunityImage).where(CommunityImage.id == UUID(image_id)))
    )


def _upload(client: TestClient, data: bytes) -> str:
    """Upload one image, as the browser does; returns its id."""
    r = client.post("/community/images", json={"content_type": "image/jpeg", "size": len(data)})
    assert r.status_code == 201, r.text
    assert r.json()["headers"] == {"Content-Type": "image/jpeg"}
    _files(client).put(images.source_key(_row(r.json()["id"])), data, "image/jpeg")
    return str(r.json()["id"])


def _process(client: TestClient, image_id: str, scanner: Any = None) -> None:
    """Run the worker's job."""
    settings = client.app.state.settings  # type: ignore[attr-defined]
    _db(
        lambda s: images.process(
            s, _files(client), scanner or TestStringScanner(), settings, UUID(image_id)
        )
    )


def _deletions(prefix: str) -> int:
    """Queued deletions of files under this prefix."""
    jobs = _db(lambda s: s.scalars(select(Job).where(Job.kind == images.DELETE_JOB)))
    return sum(job.payload.get("prefix") == prefix for job in jobs)


@requires_db
def test_an_image_is_shown_only_after_the_worker_cleaned_it(make: Make) -> None:  # noqa: F811
    admin, member, reader = make("Admin", "admin"), make(), make("Omar Ali")
    image = _upload(member, _photo())
    post = _post(member, _space(admin), images=[{"id": image, "alt": " My cluster "}])
    # The author sees that it is on its way; nobody else sees anything.
    waiting = _read(member, post)["images"]
    seen = [(i["status"], i["url"], i["alt"]) for i in waiting]
    assert seen == [("processing", None, "My cluster")]
    assert _read(reader, post)["images"] == []
    with pytest.raises(ScannerUnavailableError):
        _process(member, image, DownScanner())
    assert _read(reader, post)["images"] == []

    _process(member, image)
    shown = _read(reader, post)["images"][0]
    assert (shown["status"], shown["width"], shown["height"]) == ("ready", 60, 40)
    assert shown["url"].startswith("memory://get/") and "image.webp" in shown["url"]
    assert reader.get("/community/posts").json()["items"][0]["images"][0]["id"] == image
    # The original, with its GPS position, is deleted now and after its URL expired.
    row = _row(image)
    assert _deletions(images.source_key(row)) == 2
    assert b"SecretCamera" not in _files(member).contents[images.clean_key(row)]


@requires_db
@pytest.mark.parametrize("data", [_photo() + EICAR, b"<svg onload=alert(1)>", b"\xff\xd8\xff bad"])
def test_infected_and_fake_images_are_never_shown(make: Make, data: bytes) -> None:  # noqa: F811
    admin, member, reader = make("Admin", "admin"), make(), make("Omar Ali")
    image = _upload(member, data)
    post = _post(member, _space(admin), images=[{"id": image}])
    _process(member, image)
    assert [i["status"] for i in _read(member, post)["images"]] == ["rejected"]
    assert _read(reader, post)["images"] == []
    row = _row(image)
    assert images.clean_key(row) not in _files(member).objects
    assert _deletions(images.source_key(row)) == 2


@requires_db
def test_only_finished_uploads_of_the_author(
    make: Make,  # noqa: F811
    app_settings: Settings,  # noqa: F811
) -> None:
    admin, member, other = make("Admin", "admin"), make(), make("Omar Ali")
    space = _space(admin)

    def publish(client: TestClient, *ids: str) -> tuple[int, str | None]:
        """Try to publish with these images."""
        body = {"space_id": space, "kind": "question", "title": "With images", "body": "x"}
        r = client.post("/community/posts", json=body | {"images": [{"id": i} for i in ids]})
        return r.status_code, r.json().get("reason")

    mine = _upload(member, _photo())
    ticket = {"content_type": "image/jpeg", "size": 10}
    unfinished = member.post("/community/images", json=ticket).json()["id"]
    missing = (400, "image_missing")
    assert publish(other, mine) == missing
    assert publish(member, unfinished) == missing
    assert publish(member, str(uuid4())) == missing
    assert publish(member, mine, mine) == (400, "too_many_images")
    assert publish(member, *(str(uuid4()) for _ in range(5)))[0] == 422
    assert member.get("/community/posts").json()["items"] == []  # nothing half published
    assert publish(member, mine)[0] == 201
    assert publish(member, mine) == missing  # already on another post

    too_large = app_settings.community_image_max_bytes + 1
    for content_type, size, reason in (
        ("image/svg+xml", 10, "image_type"),
        ("image/png", too_large, "image_size"),
    ):
        r = member.post("/community/images", json={"content_type": content_type, "size": size})
        assert (r.status_code, r.json()["reason"]) == (400, reason)


@requires_db
def test_editing_images_and_dropping_unused_ones(make: Make) -> None:  # noqa: F811
    admin, member = make("Admin", "admin"), make()
    first, second, third = (_upload(member, _photo()) for _ in range(3))
    post = _post(member, _space(admin), images=[{"id": first}, {"id": second}])
    text = {"title": "Better title", "body": "x"}

    def on_post() -> list[str]:
        """The post's images, in order."""
        return [i["id"] for i in _read(member, post)["images"]]

    member.put(f"/community/posts/{post}", json=text)
    assert on_post() == [first, second]  # left out: they stay
    new = text | {"images": [{"id": third}, {"id": first, "alt": "A pod"}]}
    assert member.put(f"/community/posts/{post}", json=new).status_code == 204
    assert on_post() == [third, first]
    assert _read(member, post)["images"][1]["alt"] == "A pod"

    # The dropped one goes after a day, files included.
    _db(images.drop_unused)
    assert _row(second) is not None
    old = datetime.now(UTC) - timedelta(days=2)
    _db(lambda s: s.execute(update(CommunityImage).values(updated_at=old)))
    folder = images.source_key(_row(second)).removesuffix("source")
    assert _db(images.drop_unused) == 1
    assert _row(second) is None and _row(first) is not None
    assert _deletions(folder) == 2


@requires_db
def test_images_leave_with_the_account(make: Make) -> None:  # noqa: F811
    admin, member = make("Admin", "admin"), make()
    image = _upload(member, _photo())
    _post(member, _space(admin), images=[{"id": image, "alt": "My desk"}])
    folder = images.source_key(_row(image)).split(image)[0]
    data = _db(lambda s: export_user_data(s, _id(member)))
    assert data["community_images"][0]["alt"] == "My desk"
    _db(lambda s: erase_user_data(s, _id(member)))
    assert _row(image) is None
    assert _deletions(folder) == 2
