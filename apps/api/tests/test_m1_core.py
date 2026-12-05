"""Comprehensive M1 verification tests for Game Data Lab."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient
from jsonschema import Draft202012Validator
import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from gdl.db import Base, build_engine, get_sessionmaker
from gdl.generator import create_world, generate_day
from gdl.models import DailyMetric, Day, Event, Wallet, World
from gdl.schemas import WorldCreate

SCHEMA_PATH = (
    Path(__file__).resolve().parent / "schemas" / "observation_input.schema.json"
)


def _assert_no_forbidden_keys(obj: Any) -> None:
    """Recursively assert that seed, config, and incident(s) do not appear in read responses."""
    forbidden = {"seed", "config", "incident", "incidents", "config_snapshot"}
    if isinstance(obj, dict):
        for k, v in obj.items():
            assert k not in forbidden, f"Forbidden key '{k}' leaked in read response"
            _assert_no_forbidden_keys(v)
    elif isinstance(obj, list):
        for item in obj:
            _assert_no_forbidden_keys(item)


def _collect_all_events(
    client: TestClient, world_id: str, read_headers: dict[str, str], limit: int = 1000
) -> list[dict[str, Any]]:
    events: list[dict[str, Any]] = []
    after_seq = 0
    while True:
        page = client.get(
            f"/api/v1/worlds/{world_id}/events?after_seq={after_seq}&limit={limit}",
            headers=read_headers,
        ).json()
        events.extend(page["events"])
        if not page["has_more"]:
            break
        after_seq = page["next_after_seq"]
    return events


def _create_default_world(
    client: TestClient,
    admin_headers: dict[str, str],
    world_id: str,
    seed: int = 12345,
    config: dict[str, Any] | None = None,
) -> dict[str, Any]:
    body: dict[str, Any] = {
        "world_id": world_id,
        "name": f"Solstice Shard ({world_id})",
        "seed": seed,
        "epoch_start_utc": "2026-01-01T00:00:00Z",
    }
    if config is not None:
        body["config"] = config
    res = client.post("/api/v1/worlds", json=body, headers=admin_headers)
    assert res.status_code == 201, res.text
    return res.json()


def test_health_without_auth(client: TestClient) -> None:
    res = client.get("/api/v1/health")
    assert res.status_code == 200
    assert res.json() == {"status": "ok", "db": "ok"}


def test_auth_separation_and_unset_keys(
    client: TestClient,
    admin_headers: dict[str, str],
    read_headers: dict[str, str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _create_default_world(client, admin_headers, "w_auth")

    # Missing auth rejected
    assert client.get("/api/v1/worlds").status_code == 401
    assert client.post("/api/v1/worlds", json={"name": "NoAuth"}).status_code == 401

    # Read key rejected on ALL admin endpoints
    assert (
        client.post(
            "/api/v1/worlds", json={"name": "Blocked"}, headers=read_headers
        ).status_code
        == 403
    )
    assert (
        client.get("/api/v1/worlds/w_auth/admin", headers=read_headers).status_code
        == 403
    )
    assert (
        client.patch(
            "/api/v1/worlds/w_auth/config",
            json={"quest_reward_gold": 200},
            headers=read_headers,
        ).status_code
        == 403
    )
    assert (
        client.post(
            "/api/v1/worlds/w_auth/days",
            json={"expected_day_index": 0},
            headers=read_headers,
        ).status_code
        == 403
    )
    assert (
        client.post(
            "/api/v1/worlds/w_auth/incidents",
            json={"type": "activity_drop", "start_day": 0, "end_day": 0},
            headers=read_headers,
        ).status_code
        == 403
    )
    assert (
        client.get("/api/v1/worlds/w_auth/incidents", headers=read_headers).status_code
        == 403
    )

    # Unset keys must reject requests
    monkeypatch.setenv("GDL_ADMIN_KEY", "")
    assert (
        client.post(
            "/api/v1/worlds", json={"name": "Unset"}, headers=admin_headers
        ).status_code
        == 503
    )
    monkeypatch.setenv("GDL_READ_KEY", "")
    assert client.get("/api/v1/worlds", headers=read_headers).status_code == 503


def test_determinism_same_seed_and_config_across_worlds(
    client: TestClient,
    admin_headers: dict[str, str],
    read_headers: dict[str, str],
) -> None:
    cfg = {
        "user_count": 40,
        "daily_login_rate": 0.7,
        "quest_reward_gold": 120,
        "shop_price_gold": 80,
        "purchase_probability": 0.45,
        "game_version": "1.0.0",
    }
    _create_default_world(client, admin_headers, "w_det_a", seed=777, config=cfg)
    _create_default_world(client, admin_headers, "w_det_b", seed=777, config=cfg)

    for day in range(3):
        ra = client.post(
            "/api/v1/worlds/w_det_a/days",
            json={"expected_day_index": day},
            headers=admin_headers,
        )
        rb = client.post(
            "/api/v1/worlds/w_det_b/days",
            json={"expected_day_index": day},
            headers=admin_headers,
        )
        assert ra.status_code == 200 and rb.status_code == 200
        assert ra.json()["metrics"] == rb.json()["metrics"]
        assert ra.json()["event_count"] == rb.json()["event_count"]

    ea = _collect_all_events(client, "w_det_a", read_headers)
    eb = _collect_all_events(client, "w_det_b", read_headers)
    assert len(ea) > 0 and len(ea) == len(eb)

    def normalize(ev: dict[str, Any], wid: str) -> dict[str, Any]:
        assert ev["event_id"].startswith(f"{wid}-")
        return {
            "event_suffix": ev["event_id"].removeprefix(f"{wid}-"),
            "event_type": ev["event_type"],
            "virtual_tick": ev["virtual_tick"],
            "user_id": ev["user_id"],
            "game_version": ev["game_version"],
            "payload": ev["payload"],
        }

    assert [normalize(e, "w_det_a") for e in ea] == [
        normalize(e, "w_det_b") for e in eb
    ]


def test_day_idempotency_conflict_and_concurrent_safety(
    client: TestClient,
    admin_headers: dict[str, str],
    read_headers: dict[str, str],
) -> None:
    _create_default_world(client, admin_headers, "w_idem", seed=101)

    # Ahead of next_day_index -> 409
    r_ahead = client.post(
        "/api/v1/worlds/w_idem/days",
        json={"expected_day_index": 2},
        headers=admin_headers,
    )
    assert r_ahead.status_code == 409

    # Concurrent generation for day 0 across threads
    def call_day0() -> int:
        factory = get_sessionmaker()
        with factory() as sess:
            day_row, _metric, _idem = generate_day(sess, "w_idem", 0)
            return day_row.event_count

    with ThreadPoolExecutor(max_workers=4) as pool:
        counts = list(pool.map(lambda _: call_day0(), range(4)))
    assert len(set(counts)) == 1 and counts[0] > 0

    # Explicit repeat via HTTP returns idempotent=True and same event count
    r_repeat = client.post(
        "/api/v1/worlds/w_idem/days",
        json={"expected_day_index": 0},
        headers=admin_headers,
    )
    assert r_repeat.status_code == 200
    assert r_repeat.json()["idempotent"] is True
    assert r_repeat.json()["event_count"] == counts[0]

    events = client.get(
        "/api/v1/worlds/w_idem/events?after_seq=0&limit=1000", headers=read_headers
    ).json()["events"]
    assert len(events) == counts[0]


def test_transactional_rollback_on_failure(
    db_session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    create_world(
        db_session,
        WorldCreate(world_id="w_rb", name="Rollback Test", seed=9),
    )

    original_add_all = db_session.add_all

    def failing_add_all(instances: Any) -> None:
        # Fail when inserting events
        items = list(instances)
        if items and isinstance(items[0], Event):
            raise RuntimeError("Simulated mid-day DB failure")
        original_add_all(items)

    monkeypatch.setattr(db_session, "add_all", failing_add_all)

    with pytest.raises(RuntimeError, match="Simulated mid-day DB failure"):
        generate_day(db_session, "w_rb", 0)

    # Verify nothing was persisted
    world = db_session.get(World, "w_rb")
    assert world is not None and world.next_day_index == 0
    assert (
        db_session.scalar(
            select(func.count()).select_from(Day).where(Day.world_id == "w_rb")
        )
        == 0
    )
    assert (
        db_session.scalar(
            select(func.count()).select_from(Event).where(Event.world_id == "w_rb")
        )
        == 0
    )
    assert (
        db_session.scalar(
            select(func.count())
            .select_from(DailyMetric)
            .where(DailyMetric.world_id == "w_rb")
        )
        == 0
    )


def test_ledger_integrity_and_daily_metrics_consistency(
    client: TestClient,
    admin_headers: dict[str, str],
    read_headers: dict[str, str],
    db_session: Session,
) -> None:
    _create_default_world(
        client,
        admin_headers,
        "w_ledger",
        seed=555,
        config={
            "user_count": 60,
            "daily_login_rate": 0.75,
            "quest_reward_gold": 100,
            "shop_price_gold": 80,
            "purchase_probability": 0.6,
            "game_version": "1.0.0",
        },
    )

    for day in range(5):
        res = client.post(
            "/api/v1/worlds/w_ledger/days",
            json={"expected_day_index": day},
            headers=admin_headers,
        )
        assert res.status_code == 200

    # Collect all events via cursor pagination
    all_events: list[dict[str, Any]] = []
    after_seq = 0
    while True:
        page = client.get(
            f"/api/v1/worlds/w_ledger/events?after_seq={after_seq}&limit=37",
            headers=read_headers,
        ).json()
        _assert_no_forbidden_keys(page)
        all_events.extend(page["events"])
        if not page["has_more"]:
            break
        after_seq = page["next_after_seq"]

    # No duplicate seq or event_id, strictly increasing seq
    seqs = [e["seq"] for e in all_events]
    assert seqs == sorted(seqs) and len(seqs) == len(set(seqs))
    assert len({e["event_id"] for e in all_events}) == len(all_events)

    # Replay wallet ledger in seq order
    balances: dict[tuple[str, str], int] = {}
    for ev in all_events:
        if ev["event_type"] == "currency_changed":
            uid = ev["user_id"]
            p = ev["payload"]
            key = (uid, p["currency"])
            prev = balances.get(key, 0)
            expected_after = prev + p["delta"]
            assert expected_after == p["balance_after"]
            assert expected_after >= 0
            balances[key] = expected_after

    # Compare replayed balances against DB wallets
    db_wallets = list(
        db_session.scalars(select(Wallet).where(Wallet.world_id == "w_ledger"))
    )
    for w in db_wallets:
        assert w.balance >= 0
        assert w.balance == balances.get((w.user_id, w.currency), 0)

    # Compare metrics against events
    metrics_resp = client.get(
        "/api/v1/worlds/w_ledger/metrics/daily", headers=read_headers
    ).json()
    _assert_no_forbidden_keys(metrics_resp)
    for m in metrics_resp["metrics"]:
        d = m["day_index"]
        day_events = [
            e for e in all_events if e["virtual_tick"] // 86400 == d
        ]
        starts = [e for e in day_events if e["event_type"] == "session_started"]
        currencies = [e for e in day_events if e["event_type"] == "currency_changed"]
        assert m["dau"] == len({e["user_id"] for e in starts})
        assert m["sessions"] == len(starts)
        assert m["currency_supply"] == sum(
            e["payload"]["delta"] for e in currencies if e["payload"]["delta"] > 0
        )
        assert m["currency_sink"] == sum(
            -e["payload"]["delta"] for e in currencies if e["payload"]["delta"] < 0
        )


def test_config_change_affects_only_future_days(
    client: TestClient,
    admin_headers: dict[str, str],
    read_headers: dict[str, str],
) -> None:
    _create_default_world(
        client,
        admin_headers,
        "w_cfg",
        seed=88,
        config={"user_count": 30, "quest_reward_gold": 100, "daily_login_rate": 0.9},
    )
    client.post(
        "/api/v1/worlds/w_cfg/days",
        json={"expected_day_index": 0},
        headers=admin_headers,
    )
    day0_events_before = _collect_all_events(client, "w_cfg", read_headers)

    patch_res = client.patch(
        "/api/v1/worlds/w_cfg/config",
        json={"quest_reward_gold": 350, "game_version": "1.1.0"},
        headers=admin_headers,
    )
    assert patch_res.status_code == 200
    assert patch_res.json()["config"]["quest_reward_gold"] == 350

    client.post(
        "/api/v1/worlds/w_cfg/days",
        json={"expected_day_index": 1},
        headers=admin_headers,
    )
    all_events = _collect_all_events(client, "w_cfg", read_headers)

    day0_events_after = [e for e in all_events if e["virtual_tick"] < 86400]
    day1_rewards = [
        e
        for e in all_events
        if e["virtual_tick"] >= 86400
        and e["event_type"] == "currency_changed"
        and e["payload"]["source"] == "quest_reward"
    ]
    assert day0_events_after == day0_events_before
    assert len(day1_rewards) > 0
    assert all(e["payload"]["delta"] == 350 for e in day1_rewards)
    assert all(e["game_version"] == "1.1.0" for e in day1_rewards)


def test_m1_incidents_manifest_in_data(
    client: TestClient,
    admin_headers: dict[str, str],
    read_headers: dict[str, str],
) -> None:
    base_cfg = {
        "user_count": 100,
        "daily_login_rate": 0.7,
        "quest_reward_gold": 100,
        "shop_price_gold": 80,
        "purchase_probability": 0.4,
    }
    _create_default_world(client, admin_headers, "w_base", seed=2026, config=base_cfg)
    _create_default_world(client, admin_headers, "w_inc", seed=2026, config=base_cfg)

    # Register all 3 M1 incidents on distinct days
    assert (
        client.post(
            "/api/v1/worlds/w_inc/incidents",
            json={
                "type": "activity_drop",
                "start_day": 0,
                "end_day": 0,
                "params": {"factor": 0.25},
            },
            headers=admin_headers,
        ).status_code
        == 201
    )
    assert (
        client.post(
            "/api/v1/worlds/w_inc/incidents",
            json={
                "type": "reward_duplicate",
                "start_day": 1,
                "end_day": 1,
                "params": {"rate": 0.8, "extra_grants": 2},
            },
            headers=admin_headers,
        ).status_code
        == 201
    )
    assert (
        client.post(
            "/api/v1/worlds/w_inc/incidents",
            json={
                "type": "farming",
                "start_day": 2,
                "end_day": 2,
                "params": {"user_ratio": 0.15, "extra_rewards": 10},
            },
            headers=admin_headers,
        ).status_code
        == 201
    )

    # Verify incidents readable via admin key
    inc_list = client.get(
        "/api/v1/worlds/w_inc/incidents", headers=admin_headers
    ).json()
    assert len(inc_list["incidents"]) == 3

    for d in range(3):
        client.post(
            "/api/v1/worlds/w_base/days",
            json={"expected_day_index": d},
            headers=admin_headers,
        )
        client.post(
            "/api/v1/worlds/w_inc/days",
            json={"expected_day_index": d},
            headers=admin_headers,
        )

    m_base = {
        m["day_index"]: m
        for m in client.get(
            "/api/v1/worlds/w_base/metrics/daily", headers=read_headers
        ).json()["metrics"]
    }
    m_inc = {
        m["day_index"]: m
        for m in client.get(
            "/api/v1/worlds/w_inc/metrics/daily", headers=read_headers
        ).json()["metrics"]
    }

    # Day 0: activity_drop visibly reduces DAU & sessions
    assert m_inc[0]["dau"] < m_base[0]["dau"] * 0.5
    assert m_inc[0]["sessions"] < m_base[0]["sessions"] * 0.5

    # Day 1: reward_duplicate visibly inflates currency_supply and quest_reward gold
    assert m_inc[1]["currency_supply"] > m_base[1]["currency_supply"] * 1.3
    base_events = _collect_all_events(client, "w_base", read_headers)
    inc_events = _collect_all_events(client, "w_inc", read_headers)
    base_d1_qr = sum(
        e["payload"]["delta"]
        for e in base_events
        if e["virtual_tick"] // 86400 == 1
        and e["event_type"] == "currency_changed"
        and e["payload"]["source"] == "quest_reward"
    )
    inc_d1_qr = sum(
        e["payload"]["delta"]
        for e in inc_events
        if e["virtual_tick"] // 86400 == 1
        and e["event_type"] == "currency_changed"
        and e["payload"]["source"] == "quest_reward"
    )
    assert inc_d1_qr > base_d1_qr * 2.0

    # Day 2: farming visibly inflates currency_supply and emits stage_farm events
    assert m_inc[2]["currency_supply"] > m_base[2]["currency_supply"] * 1.4
    farm_events = [
        e
        for e in inc_events
        if e["event_type"] == "currency_changed"
        and e["payload"]["source"] == "stage_farm"
    ]
    assert len(farm_events) >= 100


def test_players_cursor_and_read_privacy(
    client: TestClient,
    admin_headers: dict[str, str],
    read_headers: dict[str, str],
) -> None:
    _create_default_world(
        client, admin_headers, "w_priv", seed=999, config={"user_count": 35}
    )

    worlds_resp = client.get("/api/v1/worlds", headers=read_headers).json()
    _assert_no_forbidden_keys(worlds_resp)
    assert len(worlds_resp["worlds"]) == 1

    collected: list[str] = []
    after = ""
    while True:
        page = client.get(
            f"/api/v1/worlds/w_priv/players?after={after}&limit=10",
            headers=read_headers,
        ).json()
        _assert_no_forbidden_keys(page)
        collected.extend(p["user_id"] for p in page["players"])
        if not page["has_more"]:
            break
        after = page["next_after"]

    assert len(collected) == 35
    assert collected == sorted(set(collected))


def test_observations_contract_and_schema_validation(
    client: TestClient,
    admin_headers: dict[str, str],
    read_headers: dict[str, str],
) -> None:
    schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
    validator = Draft202012Validator(schema)

    _create_default_world(
        client,
        admin_headers,
        "w_obs",
        seed=31415,
        config={"user_count": 50, "daily_login_rate": 0.7},
    )
    for d in range(3):
        client.post(
            "/api/v1/worlds/w_obs/days",
            json={"expected_day_index": d},
            headers=admin_headers,
        )

    # Full range
    obs_full = client.get(
        "/api/v1/worlds/w_obs/observations?from_day=0&to_day=2",
        headers=read_headers,
    )
    assert obs_full.status_code == 200
    body_full = obs_full.json()
    _assert_no_forbidden_keys(body_full)
    errors = list(validator.iter_errors(body_full))
    assert not errors, [e.message for e in errors]
    assert body_full["epoch_start_utc"] == "2026-01-01T00:00:00Z"
    assert body_full["until_tick"] == 3 * 86400
    assert all(
        e["event_type"] in ("session_started", "currency_changed")
        for e in body_full["events"]
    )
    assert len(body_full["events"]) > 0

    # Shifted range (from_day=1..2)
    obs_shifted = client.get(
        "/api/v1/worlds/w_obs/observations?from_day=1&to_day=2",
        headers=read_headers,
    )
    assert obs_shifted.status_code == 200
    body_shifted = obs_shifted.json()
    errors_shifted = list(validator.iter_errors(body_shifted))
    assert not errors_shifted, [e.message for e in errors_shifted]
    assert body_shifted["epoch_start_utc"] == "2026-01-02T00:00:00Z"
    assert body_shifted["until_tick"] == 2 * 86400
    assert all(0 <= e["virtual_tick"] < 2 * 86400 for e in body_shifted["events"])

    # Excessive range rejected with 400
    obs_too_big = client.get(
        "/api/v1/worlds/w_obs/observations?from_day=0&to_day=40",
        headers=read_headers,
    )
    assert obs_too_big.status_code == 400


def test_sqlite_dialect_portability(tmp_path: Path) -> None:
    """Ensure models and generator remain portable to SQLite dialect as well."""
    sqlite_url = f"sqlite:///{tmp_path / 'portability.sqlite'}"
    engine = build_engine(sqlite_url)
    Base.metadata.create_all(engine)
    from sqlalchemy.orm import sessionmaker

    factory = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    with factory() as sess:
        create_world(
            sess,
            WorldCreate(world_id="w_sq", name="SQLite Check", seed=12),
        )
        day_row, metric_row, idem = generate_day(sess, "w_sq", 0)
        assert not idem
        assert day_row.event_count > 0
        assert metric_row.dau > 0
    engine.dispose()
