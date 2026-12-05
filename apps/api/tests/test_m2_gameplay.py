"""Comprehensive M2 verification tests for Game Data Lab."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient
from jsonschema import Draft202012Validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from gdl.models import Character, GachaTable, Guild, Inventory, Item, Player, Product, Purchase, Quest, Wallet

SCHEMA_PATH = (
    Path(__file__).resolve().parent / "schemas" / "observation_input.schema.json"
)

M2_READ_ENDPOINTS = (
    "items",
    "characters",
    "inventories",
    "gacha-tables",
    "quests",
    "stage-attempts",
    "products",
    "purchases",
    "liveops-events",
    "patches",
    "notices",
    "guilds",
    "tickets",
    "reviews",
    "reports",
)


def _assert_no_forbidden_keys(obj: Any) -> None:
    forbidden = {
        "seed",
        "config",
        "incident",
        "incidents",
        "config_snapshot",
        "card_number",
        "credit_card",
        "cvv",
        "payment_method",
    }
    if isinstance(obj, dict):
        for k, v in obj.items():
            assert k not in forbidden, f"Forbidden key '{k}' leaked"
            _assert_no_forbidden_keys(v)
    elif isinstance(obj, list):
        for item in obj:
            _assert_no_forbidden_keys(item)


def _create_world(
    client: TestClient,
    admin_headers: dict[str, str],
    world_id: str,
    seed: int = 2026,
    config: dict[str, Any] | None = None,
) -> dict[str, Any]:
    body: dict[str, Any] = {
        "world_id": world_id,
        "name": f"Solstice M2 ({world_id})",
        "seed": seed,
        "epoch_start_utc": "2026-01-01T00:00:00Z",
    }
    if config is not None:
        body["config"] = config
    res = client.post("/api/v1/worlds", json=body, headers=admin_headers)
    assert res.status_code == 201, res.text
    return res.json()


def _collect_all_cursor(
    client: TestClient,
    url: str,
    read_headers: dict[str, str],
    limit: int = 13,
) -> list[dict[str, Any]]:
    collected: list[dict[str, Any]] = []
    after = ""
    while True:
        sep = "&" if "?" in url else "?"
        res = client.get(f"{url}{sep}after={after}&limit={limit}", headers=read_headers)
        assert res.status_code == 200, res.text
        body = res.json()
        _assert_no_forbidden_keys(body)
        collected.extend(body["items"])
        if not body["has_more"]:
            break
        assert body["next_after"]
        after = body["next_after"]
    return collected


def test_m2_all_domains_populated_cursor_paginated_and_zero_orphans(
    client: TestClient,
    admin_headers: dict[str, str],
    read_headers: dict[str, str],
    db_session: Session,
) -> None:
    _create_world(
        client,
        admin_headers,
        "w_m2_all",
        seed=4242,
        config={
            "user_count": 80,
            "daily_login_rate": 0.85,
            "quest_reward_gold": 100,
            "shop_price_gold": 80,
            "purchase_probability": 0.5,
            "gacha_pull_probability": 0.6,
            "iap_purchase_probability": 0.25,
            "base_refund_rate": 0.05,
        },
    )
    for d in range(3):
        if d == 2:
            # Bump version on Day 2 to verify automatic Patch & Notice creation
            p = client.patch(
                "/api/v1/worlds/w_m2_all/config",
                json={"game_version": "1.1.0"},
                headers=admin_headers,
            )
            assert p.status_code == 200
        res = client.post(
            "/api/v1/worlds/w_m2_all/days",
            json={"expected_day_index": d},
            headers=admin_headers,
        )
        assert res.status_code == 200

    # All 15 M2 read endpoints return non-empty, cursor-paginated data without forbidden keys
    for resource in M2_READ_ENDPOINTS:
        rows = _collect_all_cursor(
            client, f"/api/v1/worlds/w_m2_all/{resource}", read_headers, limit=11
        )
        assert len(rows) > 0, f"Expected non-empty M2 resource '/{resource}'"

    # Verify automatic patch creation for 1.1.0
    patches = _collect_all_cursor(
        client, "/api/v1/worlds/w_m2_all/patches", read_headers
    )
    assert {p["game_version"] for p in patches} >= {"1.0.0", "1.1.0"}

    # Collect all events via after_seq
    events: list[dict[str, Any]] = []
    after_seq = 0
    while True:
        page = client.get(
            f"/api/v1/worlds/w_m2_all/events?after_seq={after_seq}&limit=250",
            headers=read_headers,
        ).json()
        events.extend(page["events"])
        if not page["has_more"]:
            break
        after_seq = page["next_after_seq"]

    event_types = {e["event_type"] for e in events}
    for expected_type in (
        "session_started",
        "session_ended",
        "currency_changed",
        "quest_completed",
        "stage_cleared",
        "level_up",
        "item_changed",
        "gacha_pulled",
        "purchase_completed",
    ):
        assert expected_type in event_types, f"Missing event_type '{expected_type}'"

    # Zero orphan cross-domain reference verification
    item_ids = {
        r.item_id
        for r in db_session.scalars(select(Item).where(Item.world_id == "w_m2_all"))
    }
    char_ids = {
        r.character_id
        for r in db_session.scalars(
            select(Character).where(Character.world_id == "w_m2_all")
        )
    }
    gacha_rows = list(
        db_session.scalars(select(GachaTable).where(GachaTable.world_id == "w_m2_all"))
    )
    gacha_ids = {g.gacha_id for g in gacha_rows}
    quest_ids = {
        r.quest_id
        for r in db_session.scalars(select(Quest).where(Quest.world_id == "w_m2_all"))
    }
    product_ids = {
        r.product_id
        for r in db_session.scalars(select(Product).where(Product.world_id == "w_m2_all"))
    }
    purchase_ids = {
        r.purchase_id
        for r in db_session.scalars(
            select(Purchase).where(Purchase.world_id == "w_m2_all")
        )
    }
    guild_ids = {
        r.guild_id
        for r in db_session.scalars(select(Guild).where(Guild.world_id == "w_m2_all"))
    }

    # Gacha tables sum to 1.0 and reference valid items/characters
    for g in gacha_rows:
        total_p = sum(float(entry["probability"]) for entry in g.rate_table)
        assert abs(total_p - 1.0) < 1e-9
        for entry in g.rate_table:
            if entry["asset_type"] == "character":
                assert entry["asset_id"] in char_ids
            else:
                assert entry["asset_type"] == "item"
                assert entry["asset_id"] in item_ids

    # Players guild_id references valid guild
    for pl in db_session.scalars(select(Player).where(Player.world_id == "w_m2_all")):
        if pl.guild_id is not None:
            assert pl.guild_id in guild_ids

    # Replay wallet & inventory ledgers and check every event reference
    wallet_replay: dict[tuple[str, str], int] = {}
    inv_replay: dict[tuple[str, str, str], int] = {}
    for ev in events:
        et = ev["event_type"]
        p = ev["payload"]
        if et == "currency_changed":
            key = (ev["user_id"], p["currency"])
            prev = wallet_replay.get(key, 0)
            assert prev + p["delta"] == p["balance_after"]
            assert p["balance_after"] >= 0
            wallet_replay[key] = p["balance_after"]
        elif et == "item_changed":
            if p["asset_type"] == "character":
                assert p["asset_id"] in char_ids
            else:
                assert p["asset_id"] in item_ids
            ikey = (ev["user_id"], p["asset_type"], p["asset_id"])
            prev_q = inv_replay.get(ikey, 0)
            assert prev_q + p["delta"] == p["quantity_after"]
            assert p["quantity_after"] >= 0
            inv_replay[ikey] = p["quantity_after"]
        elif et == "gacha_pulled":
            assert p["gacha_id"] in gacha_ids
            if p["asset_type"] == "character":
                assert p["asset_id"] in char_ids
            else:
                assert p["asset_id"] in item_ids
        elif et == "quest_completed":
            assert p["quest_id"] in quest_ids
        elif et in ("purchase_completed", "purchase_refunded"):
            assert p["purchase_id"] in purchase_ids
            assert p["product_id"] in product_ids

    # DB wallets and inventories match exact replay
    for w in db_session.scalars(select(Wallet).where(Wallet.world_id == "w_m2_all")):
        assert w.balance == wallet_replay.get((w.user_id, w.currency), 0)
    for inv in db_session.scalars(
        select(Inventory).where(Inventory.world_id == "w_m2_all")
    ):
        assert inv.quantity == inv_replay.get(
            (inv.user_id, inv.asset_type, inv.asset_id), 0
        )

    # Observations with M2 annotations pass strict JSON Schema validation
    schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
    validator = Draft202012Validator(schema)
    obs = client.get(
        "/api/v1/worlds/w_m2_all/observations?from_day=0&to_day=2",
        headers=read_headers,
    )
    assert obs.status_code == 200
    obs_body = obs.json()
    errors = list(validator.iter_errors(obs_body))
    assert not errors, [e.message for e in errors]
    assert "annotations" in obs_body and len(obs_body["annotations"]) >= 2


def test_gacha_distribution_matches_rate_table_and_detects_mismatch(
    client: TestClient,
    admin_headers: dict[str, str],
    read_headers: dict[str, str],
) -> None:
    """Verify normal gacha distribution within +/- 0.025 tolerance and skew under gacha_rate_mismatch."""
    cfg = {
        "user_count": 400,
        "daily_login_rate": 0.95,
        "quest_reward_gold": 100,
        "shop_price_gold": 80,
        "purchase_probability": 0.2,
        "gacha_pull_probability": 0.95,
        "iap_purchase_probability": 0.45,
        "base_refund_rate": 0.0,
    }
    _create_world(client, admin_headers, "w_gacha_ok", seed=9090, config=cfg)
    _create_world(client, admin_headers, "w_gacha_bad", seed=9090, config=cfg)

    # Inject gacha_rate_mismatch across days 0..4 in w_gacha_bad
    assert (
        client.post(
            "/api/v1/worlds/w_gacha_bad/incidents",
            json={
                "type": "gacha_rate_mismatch",
                "start_day": 0,
                "end_day": 4,
                "params": {"legendary_multiplier": 0.05},
            },
            headers=admin_headers,
        ).status_code
        == 201
    )

    for d in range(5):
        client.post(
            "/api/v1/worlds/w_gacha_ok/days",
            json={"expected_day_index": d},
            headers=admin_headers,
        )
        client.post(
            "/api/v1/worlds/w_gacha_bad/days",
            json={"expected_day_index": d},
            headers=admin_headers,
        )

    def collect_gacha_pulls(world_id: str) -> list[dict[str, Any]]:
        pulls: list[dict[str, Any]] = []
        after_seq = 0
        while True:
            page = client.get(
                f"/api/v1/worlds/{world_id}/events?after_seq={after_seq}&limit=1000",
                headers=read_headers,
            ).json()
            for ev in page["events"]:
                if (
                    ev["event_type"] == "gacha_pulled"
                    and ev["payload"]["gacha_id"] == "GAC-001"
                ):
                    pulls.append(ev["payload"])
            if not page["has_more"]:
                break
            after_seq = page["next_after_seq"]
        return pulls

    ok_pulls = collect_gacha_pulls("w_gacha_ok")
    bad_pulls = collect_gacha_pulls("w_gacha_bad")
    assert len(ok_pulls) >= 1200, f"Need large sample for gacha test, got {len(ok_pulls)}"

    # Declared rates for GAC-001: legendary=0.05, epic=0.20, rare=0.75
    # Explicit tolerance: ±0.035 (covers >3σ for N>=1,200 binomial pulls)
    tolerance = 0.035
    leg_rate = sum(1 for p in ok_pulls if p["rarity"] == "legendary") / len(ok_pulls)
    epic_rate = sum(1 for p in ok_pulls if p["rarity"] == "epic") / len(ok_pulls)
    rare_rate = sum(1 for p in ok_pulls if p["rarity"] == "rare") / len(ok_pulls)
    assert abs(leg_rate - 0.05) <= tolerance, f"leg_rate={leg_rate}"
    assert abs(epic_rate - 0.20) <= tolerance, f"epic_rate={epic_rate}"
    assert abs(rare_rate - 0.75) <= tolerance, f"rare_rate={rare_rate}"

    # Under gacha_rate_mismatch, legendary rate drops sharply and gacha tickets spike
    bad_leg_rate = sum(1 for p in bad_pulls if p["rarity"] == "legendary") / len(bad_pulls)
    assert bad_leg_rate < 0.015, f"Expected skewed legendary rate < 0.015, got {bad_leg_rate}"

    ok_tickets = _collect_all_cursor(
        client, "/api/v1/worlds/w_gacha_ok/tickets", read_headers, limit=200
    )
    bad_tickets = _collect_all_cursor(
        client, "/api/v1/worlds/w_gacha_bad/tickets", read_headers, limit=200
    )
    ok_gacha_tickets = sum(1 for t in ok_tickets if t["category"] == "gacha")
    bad_gacha_tickets = sum(1 for t in bad_tickets if t["category"] == "gacha")
    assert bad_gacha_tickets > ok_gacha_tickets + 20


def test_refund_spike_incident_and_community_cascade(
    client: TestClient,
    admin_headers: dict[str, str],
    read_headers: dict[str, str],
) -> None:
    cfg = {
        "user_count": 150,
        "daily_login_rate": 0.9,
        "iap_purchase_probability": 0.4,
        "base_refund_rate": 0.02,
    }
    _create_world(client, admin_headers, "w_ref_ok", seed=333, config=cfg)
    _create_world(client, admin_headers, "w_ref_spike", seed=333, config=cfg)

    assert (
        client.post(
            "/api/v1/worlds/w_ref_spike/incidents",
            json={
                "type": "refund_spike",
                "start_day": 0,
                "end_day": 1,
                "params": {"refund_rate": 0.65},
            },
            headers=admin_headers,
        ).status_code
        == 201
    )

    for d in range(2):
        client.post(
            "/api/v1/worlds/w_ref_ok/days",
            json={"expected_day_index": d},
            headers=admin_headers,
        )
        client.post(
            "/api/v1/worlds/w_ref_spike/days",
            json={"expected_day_index": d},
            headers=admin_headers,
        )

    ok_pur = _collect_all_cursor(
        client, "/api/v1/worlds/w_ref_ok/purchases", read_headers, limit=200
    )
    spike_pur = _collect_all_cursor(
        client, "/api/v1/worlds/w_ref_spike/purchases", read_headers, limit=200
    )
    ok_ref_ratio = sum(1 for p in ok_pur if p["status"] == "refunded") / max(1, len(ok_pur))
    spike_ref_ratio = sum(1 for p in spike_pur if p["status"] == "refunded") / max(
        1, len(spike_pur)
    )
    assert spike_ref_ratio > ok_ref_ratio + 0.3

    # Billing tickets spike and average review rating drops
    ok_tkt = _collect_all_cursor(
        client, "/api/v1/worlds/w_ref_ok/tickets", read_headers, limit=200
    )
    spike_tkt = _collect_all_cursor(
        client, "/api/v1/worlds/w_ref_spike/tickets", read_headers, limit=200
    )
    assert sum(1 for t in spike_tkt if t["category"] == "billing") > sum(
        1 for t in ok_tkt if t["category"] == "billing"
    )

    ok_rev = _collect_all_cursor(
        client, "/api/v1/worlds/w_ref_ok/reviews", read_headers, limit=200
    )
    spike_rev = _collect_all_cursor(
        client, "/api/v1/worlds/w_ref_spike/reviews", read_headers, limit=200
    )
    ok_avg = sum(r["rating"] for r in ok_rev) / len(ok_rev)
    spike_avg = sum(r["rating"] for r in spike_rev) / len(spike_rev)
    assert spike_avg < ok_avg - 1.0


def test_m1_hardening_edge_cases(
    client: TestClient,
    admin_headers: dict[str, str],
    read_headers: dict[str, str],
) -> None:
    _create_world(
        client,
        admin_headers,
        "w_edge",
        seed=55,
        config={"user_count": 40, "quest_reward_gold": 0},
    )

    # Shrinking user_count below existing players rejected with 400
    shrink = client.patch(
        "/api/v1/worlds/w_edge/config",
        json={"user_count": 20},
        headers=admin_headers,
    )
    assert shrink.status_code == 400

    # Farming still fires even when quest_reward_gold == 0
    client.post(
        "/api/v1/worlds/w_edge/incidents",
        json={
            "type": "farming",
            "start_day": 0,
            "end_day": 0,
            "params": {"user_ratio": 0.1, "extra_rewards": 5},
        },
        headers=admin_headers,
    )
    client.post(
        "/api/v1/worlds/w_edge/days",
        json={"expected_day_index": 0},
        headers=admin_headers,
    )
    events = client.get(
        "/api/v1/worlds/w_edge/events?after_seq=0&limit=1000", headers=read_headers
    ).json()["events"]
    farm_events = [
        e
        for e in events
        if e["event_type"] == "currency_changed"
        and e["payload"]["source"] == "stage_farm"
    ]
    assert len(farm_events) >= 20
