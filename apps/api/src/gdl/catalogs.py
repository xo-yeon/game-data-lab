"""Original synthetic RPG (Solstice Shard) master catalogs for M2 (shared with M3 Lore)."""

from __future__ import annotations

from typing import Any

# Purely original fictional RPG catalog — no real game IP, no PII.

ITEMS_CATALOG: tuple[dict[str, Any], ...] = (
    {"item_id": "ITM-001", "name": "Sunsteel Greatsword", "category": "weapon", "rarity": "legendary", "base_price_gold": 1200},
    {"item_id": "ITM-002", "name": "Ashen Aegis", "category": "armor", "rarity": "legendary", "base_price_gold": 1150},
    {"item_id": "ITM-003", "name": "Tidebound Lantern", "category": "weapon", "rarity": "epic", "base_price_gold": 520},
    {"item_id": "ITM-004", "name": "Ember Tonic", "category": "consumable", "rarity": "epic", "base_price_gold": 180},
    {"item_id": "ITM-005", "name": "Solstice Shard", "category": "material", "rarity": "epic", "base_price_gold": 260},
    {"item_id": "ITM-006", "name": "Glass Citadel Crest", "category": "armor", "rarity": "epic", "base_price_gold": 480},
    {"item_id": "ITM-007", "name": "Sunward Shortblade", "category": "weapon", "rarity": "rare", "base_price_gold": 120},
    {"item_id": "ITM-008", "name": "Cindercloth Cloak", "category": "armor", "rarity": "rare", "base_price_gold": 110},
    {"item_id": "ITM-009", "name": "Archive Ink Vial", "category": "material", "rarity": "rare", "base_price_gold": 90},
    {"item_id": "ITM-010", "name": "Harbor Rations", "category": "consumable", "rarity": "common", "base_price_gold": 60},
    {"item_id": "ITM-011", "name": "Ironbark Buckler", "category": "armor", "rarity": "common", "base_price_gold": 80},
    {"item_id": "ITM-012", "name": "Flintspark Dust", "category": "material", "rarity": "common", "base_price_gold": 50},
)

CHARACTERS_CATALOG: tuple[dict[str, Any], ...] = (
    {"character_id": "CHR-001", "name": "Aelira Sunward", "rarity": "legendary", "role": "vanguard", "element": "solar"},
    {"character_id": "CHR-002", "name": "Vaelor Ashcrown", "rarity": "legendary", "role": "striker", "element": "ash"},
    {"character_id": "CHR-003", "name": "Mirela Tidekeeper", "rarity": "epic", "role": "arcanist", "element": "tide"},
    {"character_id": "CHR-004", "name": "Torin Glasswarden", "rarity": "epic", "role": "warden", "element": "solar"},
    {"character_id": "CHR-005", "name": "Orin Cinderblade", "rarity": "epic", "role": "striker", "element": "ash"},
    {"character_id": "CHR-006", "name": "Selenia Verdant", "rarity": "epic", "role": "arcanist", "element": "verdant"},
    {"character_id": "CHR-007", "name": "Darian Watchman", "rarity": "rare", "role": "vanguard", "element": "solar"},
    {"character_id": "CHR-008", "name": "Lyra Archivist", "rarity": "rare", "role": "arcanist", "element": "tide"},
    {"character_id": "CHR-009", "name": "Corvus Emberfoot", "rarity": "rare", "role": "striker", "element": "ash"},
    {"character_id": "CHR-010", "name": "Thalassa Reed", "rarity": "rare", "role": "warden", "element": "tide"},
    {"character_id": "CHR-011", "name": "Fenn Briarwood", "rarity": "rare", "role": "vanguard", "element": "verdant"},
    {"character_id": "CHR-012", "name": "Brina Hearthshield", "rarity": "rare", "role": "warden", "element": "verdant"},
)

GACHA_TABLES_CATALOG: tuple[dict[str, Any], ...] = (
    {
        "gacha_id": "GAC-001",
        "name": "Solstice Vanguard Banner",
        "cost_currency": "gem",
        "cost_amount": 100,
        "active_from_day": 0,
        "active_to_day": None,
        "rate_table": [
            {"asset_type": "character", "asset_id": "CHR-001", "rarity": "legendary", "probability": 0.025},
            {"asset_type": "character", "asset_id": "CHR-002", "rarity": "legendary", "probability": 0.025},
            {"asset_type": "character", "asset_id": "CHR-003", "rarity": "epic", "probability": 0.05},
            {"asset_type": "character", "asset_id": "CHR-004", "rarity": "epic", "probability": 0.05},
            {"asset_type": "character", "asset_id": "CHR-005", "rarity": "epic", "probability": 0.05},
            {"asset_type": "character", "asset_id": "CHR-006", "rarity": "epic", "probability": 0.05},
            {"asset_type": "character", "asset_id": "CHR-007", "rarity": "rare", "probability": 0.125},
            {"asset_type": "character", "asset_id": "CHR-008", "rarity": "rare", "probability": 0.125},
            {"asset_type": "character", "asset_id": "CHR-009", "rarity": "rare", "probability": 0.125},
            {"asset_type": "character", "asset_id": "CHR-010", "rarity": "rare", "probability": 0.125},
            {"asset_type": "character", "asset_id": "CHR-011", "rarity": "rare", "probability": 0.125},
            {"asset_type": "character", "asset_id": "CHR-012", "rarity": "rare", "probability": 0.125},
        ],
    },
    {
        "gacha_id": "GAC-002",
        "name": "Relic Forge Banner",
        "cost_currency": "gem",
        "cost_amount": 80,
        "active_from_day": 0,
        "active_to_day": None,
        "rate_table": [
            {"asset_type": "item", "asset_id": "ITM-001", "rarity": "legendary", "probability": 0.025},
            {"asset_type": "item", "asset_id": "ITM-002", "rarity": "legendary", "probability": 0.025},
            {"asset_type": "item", "asset_id": "ITM-003", "rarity": "epic", "probability": 0.05},
            {"asset_type": "item", "asset_id": "ITM-004", "rarity": "epic", "probability": 0.05},
            {"asset_type": "item", "asset_id": "ITM-005", "rarity": "epic", "probability": 0.05},
            {"asset_type": "item", "asset_id": "ITM-006", "rarity": "epic", "probability": 0.05},
            {"asset_type": "item", "asset_id": "ITM-007", "rarity": "rare", "probability": 0.125},
            {"asset_type": "item", "asset_id": "ITM-008", "rarity": "rare", "probability": 0.125},
            {"asset_type": "item", "asset_id": "ITM-009", "rarity": "rare", "probability": 0.125},
            {"asset_type": "item", "asset_id": "ITM-010", "rarity": "common", "probability": 0.125},
            {"asset_type": "item", "asset_id": "ITM-011", "rarity": "common", "probability": 0.125},
            {"asset_type": "item", "asset_id": "ITM-012", "rarity": "common", "probability": 0.125},
        ],
    },
)

QUESTS_CATALOG: tuple[dict[str, Any], ...] = (
    {"quest_id": "QST-001", "title": "First Steps in Glass Citadel", "quest_type": "tutorial", "reward_gold": 80, "reward_gem": 60, "reward_xp": 120, "reward_item_id": "ITM-010", "stage_id": "STG-001"},
    {"quest_id": "QST-002", "title": "Attune the Solstice Shard", "quest_type": "tutorial", "reward_gold": 120, "reward_gem": 100, "reward_xp": 180, "reward_item_id": "ITM-005", "stage_id": "STG-002"},
    {"quest_id": "QST-003", "title": "Daily Harbor Patrol", "quest_type": "daily", "reward_gold": 60, "reward_gem": 30, "reward_xp": 90, "reward_item_id": None, "stage_id": "STG-003"},
    {"quest_id": "QST-004", "title": "Gather Flintspark Dust", "quest_type": "daily", "reward_gold": 50, "reward_gem": 25, "reward_xp": 80, "reward_item_id": "ITM-012", "stage_id": "STG-004"},
    {"quest_id": "QST-005", "title": "Archive Escort Duty", "quest_type": "daily", "reward_gold": 70, "reward_gem": 40, "reward_xp": 100, "reward_item_id": "ITM-009", "stage_id": "STG-005"},
    {"quest_id": "QST-006", "title": "Breach the Sunken Spire", "quest_type": "main", "reward_gold": 150, "reward_gem": 80, "reward_xp": 220, "reward_item_id": "ITM-007", "stage_id": "STG-006"},
    {"quest_id": "QST-007", "title": "Hold the Ember Market", "quest_type": "main", "reward_gold": 180, "reward_gem": 90, "reward_xp": 260, "reward_item_id": "ITM-008", "stage_id": "STG-007"},
    {"quest_id": "QST-008", "title": "Crown of the Solstice", "quest_type": "main", "reward_gold": 220, "reward_gem": 120, "reward_xp": 320, "reward_item_id": "ITM-004", "stage_id": "STG-008"},
)

STAGES_CATALOG: tuple[tuple[str, int], ...] = (
    ("STG-001", 1),
    ("STG-002", 1),
    ("STG-003", 1),
    ("STG-004", 2),
    ("STG-005", 2),
    ("STG-006", 2),
    ("STG-007", 3),
    ("STG-008", 3),
    ("STG-009", 4),
    ("STG-010", 4),
)

PRODUCTS_CATALOG: tuple[dict[str, Any], ...] = (
    {"product_id": "PRD-001", "name": "Starter Shard Pouch", "price_usd_cents": 199, "gem_amount": 150, "bonus_item_id": "ITM-010"},
    {"product_id": "PRD-002", "name": "Sunward Supply Chest", "price_usd_cents": 499, "gem_amount": 400, "bonus_item_id": "ITM-004"},
    {"product_id": "PRD-003", "name": "Ashborne Relic Bundle", "price_usd_cents": 999, "gem_amount": 850, "bonus_item_id": "ITM-005"},
    {"product_id": "PRD-004", "name": "Tidebound Archive Pass", "price_usd_cents": 1499, "gem_amount": 1350, "bonus_item_id": "ITM-009"},
    {"product_id": "PRD-005", "name": "Citadel Commander Vault", "price_usd_cents": 2999, "gem_amount": 2800, "bonus_item_id": "ITM-006"},
    {"product_id": "PRD-006", "name": "Solstice Grand Coffer", "price_usd_cents": 4999, "gem_amount": 5000, "bonus_item_id": "ITM-003"},
)

GUILD_NAMES: tuple[str, ...] = (
    "Sunward Vanguard",
    "Ashen Concord",
    "Tidebound Keepers",
    "Glass Citadel Wardens",
    "Ember Market Union",
    "Verdant Lanterns",
    "Sunken Spire Watch",
    "Solstice Horizon",
)

SHOP_ITEM_IDS: tuple[str, ...] = ("ITM-004", "ITM-007", "ITM-008", "ITM-009", "ITM-010", "ITM-011", "ITM-012")

TICKET_TEMPLATES: dict[str, tuple[tuple[str, str], ...]] = {
    "billing": (
        ("Gem pack delivery delay", "Purchased a virtual bundle and requested billing verification."),
        ("Refund confirmation inquiry", "Requested status confirmation for a recent store refund."),
    ),
    "gacha": (
        ("Banner drop rate inquiry", "Pulled multiple times on Solstice Vanguard Banner and noticed unusually low top-tier drops."),
        ("Summon history verification", "Requested verification of recent banner summon results."),
    ),
    "login": (
        ("Connection drop during sign-in", "Experienced repeated session disconnects while entering Glass Citadel."),
        ("Slow lobby loading", "Lobby sign-in timed out several times today."),
    ),
    "bug": (
        ("Stage reward display glitch", "Reward summary panel flickered after clearing a stage."),
        ("Inventory count refresh", "Item count updated only after reopening inventory."),
    ),
    "account": (
        ("Guild roster sync", "Guild member count took a moment to update after joining."),
        ("Quest progress check", "Checked completion status for a daily harbor quest."),
    ),
}

REVIEW_POSITIVE: tuple[tuple[str, str], ...] = (
    ("Great tactical pace", "Collecting heroes in Solstice Shard feels smooth and fair."),
    ("Solid daily loop", "Quests and stage clears flow nicely on short sessions."),
    ("Clean RPG world", "Really enjoying the Glass Citadel storyline and character roles."),
)

REVIEW_NEGATIVE: tuple[tuple[str, str], ...] = (
    ("Rough experience today", "Had trouble staying connected and saw unexpected store issues."),
    ("Banner rates feel off", "Many pulls with almost no high-rarity drops compared to the posted table."),
    ("Billing frustration", "Had to request a refund after an issue with a gem bundle."),
)

REPORT_TEMPLATES: dict[str, str] = {
    "macro_suspect": "Automated observation: repeated rapid stage loops reported by another player.",
    "exploit_suspect": "Player reported suspected duplicate reward claim behavior.",
    "chat_abuse": "Synthetic community moderation report for channel etiquette violation.",
}


TEST_CASES_CATALOG: tuple[dict[str, Any], ...] = (
    {"test_case_id": "TC-001", "suite": "auth", "title": "Session token handshake", "target": "/api/v1/session/login", "is_critical": True},
    {"test_case_id": "TC-002", "suite": "economy", "title": "Wallet gold ledger invariant", "target": "/api/v1/quests/claim", "is_critical": True},
    {"test_case_id": "TC-003", "suite": "gacha", "title": "Gacha pull deduction and inventory sync", "target": "/api/v1/gacha/pull", "is_critical": True},
    {"test_case_id": "TC-004", "suite": "billing", "title": "Virtual purchase gem credit idempotency", "target": "/api/v1/purchases/verify", "is_critical": True},
    {"test_case_id": "TC-005", "suite": "stage", "title": "Stage clear reward timing check", "target": "/api/v1/stages/clear", "is_critical": False},
    {"test_case_id": "TC-006", "suite": "economy", "title": "Shop purchase non-negative balance guard", "target": "/api/v1/shop/buy", "is_critical": True},
    {"test_case_id": "TC-007", "suite": "lore", "title": "Canon version relation lookup", "target": "/api/v1/lore/relations", "is_critical": False},
    {"test_case_id": "TC-008", "suite": "api", "title": "Public health endpoint latency", "target": "/api/v1/health", "is_critical": False},
    {"test_case_id": "TC-009", "suite": "api", "title": "Banner catalog cache freshness", "target": "/api/v1/catalog/banners", "is_critical": False},
    {"test_case_id": "TC-010", "suite": "community", "title": "Guild roster count consistency", "target": "/api/v1/guilds", "is_critical": False},
)

# (method, route, backend_service, requires_user)
API_ROUTES: tuple[tuple[str, str, str, bool], ...] = (
    ("GET", "/api/v1/health", "gateway", False),
    ("GET", "/api/v1/catalog/banners", "gateway", False),
    ("POST", "/api/v1/session/login", "gateway", True),
    ("POST", "/api/v1/quests/claim", "gameplay", True),
    ("POST", "/api/v1/shop/buy", "wallet", True),
    ("POST", "/api/v1/gacha/pull", "gacha", True),
    ("POST", "/api/v1/purchases/verify", "wallet", True),
)
