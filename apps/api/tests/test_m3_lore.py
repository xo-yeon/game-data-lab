"""Comprehensive M3 Lore verification tests for Game Data Lab."""

from __future__ import annotations

from collections import defaultdict
from typing import Any

from fastapi.testclient import TestClient


def _collect_cursor(
    client: TestClient,
    path: str,
    read_headers: dict[str, str],
    limit: int = 7,
) -> list[dict[str, Any]]:
    collected: list[dict[str, Any]] = []
    after = ""
    while True:
        sep = "&" if "?" in path else "?"
        res = client.get(f"{path}{sep}after={after}&limit={limit}", headers=read_headers)
        assert res.status_code == 200, res.text
        body = res.json()
        for forbidden in ("seed", "config", "incident", "incidents"):
            assert forbidden not in body
        collected.extend(body["items"])
        if not body["has_more"]:
            break
        assert body["next_after"]
        after = body["next_after"]
    return collected


def _find_canon_conflicts(
    relations: list[dict[str, Any]],
) -> list[tuple[dict[str, Any], dict[str, Any]]]:
    """Detect conflicts: same (canon_version_id, subject, predicate), different object, overlapping [valid_from, valid_to]."""
    grouped: dict[tuple[str, str, str], list[dict[str, Any]]] = defaultdict(list)
    for rel in relations:
        key = (rel["canon_version_id"], rel["subject"], rel["predicate"])
        grouped[key].append(rel)

    conflicts: list[tuple[dict[str, Any], dict[str, Any]]] = []
    for group in grouped.values():
        for i in range(len(group)):
            for j in range(i + 1, len(group)):
                a, b = group[i], group[j]
                if a["object"] == b["object"]:
                    continue
                # Overlap check (assuming valid intervals or raw bounds)
                a_lo, a_hi = min(a["valid_from"], a["valid_to"]), max(
                    a["valid_from"], a["valid_to"]
                )
                b_lo, b_hi = min(b["valid_from"], b["valid_to"]), max(
                    b["valid_from"], b["valid_to"]
                )
                if max(a_lo, b_lo) <= min(a_hi, b_hi):
                    conflicts.append((a, b))
    return conflicts


def test_m3_baseline_has_passages_shared_ids_control_groups_and_zero_conflicts(
    client: TestClient,
    admin_headers: dict[str, str],
    read_headers: dict[str, str],
) -> None:
    res = client.post(
        "/api/v1/worlds",
        json={
            "world_id": "w_lore_ok",
            "name": "Solstice Lore Baseline",
            "seed": 3030,
            "config": {"user_count": 30},
        },
        headers=admin_headers,
    )
    assert res.status_code == 201

    for day in range(4):
        d = client.post(
            "/api/v1/worlds/w_lore_ok/days",
            json={"expected_day_index": day},
            headers=admin_headers,
        )
        assert d.status_code == 200

    canon_versions = _collect_cursor(
        client, "/api/v1/worlds/w_lore_ok/canon-versions", read_headers
    )
    documents = _collect_cursor(
        client, "/api/v1/worlds/w_lore_ok/lore/documents", read_headers
    )
    passages = _collect_cursor(
        client, "/api/v1/worlds/w_lore_ok/lore/passages", read_headers
    )
    entities = _collect_cursor(
        client, "/api/v1/worlds/w_lore_ok/lore/entities", read_headers
    )
    relations = _collect_cursor(
        client, "/api/v1/worlds/w_lore_ok/lore/relations", read_headers
    )

    assert len(canon_versions) >= 2  # CV-001 and CV-002
    assert len(documents) >= 6
    assert len(passages) >= 15
    assert len(entities) >= 35
    assert len(relations) >= 15

    # Exact ID sharing between M2 items/characters and M3 entities
    m2_items = _collect_cursor(client, "/api/v1/worlds/w_lore_ok/items", read_headers)
    m2_chars = _collect_cursor(
        client, "/api/v1/worlds/w_lore_ok/characters", read_headers
    )
    entity_ids = {e["entity_id"] for e in entities}
    for it in m2_items:
        assert it["item_id"] in entity_ids
    for ch in m2_chars:
        assert ch["character_id"] in entity_ids

    # Zero orphan references, every relation has a supporting passage, zero timeline errors, zero conflicts
    cv_ids = {cv["canon_version_id"] for cv in canon_versions}
    doc_ids = {doc["document_id"] for doc in documents}
    passage_ids = {psg["passage_id"] for psg in passages}

    for psg in passages:
        assert psg["document_id"] in doc_ids

    for rel in relations:
        assert rel["canon_version_id"] in cv_ids
        assert rel["subject"] in entity_ids
        assert rel["object"] in entity_ids
        assert rel["passage_id"] is not None
        assert rel["passage_id"] in passage_ids
        assert rel["valid_from"] <= rel["valid_to"]

    assert _find_canon_conflicts(relations) == []

    # Control Group A: Non-overlapping eras in same CV-001 (NOT a conflict)
    stationed = [
        r
        for r in relations
        if r["canon_version_id"] == "CV-001"
        and r["subject"] == "CHR-001"
        and r["predicate"] == "stationed_at"
    ]
    assert len(stationed) == 2
    assert {r["object"] for r in stationed} == {"LOC-001", "LOC-002"}

    # Control Group B: Cross-version canon revision (CV-001 vs CV-002, NOT a conflict)
    ashcrown_factions = {
        r["canon_version_id"]: r["object"]
        for r in relations
        if r["subject"] == "CHR-002" and r["predicate"] == "belongs_to_faction"
    }
    assert ashcrown_factions == {"CV-001": "FAC-001", "CV-002": "FAC-002"}

    # Verify content_published events appear in /events with required DESIGN payload fields
    events: list[dict[str, Any]] = []
    after_seq = 0
    while True:
        page = client.get(
            f"/api/v1/worlds/w_lore_ok/events?after_seq={after_seq}&limit=500",
            headers=read_headers,
        ).json()
        events.extend(page["events"])
        if not page["has_more"]:
            break
        after_seq = page["next_after_seq"]

    pub_events = [e for e in events if e["event_type"] == "content_published"]
    assert len(pub_events) == len(relations)
    for ev in pub_events:
        assert ev["user_id"] is None
        p = ev["payload"]
        for field in (
            "document_id",
            "canon_version",
            "subject",
            "predicate",
            "object",
            "valid_from",
            "valid_to",
        ):
            assert field in p


def test_m3_incidents_canon_conflict_timeline_error_and_missing_source(
    client: TestClient,
    admin_headers: dict[str, str],
    read_headers: dict[str, str],
) -> None:
    res = client.post(
        "/api/v1/worlds",
        json={
            "world_id": "w_lore_inc",
            "name": "Solstice Lore Incidents",
            "seed": 4040,
            "config": {"user_count": 20},
        },
        headers=admin_headers,
    )
    assert res.status_code == 201

    # Register all 3 M3 incidents on Days 1, 2, 3
    assert (
        client.post(
            "/api/v1/worlds/w_lore_inc/incidents",
            json={
                "type": "canon_conflict",
                "start_day": 1,
                "end_day": 1,
                "params": {
                    "canon_version_id": "CV-001",
                    "subject": "CHR-001",
                    "predicate": "belongs_to_faction",
                    "object": "FAC-002",
                    "valid_from": 120,
                    "valid_to": 210,
                },
            },
            headers=admin_headers,
        ).status_code
        == 201
    )
    assert (
        client.post(
            "/api/v1/worlds/w_lore_inc/incidents",
            json={
                "type": "timeline_error",
                "start_day": 2,
                "end_day": 2,
                "params": {"subject": "CHR-003", "valid_from": 340, "valid_to": 210},
            },
            headers=admin_headers,
        ).status_code
        == 201
    )
    assert (
        client.post(
            "/api/v1/worlds/w_lore_inc/incidents",
            json={
                "type": "missing_source",
                "start_day": 3,
                "end_day": 3,
                "params": {
                    "subject": "ITM-001",
                    "predicate": "forged_by",
                    "object": "FAC-003",
                },
            },
            headers=admin_headers,
        ).status_code
        == 201
    )

    for day in range(4):
        assert (
            client.post(
                "/api/v1/worlds/w_lore_inc/days",
                json={"expected_day_index": day},
                headers=admin_headers,
            ).status_code
            == 200
        )

    relations = _collect_cursor(
        client, "/api/v1/worlds/w_lore_inc/lore/relations", read_headers, limit=50
    )

    # 1. Exactly 1 canon_conflict pair detected (CHR-001 belongs_to_faction FAC-001 vs FAC-002 in CV-001)
    conflicts = _find_canon_conflicts(relations)
    assert len(conflicts) == 1
    pair = conflicts[0]
    assert pair[0]["subject"] == "CHR-001"
    assert {pair[0]["object"], pair[1]["object"]} == {"FAC-001", "FAC-002"}

    # 2. Exactly 1 timeline_error (valid_from > valid_to)
    bad_timelines = [r for r in relations if r["valid_from"] > r["valid_to"]]
    assert len(bad_timelines) == 1
    assert bad_timelines[0]["subject"] == "CHR-003"

    # 3. Exactly 1 missing_source (passage_id is None)
    unsourced = [r for r in relations if r["passage_id"] is None]
    assert len(unsourced) == 1
    assert unsourced[0]["subject"] == "ITM-001"
    assert unsourced[0]["predicate"] == "forged_by"
