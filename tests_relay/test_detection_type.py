"""FIX-01: the type of a clip is the most precise one seen while it records.

In hybrid mode ONVIF opens the sequence as ``any_motion``; the cloud alert that says
``person`` arrives a little later, while the clip is still recording.
"""

from __future__ import annotations

import shutil
import time
from pathlib import Path
from typing import Any

import httpx
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec
from fastapi.testclient import TestClient

import relay.recorder as recorder_module
from conftest import Phone, make_settings, wait_until
from relay.app import create_app
from relay.events import collapse_id
from test_api import detections, serial_of

CLIP_SECONDS = 5
APNS_TOKEN = "ab" * 32


class RecordedPushes:
    """Stands in for the APNs HTTP client: keeps the headers of every push sent."""

    def __init__(self) -> None:
        self.headers: list[dict[str, str]] = []

    def collapse_ids(self) -> list[str]:
        return [h.get("apns-collapse-id", "") for h in self.headers]


@pytest.fixture
def app(tmp_path: Path, backend: Any) -> Any:
    """The shared `app`, with APNs configured so that pushes are really built."""
    key_file = tmp_path / "apns.p8"
    key = ec.generate_private_key(ec.SECP256R1())
    key_file.write_bytes(
        key.private_bytes(
            serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()
        )
    )
    key_file.chmod(0o600)
    settings = make_settings(
        tmp_path,
        RELAY_APNS_KEY_ID="KEYID12345",
        RELAY_APNS_TEAM_ID="TEAMID1234",
        RELAY_APNS_BUNDLE_ID="fr.test.app",
        RELAY_APNS_KEY_FILE=str(key_file),
    )
    return create_app(settings, backend)


@pytest.fixture
def pushes(monkeypatch: Any) -> RecordedPushes:
    recorded = RecordedPushes()

    class FakeAsyncClient:
        def __init__(self, **_: Any) -> None:
            pass

        async def post(self, url: str, json: Any = None, headers: dict[str, str] | None = None) -> Any:
            recorded.headers.append({k.lower(): v for k, v in (headers or {}).items()})
            return httpx.Response(200)

        async def aclose(self) -> None:
            pass

    monkeypatch.setattr(httpx, "AsyncClient", FakeAsyncClient)
    return recorded


@pytest.fixture
def person_camera(relay: Any, camera_id: str, monkeypatch: Any) -> str:
    """A camera set to `person`, recording clips of CLIP_SECONDS."""
    if shutil.which("ffmpeg") is None:
        pytest.skip("ffmpeg not installed")
    monkeypatch.setattr(recorder_module, "CLIP_LENGTHS", (CLIP_SECONDS, 30, 60))
    relay.store.update_camera_settings(camera_id, {"clip_length": CLIP_SECONDS, "detection_type": "person"})
    return camera_id


def clips(relay: Any) -> list[dict[str, Any]]:
    return relay.store.list_clips(day=None, camera_id=None, clip_type=None, before=None, limit=5)


def clip_created(relay: Any) -> list[dict[str, Any]]:
    return [e for e in relay.store.events_after(0) if e["kind"] == "clip.created"]


def detections_ready(relay: Any, count: int) -> bool:
    return wait_until(lambda: len(detections(relay)) >= count, 3)


def test_a_person_alert_during_an_any_motion_clip_retypes_it(
    relay: Any, client: TestClient, person_camera: str, backend: Any
) -> None:
    # Given
    serial = serial_of(relay, person_camera)

    # When
    backend.trigger_motion(serial, "any_motion")
    assert detections_ready(relay, 1)  # triggering stays immediate
    time.sleep(2)
    backend.trigger_motion(serial, "person")
    assert wait_until(lambda: clips(relay), 40)

    # Then
    assert [c["type"] for c in clips(relay)] == ["person"]
    assert [e["payload"]["type"] for e in clip_created(relay)] == ["person"]
    assert [e["payload"]["type"] for e in detections(relay)] == ["any_motion", "person"]


def test_the_precise_detection_replaces_the_first_notification(
    relay: Any, client: TestClient, phone: Phone, person_camera: str, backend: Any, pushes: RecordedPushes
) -> None:
    # Given
    assert client.put(
        "/v1/devices/me/push", json={"apns_token": APNS_TOKEN}, headers=phone.headers
    ).status_code == 204
    serial = serial_of(relay, person_camera)

    # When
    backend.trigger_motion(serial, "any_motion")
    assert detections_ready(relay, 1)
    time.sleep(2)
    backend.trigger_motion(serial, "person")
    wait_until(lambda: len(pushes.headers) >= 2, 10)

    # Then
    ids = pushes.collapse_ids()
    assert len(ids) == 2 and ids[0] != "" and ids[0] == ids[1], f"apns-collapse-id of each push: {ids}"
    assert wait_until(lambda: clips(relay), 40)  # let the recording end before teardown


def test_a_clip_no_precise_alert_confirms_is_kept_as_any_motion(
    relay: Any, client: TestClient, person_camera: str, backend: Any
) -> None:
    # Given
    serial = serial_of(relay, person_camera)

    # When
    backend.trigger_motion(serial, "any_motion")
    assert wait_until(lambda: clips(relay), 40)

    # Then
    assert [c["type"] for c in clips(relay)] == ["any_motion"]
    assert [e["payload"]["type"] for e in detections(relay)] == ["any_motion"]


def test_a_person_alert_alone_stays_a_person_clip(
    relay: Any, client: TestClient, person_camera: str, backend: Any
) -> None:
    # Given
    serial = serial_of(relay, person_camera)

    # When
    backend.trigger_motion(serial, "person")
    assert wait_until(lambda: clips(relay), 40)

    # Then
    assert [c["type"] for c in clips(relay)] == ["person"]
    assert [e["payload"]["type"] for e in detections(relay)] == ["person"]


def test_a_repeat_of_the_same_type_republishes_nothing(
    relay: Any, client: TestClient, person_camera: str, backend: Any
) -> None:
    # Given
    serial = serial_of(relay, person_camera)

    # When
    backend.trigger_motion(serial, "any_motion")
    assert detections_ready(relay, 1)
    time.sleep(2)
    backend.trigger_motion(serial, "any_motion")
    assert wait_until(lambda: clips(relay), 40)

    # Then
    assert [c["type"] for c in clips(relay)] == ["any_motion"]
    assert [e["payload"]["type"] for e in detections(relay)] == ["any_motion"]


def test_a_precise_type_is_not_replaced_by_another_one(
    relay: Any, client: TestClient, person_camera: str, backend: Any
) -> None:
    # Given
    serial = serial_of(relay, person_camera)

    # When
    backend.trigger_motion(serial, "any_motion")
    assert detections_ready(relay, 1)
    time.sleep(1)
    backend.trigger_motion(serial, "person")
    assert detections_ready(relay, 2)
    time.sleep(1)
    backend.trigger_motion(serial, "animal")
    assert wait_until(lambda: clips(relay), 40)

    # Then
    assert [c["type"] for c in clips(relay)] == ["person"]
    assert [e["payload"]["type"] for e in detections(relay)] == ["any_motion", "person"]


def test_one_detection_has_one_collapse_id() -> None:
    # Given
    first = {"camera_id": "cam", "detected_at": 100, "type": "any_motion"}
    precise = {**first, "type": "person"}
    later = {**first, "detected_at": 200}

    # When
    ids = [collapse_id("camera.detection", p) for p in (first, precise, later)]

    # Then
    assert ids[0] and ids[0] == ids[1] and ids[2] != ids[0]
    assert collapse_id("clip.created", first) is None
