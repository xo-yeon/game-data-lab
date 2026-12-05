"""Comprehensive M4 QA, Observability, and Cross-Domain Cascade verification tests."""

from __future__ import annotations

from collections import Counter
import re
from typing import Any

from fastapi.testclient import TestClient


def _collect_cursor(
    client: TestClient,
    path: str,
    read_headers: dict[str, str],
    limit: int = 25,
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


def _collect_all_events(
    client: TestClient, world_id: str, read_headers: dict[str, str]
) -> list[dict[str, Any]]:
    events: list[dict[str, Any]] = []
    after_seq = 0
    while True:
        page = client.get(
            f"/api/v1/worlds/{world_id}/events?after_seq={after_seq}&limit=1000",
            headers=read_headers,
        ).json()
        events.extend(page["events"])
        if not page["has_more"]:
            break
        after_seq = page["next_after_seq"]
    return events


def test_m4_baseline_observability_trace_linkage_and_zero_orphans(
    client: TestClient,
    admin_headers: dict[str, str],
    read_headers: dict[str, str],
) -> None:
    assert (
        client.post(
            "/api/v1/worlds",
            json={
                "world_id": "w_qa_base",
                "name": "Solstice QA Baseline",
                "seed": 5050,
                "config": {"user_count": 40},
            },
            headers=admin_headers,
        ).status_code
        == 201
    )

    assert (
        client.post(
            "/api/v1/worlds/w_qa_base/days",
            json={"expected_day_index": 0},
            headers=admin_headers,
        ).status_code
        == 200
    )

    patches = _collect_cursor(client, "/api/v1/worlds/w_qa_base/patches", read_headers)
    builds = _collect_cursor(client, "/api/v1/worlds/w_qa_base/builds", read_headers)
    test_cases = _collect_cursor(
        client, "/api/v1/worlds/w_qa_base/test-cases", read_headers
    )
    test_runs = _collect_cursor(
        client, "/api/v1/worlds/w_qa_base/test-runs", read_headers
    )
    api_requests = _collect_cursor(
        client, "/api/v1/worlds/w_qa_base/api-requests", read_headers
    )
    spans = _collect_cursor(client, "/api/v1/worlds/w_qa_base/traces", read_headers)
    logs = _collect_cursor(client, "/api/v1/worlds/w_qa_base/logs", read_headers)
    service_incidents = _collect_cursor(
        client, "/api/v1/worlds/w_qa_base/service-incidents", read_headers
    )
    recovery_actions = _collect_cursor(
        client, "/api/v1/worlds/w_qa_base/recovery-actions", read_headers
    )

    assert len(builds) == 1
    assert len(test_cases) == 10
    assert len(test_runs) == 10
    assert all(r["status"] == "passed" for r in test_runs)
    assert len(api_requests) >= 24
    assert len(spans) == len(api_requests) * 2
    assert len(logs) == len(api_requests)
    assert service_incidents == []
    assert recovery_actions == []

    # Zero orphan references across builds, patches, test_cases, traces, spans, logs, players
    patch_ids = {p["patch_id"] for p in patches}
    build_ids = {b["build_id"] for b in builds}
    tc_ids = {tc["test_case_id"] for tc in test_cases}
    span_by_id = {s["span_id"]: s for s in spans}
    trace_ids = {r["trace_id"] for r in api_requests}

    for b in builds:
        assert b["patch_id"] in patch_ids
    for tr in test_runs:
        assert tr["build_id"] in build_ids
        assert tr["test_case_id"] in tc_ids
    for s in spans:
        assert s["trace_id"] in trace_ids
        assert s["build_id"] in build_ids
        if s["parent_span_id"] is not None:
            assert s["parent_span_id"] in span_by_id
    for lg in logs:
        assert lg["trace_id"] in trace_ids
        assert lg["span_id"] in span_by_id
        assert span_by_id[lg["span_id"]]["trace_id"] == lg["trace_id"]

    # Anonymous (user_id=None) and authenticated api_request events both present & linked by trace_id
    events = _collect_all_events(client, "w_qa_base", read_headers)
    api_ev = [e for e in events if e["event_type"] == "api_request"]
    assert len(api_ev) == len(api_requests)
    assert any(e["user_id"] is None for e in api_ev)
    assert any(e["user_id"] is not None for e in api_ev)
    for ev in api_ev:
        p = ev["payload"]
        assert p["trace_id"] in trace_ids
        assert isinstance(p["route"], str)
        assert isinstance(p["status_code"], int)
        assert isinstance(p["latency_ms"], int)


def test_m4_all_five_incidents_and_cross_domain_cascade(
    client: TestClient,
    admin_headers: dict[str, str],
    read_headers: dict[str, str],
) -> None:
    cfg = {"user_count": 100, "daily_login_rate": 0.75}
    for wid in ("w_qa_clean", "w_qa_fault"):
        assert (
            client.post(
                "/api/v1/worlds",
                json={"world_id": wid, "name": wid, "seed": 8080, "config": cfg},
                headers=admin_headers,
            ).status_code
            == 201
        )

    # Register all 5 M4 incidents across Days 1..4 on w_qa_fault
    incidents_to_register = [
        {
            "type": "regression_after_patch",
            "start_day": 1,
            "end_day": 1,
            "params": {"route": "/api/v1/gacha/pull", "count": 18},
        },
        {
            "type": "api_5xx",
            "start_day": 2,
            "end_day": 2,
            "params": {"route": "/api/v1/gacha/pull", "count": 16},
        },
        {
            "type": "timeout",
            "start_day": 3,
            "end_day": 3,
            "params": {"route": "/api/v1/shop/buy", "count": 14},
        },
        {
            "type": "duplicate_request",
            "start_day": 4,
            "end_day": 4,
            "params": {"route": "/api/v1/quests/claim", "groups": 8},
        },
        {
            "type": "flaky_test",
            "start_day": 4,
            "end_day": 4,
            "params": {"test_case_id": "TC-005"},
        },
    ]
    for inc in incidents_to_register:
        assert (
            client.post(
                "/api/v1/worlds/w_qa_fault/incidents",
                json=inc,
                headers=admin_headers,
            ).status_code
            == 201
        )

    for day in range(5):
        if day == 1:
            # Release patch 1.1.0 on both worlds on Day 1
            for wid in ("w_qa_clean", "w_qa_fault"):
                assert (
                    client.patch(
                        f"/api/v1/worlds/{wid}/config",
                        json={"game_version": "1.1.0"},
                        headers=admin_headers,
                    ).status_code
                    == 200
                )
        for wid in ("w_qa_clean", "w_qa_fault"):
            assert (
                client.post(
                    f"/api/v1/worlds/{wid}/days",
                    json={"expected_day_index": day},
                    headers=admin_headers,
                ).status_code
                == 200
            )

    builds = _collect_cursor(client, "/api/v1/worlds/w_qa_fault/builds", read_headers)
    test_runs = _collect_cursor(
        client, "/api/v1/worlds/w_qa_fault/test-runs", read_headers
    )
    api_reqs = _collect_cursor(
        client, "/api/v1/worlds/w_qa_fault/api-requests", read_headers
    )
    spans = _collect_cursor(client, "/api/v1/worlds/w_qa_fault/traces", read_headers)
    logs = _collect_cursor(client, "/api/v1/worlds/w_qa_fault/logs", read_headers)
    service_incs = _collect_cursor(
        client, "/api/v1/worlds/w_qa_fault/service-incidents", read_headers
    )
    rec_actions = _collect_cursor(
        client, "/api/v1/worlds/w_qa_fault/recovery-actions", read_headers
    )

    # 1. regression_after_patch (Day 1): build 1.1.0 rolled back + critical tests failed + sev1 incident + rollback action
    b_110 = next(b for b in builds if b["game_version"] == "1.1.0")
    assert b_110["status"] == "rolled_back"
    day1_failed_runs = [
        tr for tr in test_runs if tr["day_index"] == 1 and tr["status"] == "failed"
    ]
    assert len(day1_failed_runs) >= 3
    assert any(a["action_type"] == "rollback" for a in rec_actions)

    # 2. api_5xx (Day 2): HTTP 5xx spike + ERROR logs + restart recovery
    day2_5xx = [
        r for r in api_reqs if r["day_index"] == 2 and 500 <= r["status_code"] < 600
    ]
    assert len(day2_5xx) >= 16
    assert any(lg["day_index"] == 2 and lg["level"] == "ERROR" for lg in logs)
    assert any(a["day_index"] == 2 and a["action_type"] == "restart" for a in rec_actions)

    # 3. timeout (Day 3): HTTP 504 + latency >= 3000ms + timeout spans
    day3_to = [
        r for r in api_reqs if r["day_index"] == 3 and r["status_code"] == 504 and r["latency_ms"] >= 3000
    ]
    assert len(day3_to) >= 14
    assert any(s["day_index"] == 3 and s["status"] == "timeout" for s in spans)

    # 4. duplicate_request (Day 4): repeated identical request_key groups
    day4_keys = Counter(r["request_key"] for r in api_reqs if r["day_index"] == 4)
    dup_keys = [k for k, cnt in day4_keys.items() if cnt >= 3]
    assert len(dup_keys) >= 8

    # 5. flaky_test (Day 4): TC-005 oscillates across statuses on same build
    day4_tc5 = [
        tr for tr in test_runs if tr["day_index"] == 4 and tr["test_case_id"] == "TC-005"
    ]
    assert len(day4_tc5) == 3
    assert {tr["status"] for tr in day4_tc5} == {"passed", "failed", "flaky"}

    # Ground-truth separation: service_incidents never reveal admin INC-* IDs or ground-truth incident types
    assert len(service_incs) >= 3
    for sinc in service_incs:
        raw = str(sinc)
        assert not re.search(r"\bINC-\d+", raw)
        for secret_token in (
            "regression_after_patch",
            "api_5xx",
            "duplicate_request",
            "flaky_test",
        ):
            assert secret_token not in raw

    # Cross-domain cascade on Day 1 (patch 1.1.0 regression -> errors up -> tickets up -> DAU/sessions down)
    m_clean = {
        m["day_index"]: m
        for m in client.get(
            "/api/v1/worlds/w_qa_clean/metrics/daily", headers=read_headers
        ).json()["metrics"]
    }
    m_fault = {
        m["day_index"]: m
        for m in client.get(
            "/api/v1/worlds/w_qa_fault/metrics/daily", headers=read_headers
        ).json()["metrics"]
    }
    assert m_fault[1]["dau"] < m_clean[1]["dau"]
    assert m_fault[1]["sessions"] < m_clean[1]["sessions"]

    tkt_clean_d1 = [
        t
        for t in _collect_cursor(client, "/api/v1/worlds/w_qa_clean/tickets", read_headers)
        if t["day_index"] == 1
    ]
    tkt_fault_d1 = [
        t
        for t in _collect_cursor(client, "/api/v1/worlds/w_qa_fault/tickets", read_headers)
        if t["day_index"] == 1
    ]
    assert len(tkt_fault_d1) > len(tkt_clean_d1) + 5


def test_m4_fault_bounds_groups_and_trace_consistency(
    client: TestClient, admin_headers: dict[str, str], read_headers: dict[str, str],
) -> None:
    world = "/api/v1/worlds/qa-bounds"
    assert client.post(
        "/api/v1/worlds", headers=admin_headers,
        json={"world_id": "qa-bounds", "name": "QA limits", "config": {
            "user_count": 10, "daily_login_rate": 0, "domains": {"m4_qa": False},
        }},
    ).status_code == 201

    def register(kind: str, params: dict[str, Any], day: int = 1) -> int:
        return client.post(
            world + "/incidents", headers=admin_headers,
            json={"type": kind, "params": params, "start_day": day, "end_day": day},
        ).status_code

    for kind, params in (
        ("timeout", {"count": "bad"}),
        ("api_5xx", {"count": 101}),
        ("duplicate_request", {"groups": 0}),
        ("duplicate_request", {"route": "/api/v1/health"}),
        ("regression_after_patch", {"route": "https://invalid.example"}),
        ("flaky_test", {"test_case_id": "TC-999"}),
    ):
        assert register(kind, params) == 422
    assert register("timeout", {"count": 100, "route": "/api/v1/health"}) == 201
    assert register("regression_after_patch", {}, 1) == 201
    for route in ("/api/v1/quests/claim", "/api/v1/shop/buy"):
        assert register("duplicate_request", {"route": route, "groups": 2}) == 201
    assert client.post(world + "/days", json={"expected_day_index": 0}, headers=admin_headers).status_code == 200
    assert client.patch(world + "/config", json={"domains": {"m4_qa": True}}, headers=admin_headers).status_code == 200
    assert client.post(world + "/days", json={"expected_day_index": 1}, headers=admin_headers).status_code == 200

    build = _collect_cursor(client, world + "/builds", read_headers)[0]
    assert build["built_day"] == 1
    patches = _collect_cursor(client, world + "/patches", read_headers)
    assert any(p["patch_id"] == build["patch_id"] for p in patches)
    requests = _collect_cursor(client, world + "/api-requests", read_headers)
    timeout_requests = [row for row in requests if row["status_code"] == 504]
    assert len(timeout_requests) == 100
    assert all(row["method"] == "GET" and row["user_id"] is None for row in timeout_requests)
    assert all(86_400 <= row["virtual_tick"] < 172_800 for row in requests)
    groups = Counter(row["request_key"] for row in requests)
    repeated = {key for key, count in groups.items() if count > 1}
    assert len(repeated) == 4
    for key in repeated:
        members = [row for row in requests if row["request_key"] == key]
        assert len({(row["route"], row["user_id"], row["method"]) for row in members}) == 1
        assert members[0]["user_id"] is not None
        assert [row["status_code"] for row in members] == [200, 409, 409]

    actions = _collect_cursor(client, world + "/recovery-actions", read_headers)
    incidents = {row["service_incident_id"]: row for row in _collect_cursor(
        client, world + "/service-incidents", read_headers,
    )}
    assert all(action["target_version"] is None for action in actions)
    timeout_action = next(action for action in actions if incidents[action["service_incident_id"]]["affected_route"] == "/api/v1/health")
    assert timeout_action["virtual_tick"] > max(row["virtual_tick"] for row in timeout_requests)
    assert incidents[timeout_action["service_incident_id"]]["resolved_day"] is None
    assert build["status"] == "released"

    trace_id = timeout_requests[0]["trace_id"]
    spans = _collect_cursor(client, world + f"/traces?trace_id={trace_id}", read_headers, limit=1)
    logs = _collect_cursor(client, world + f"/logs?trace_id={trace_id}&level=ERROR", read_headers)
    assert len(spans) == 2 and len(logs) == 1
    root = next(span for span in spans if span["parent_span_id"] is None)
    assert root["operation"] == "GET /api/v1/health"
    assert logs[0]["span_id"] != root["span_id"]
    assert next(span for span in spans if span["span_id"] == logs[0]["span_id"])["parent_span_id"] == root["span_id"]


def test_m4_rollback_changes_telemetry_and_expired_deployment_stays_inactive(
    client: TestClient, admin_headers: dict[str, str], read_headers: dict[str, str],
) -> None:
    world = "/api/v1/worlds/qa-rollback"
    assert client.post(
        "/api/v1/worlds", headers=admin_headers,
        json={"world_id": "qa-rollback", "name": "QA rollback", "seed": 8080},
    ).status_code == 201
    for kind, params, end_day in (
        ("regression_after_patch", {"count": 40}, 2),
        ("flaky_test", {"test_case_id": "TC-002"}, 1),
    ):
        assert client.post(world + "/incidents", headers=admin_headers, json={
            "type": kind, "params": params, "start_day": 1, "end_day": end_day,
        }).status_code == 201
    for day in range(3):
        if day == 1:
            assert client.patch(world + "/config", json={"game_version": "1.1.0"}, headers=admin_headers).status_code == 200
        assert client.post(world + "/days", json={"expected_day_index": day}, headers=admin_headers).status_code == 200

    builds = {row["build_id"]: row for row in _collect_cursor(client, world + "/builds", read_headers)}
    actions = _collect_cursor(client, world + "/recovery-actions", read_headers)
    assert len(actions) == 1
    [rollback] = actions
    assert rollback["action_type"] == "rollback"
    assert rollback["target_version"] == "1.0.0"
    assert builds[rollback["build_id"]]["status"] == "rolled_back"

    requests = _collect_cursor(client, world + "/api-requests", read_headers)
    restored = [row for row in requests if row["virtual_tick"] >= rollback["virtual_tick"]]
    assert {row["day_index"] for row in restored} == {1, 2}
    assert all(builds[row["build_id"]]["game_version"] == "1.0.0" for row in restored)
    failures = [row for row in requests if row["status_code"] >= 500]
    assert len(failures) == 40
    assert max(row["virtual_tick"] for row in failures) < rollback["virtual_tick"]

    runs = _collect_cursor(client, world + "/test-runs", read_headers)
    combined = [row for row in runs if row["day_index"] == 1 and row["test_case_id"] == "TC-002"]
    assert {row["status"] for row in combined} == {"failed", "flaky", "passed"}
    assert len(combined) == 4

    events = _collect_all_events(client, "qa-rollback", read_headers)
    request_events = {event["payload"]["request_id"]: event for event in events
                      if event["event_type"] == "api_request"}
    assert len(request_events) == len(requests)
    for row in requests:
        event = request_events[row["request_id"]]
        assert event["payload"]["build_id"] == row["build_id"]
        assert event["game_version"] == builds[row["build_id"]]["game_version"]
    assert {event["event_type"] for event in events} >= {
        "build_released", "test_run_completed", "service_incident_opened", "recovery_action_recorded",
    }


def test_disabled_m4_does_not_cascade_into_gameplay(
    client: TestClient, admin_headers: dict[str, str], read_headers: dict[str, str],
) -> None:
    worlds = ("qa-disabled-clean", "qa-disabled-scheduled")
    outputs = []
    for world in worlds:
        root = f"/api/v1/worlds/{world}"
        assert client.post("/api/v1/worlds", headers=admin_headers, json={
            "world_id": world, "name": world, "seed": 17, "config": {"domains": {"m4_qa": False}},
        }).status_code == 201
        if world == worlds[1]:
            assert client.post(root + "/incidents", headers=admin_headers, json={
                "type": "timeout", "start_day": 0, "end_day": 0,
            }).status_code == 201
        day = client.post(root + "/days", json={"expected_day_index": 0}, headers=admin_headers)
        assert day.status_code == 200
        outputs.append((day.json()["metrics"], _collect_cursor(client, root + "/tickets", read_headers)))
        assert _collect_cursor(client, root + "/api-requests", read_headers) == []
    assert outputs[0] == outputs[1]
