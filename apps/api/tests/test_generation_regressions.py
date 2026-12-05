"""Regression coverage for world upgrades, day generation, and incident recovery."""

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import delete
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from gdl.models import Incident, LorePassage, Player, Wallet, World


def test_invalid_incidents_can_be_recovered_without_blocking_generation(
    client: TestClient, db_session: Session, admin_headers: dict[str, str]
) -> None:
    root = "/api/v1/worlds/incident-regression"
    assert client.post(
        "/api/v1/worlds",
        json={"world_id": "incident-regression", "name": "Incident regression"},
        headers=admin_headers,
    ).status_code == 201
    assert client.post(
        root + "/incidents",
        json={"type": "refund_spike", "start_day": 0, "end_day": 0, "params": {"refund_rate": "bad"}},
        headers=admin_headers,
    ).status_code == 422

    db_session.add(Incident(
        world_id="incident-regression", incident_id="INC-0001", type="refund_spike",
        start_day=0, end_day=0, params={"refund_rate": "bad"},
    ))
    db_session.commit()
    assert client.post(
        root + "/days", json={"expected_day_index": 0}, headers=admin_headers,
    ).status_code == 409
    cancel = root + "/incidents/INC-0001/cancel"
    assert client.post(cancel, headers=admin_headers).status_code == 204
    assert client.post(
        root + "/days", json={"expected_day_index": 0}, headers=admin_headers,
    ).status_code == 200
    assert client.post(
        root + "/incidents",
        json={"type": "farming", "start_day": 0, "end_day": 1},
        headers=admin_headers,
    ).status_code == 422

    def register(_: int) -> str:
        response = client.post(
            root + "/incidents",
            json={"type": "farming", "start_day": 1, "end_day": 2},
            headers=admin_headers,
        )
        assert response.status_code == 201, response.text
        return str(response.json()["incident_id"])

    with ThreadPoolExecutor(max_workers=4) as pool:
        incident_ids = set(pool.map(register, range(4)))

    assert len(incident_ids) == 4
    assert "INC-0001" not in incident_ids
    assert client.post(cancel, headers=admin_headers).status_code == 204
    assert client.post(
        root + "/days", json={"expected_day_index": 1}, headers=admin_headers,
    ).status_code == 200
    ongoing = incident_ids.pop()
    assert client.post(root + f"/incidents/{ongoing}/cancel", headers=admin_headers).status_code == 204
    incidents = client.get(root + "/incidents", headers=admin_headers).json()["incidents"]
    assert next(item for item in incidents if item["incident_id"] == ongoing)["end_day"] == 1


def test_legacy_world_initializes_m2_catalogs_when_generating(
    client: TestClient,
    db_session: Session,
    admin_headers: dict[str, str],
    read_headers: dict[str, str],
) -> None:
    world_id = "legacy-regression"
    root = f"/api/v1/worlds/{world_id}"
    db_session.add(World(
        world_id=world_id, name="Legacy regression", seed=42,
        epoch_start_utc=datetime(2026, 1, 1, tzinfo=timezone.utc),
        config={
            "user_count": 10, "daily_login_rate": 1.0, "iap_purchase_probability": 1.0,
            "domains": {"m3_lore": False, "m4_qa": False, "m2_liveops": False},
        },
    ))
    db_session.flush()
    user_ids = [f"U{i:04d}" for i in range(1, 11)]
    db_session.add_all(
        Player(world_id=world_id, user_id=user_id, segment="midcore", country="KR", platform="pc")
        for user_id in user_ids
    )
    db_session.flush()
    db_session.add_all(
        Wallet(world_id=world_id, user_id=user_id, currency=currency)
        for user_id in user_ids for currency in ("gold", "gem")
    )
    db_session.commit()

    patched = client.patch(
        root + "/config", json={"domains": {"m2_monetization": True}}, headers=admin_headers,
    )
    assert patched.status_code == 200
    assert patched.json()["config"]["domains"]["m3_lore"] is False
    assert patched.json()["config"]["domains"]["m2_liveops"] is False
    assert client.post(
        root + "/days", json={"expected_day_index": 0}, headers=admin_headers,
    ).status_code == 200
    for resource in ("items", "gacha-tables", "quests", "stage-attempts", "purchases"):
        assert client.get(root + "/" + resource, headers=read_headers).json()["items"]
    assert not client.get(root + "/liveops-events", headers=read_headers).json()["items"]


def test_lore_activated_late_preserves_controls_and_evidence(
    client: TestClient,
    db_session: Session,
    admin_headers: dict[str, str],
    read_headers: dict[str, str],
) -> None:
    world_id = "lore-late"
    root = f"/api/v1/worlds/{world_id}"
    assert client.post(
        "/api/v1/worlds",
        json={"world_id": world_id, "name": "Late lore", "config": {
            "user_count": 10, "domains": {"m3_lore": False, "m4_qa": False},
        }},
        headers=admin_headers,
    ).status_code == 201
    for day in range(2):
        assert client.post(
            root + "/days", json={"expected_day_index": day}, headers=admin_headers,
        ).status_code == 200

    assert client.patch(
        root + "/config", json={"domains": {"m3_lore": True}}, headers=admin_headers,
    ).status_code == 200
    for params in (
        {"subject": "CHR-999"},
        {"object": "FAC-001"},
        {"valid_from": 251, "valid_to": 260},
        {"canon_version_id": "CV-002"},
    ):
        response = client.post(
            root + "/incidents",
            json={"type": "canon_conflict", "start_day": 2, "end_day": 2, "params": params},
            headers=admin_headers,
        )
        assert response.status_code == 422, response.text

    for day in (2, 3):
        assert client.post(
            root + "/days", json={"expected_day_index": day}, headers=admin_headers,
        ).status_code == 200
    canon = client.get(root + "/canon-versions", headers=read_headers).json()["items"]
    assert [(row["canon_version_id"], row["introduced_day"]) for row in canon] == [
        ("CV-001", 2), ("CV-002", 3),
    ]
    relations = client.get(
        root + "/lore/relations?canon_version_id=CV-002&limit=1", headers=read_headers,
    ).json()
    assert relations["has_more"]
    first = relations["items"][0]
    second = client.get(
        root + "/lore/relations?canon_version_id=CV-002&limit=1",
        headers=read_headers, params={"after": relations["next_after"]},
    ).json()["items"][0]
    assert first["relation_id"] != second["relation_id"]
    assert first["canon_version_id"] == second["canon_version_id"] == "CV-002"

    published = [
        event["payload"] for event in client.get(
            root + "/events?limit=1000", headers=read_headers,
        ).json()["events"] if event["event_type"] == "content_published"
    ]
    assert any(
        event["relation_id"] == first["relation_id"] and event["passage_id"] == first["passage_id"]
        for event in published
    )
    with pytest.raises(IntegrityError):
        db_session.execute(delete(LorePassage).where(
            LorePassage.world_id == world_id, LorePassage.passage_id == first["passage_id"],
        ))
    db_session.rollback()
    db_session.execute(delete(World).where(World.world_id == world_id))
    db_session.commit()


def test_reverted_version_and_daily_records_appear_in_event_stream(
    client: TestClient, admin_headers: dict[str, str], read_headers: dict[str, str],
) -> None:
    root = "/api/v1/worlds/rollback-regression"
    assert client.post(
        "/api/v1/worlds",
        json={"world_id": "rollback-regression", "name": "Rollback", "config": {
            "user_count": 20, "daily_login_rate": 1.0, "domains": {"m4_qa": False},
        }},
        headers=admin_headers,
    ).status_code == 201
    for day, version in enumerate(("1.0.0", "1.1.0", "1.0.0")):
        assert client.patch(
            root + "/config", json={"game_version": version}, headers=admin_headers,
        ).status_code == 200
        assert client.post(
            root + "/days", json={"expected_day_index": day}, headers=admin_headers,
        ).status_code == 200
    patches = client.get(root + "/patches", headers=read_headers).json()["items"]
    assert [(patch["release_day"], patch["game_version"]) for patch in patches] == [
        (0, "1.0.0"), (1, "1.1.0"), (2, "1.0.0"),
    ]
    events = client.get(root + "/events?limit=1000", headers=read_headers).json()["events"]
    assert {event["event_type"] for event in events} >= {
        "patch_released", "notice_published", "liveops_started", "stage_attempted",
        "report_created", "ticket_created", "review_posted",
    }
    attempts = {
        event["payload"]["attempt_id"]: event for event in events
        if event["event_type"] == "stage_cleared"
    }
    quests = {
        quest["quest_id"]: quest["stage_id"]
        for quest in client.get(root + "/quests", headers=read_headers).json()["items"]
    }
    for event in (event for event in events if event["event_type"] == "quest_completed"):
        assert any(
            stage["user_id"] == event["user_id"]
            and stage["payload"]["stage_id"] == quests[event["payload"]["quest_id"]]
            and stage["virtual_tick"] <= event["virtual_tick"]
            for stage in attempts.values()
        )
