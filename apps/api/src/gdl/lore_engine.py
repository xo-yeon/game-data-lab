"""M3 Lore (Worldbuilding) deterministic generator, control groups, and M3 incidents."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from gdl.catalogs import CHARACTERS_CATALOG, ITEMS_CATALOG
from gdl.models import (
    CanonVersion,
    Entity,
    Incident,
    LoreDocument,
    LorePassage,
    Relation,
)
from gdl.schemas import InvalidIncidentError

# Original fictional locations, factions, and NPCs for Solstice Shard
LORE_LOCATIONS: tuple[tuple[str, str, str], ...] = (
    ("LOC-001", "Glass Citadel", "Sun-lit fortress overlooking the central solstice ridge."),
    ("LOC-002", "Sunken Spire", "Ancient observatory half-submerged along the northern coast."),
    ("LOC-003", "Ember Market", "Bustling trade quarter built beside geothermal forges."),
    ("LOC-004", "Tidebound Harbor", "Archive port connecting maritime guilds and eastern coves."),
)

LORE_FACTIONS: tuple[tuple[str, str, str], ...] = (
    ("FAC-001", "Sunward Order", "Sworn guardians maintaining beacons across Glass Citadel."),
    ("FAC-002", "Ashen Concord", "Artisan-warriors defending the volcanic trade roads."),
    ("FAC-003", "Tidebound Archive", "Scholars chronicling eras, relics, and shifting tides."),
    ("FAC-004", "Verdant Circle", "Wardens cultivating frontier sanctuaries and herb craft."),
)

LORE_NPCS: tuple[tuple[str, str, str], ...] = (
    ("NPC-001", "Archivist Veyla", "Chief chronicler of the Tidebound Archive."),
    ("NPC-002", "Magistrate Oren", "Civil steward presiding over Glass Citadel courts."),
    ("NPC-003", "Quartermaster Talia", "Logistics director of Ember Market caravans."),
)


_LORE_INCIDENTS = {"canon_conflict", "timeline_error", "missing_source"}
_ENTITY_IDS = (
    {str(row["character_id"]) for row in CHARACTERS_CATALOG}
    | {str(row["item_id"]) for row in ITEMS_CATALOG}
    | {entry[0] for entry in (*LORE_LOCATIONS, *LORE_FACTIONS, *LORE_NPCS)}
)


def validate_lore_incident_entities(kind: str, params: dict[str, Any]) -> None:
    if kind not in _LORE_INCIDENTS:
        return
    for key in ("subject", "object"):
        if key in params and params[key] not in _ENTITY_IDS:
            raise InvalidIncidentError(f"Unknown lore entity '{params[key]}' in {key}")


_Claim = tuple[str, str, str, str, int, int]


@dataclass(frozen=True)
class _DocumentSpec:
    canon_version_id: str
    title: str
    doc_type: str
    claims: list[_Claim]


_BASELINE_DOCUMENTS = (
    _DocumentSpec(
        canon_version_id="CV-001",
        title="Charter of the Four Orders",
        doc_type="chronicle",
        claims=[
            (
                "From Year 100 to Year 250, Aelira Sunward served under the banner of the Sunward Order.",
                "CHR-001",
                "belongs_to_faction",
                "FAC-001",
                100,
                250,
            ),
            (
                "In the early Chronicle of Glass (Years 100-250), Vaelor Ashcrown was recorded as an envoy of the Sunward Order.",
                "CHR-002",
                "belongs_to_faction",
                "FAC-001",
                100,
                250,
            ),
            (
                "Mirela Tidekeeper held senior rank in the Tidebound Archive throughout Years 110 to 240.",
                "CHR-003",
                "belongs_to_faction",
                "FAC-003",
                110,
                240,
            ),
            (
                "Torin Glasswarden guarded the outer battlements for the Sunward Order between Years 105 and 230.",
                "CHR-004",
                "belongs_to_faction",
                "FAC-001",
                105,
                230,
            ),
            (
                "Orin Cinderblade pledged his forge blade to the Ashen Concord from Year 115 to Year 245.",
                "CHR-005",
                "belongs_to_faction",
                "FAC-002",
                115,
                245,
            ),
            (
                "Selenia Verdant tended the coastal groves of the Verdant Circle from Year 120 to Year 250.",
                "CHR-006",
                "belongs_to_faction",
                "FAC-004",
                120,
                250,
            ),
        ],
    ),
    _DocumentSpec(
        canon_version_id="CV-001",
        title="Garrison Logs of Aelira Sunward",
        doc_type="biography",
        claims=[
            (
                "Between Year 100 and Year 149, Aelira Sunward was stationed at Glass Citadel.",
                "CHR-001",
                "stationed_at",
                "LOC-001",
                100,
                149,
            ),
            (
                "Starting in Year 150 through Year 220, Aelira Sunward transferred to garrison the Sunken Spire.",
                "CHR-001",
                "stationed_at",
                "LOC-002",
                150,
                220,
            ),
        ],
    ),
    _DocumentSpec(
        canon_version_id="CV-001",
        title="Armory Registry of Solstice Relics",
        doc_type="artifact_log",
        claims=[
            (
                "Aelira Sunward carried the Sunsteel Greatsword during the citadel campaigns of Years 120 to 220.",
                "CHR-001",
                "wields_item",
                "ITM-001",
                120,
                220,
            ),
            (
                "Vaelor Ashcrown bore the Ashen Aegis across the ember passes from Year 130 to Year 235.",
                "CHR-002",
                "wields_item",
                "ITM-002",
                130,
                235,
            ),
            (
                "Mirela Tidekeeper navigated the fog shoals using the Tidebound Lantern from Year 140 to Year 240.",
                "CHR-003",
                "wields_item",
                "ITM-003",
                140,
                240,
            ),
        ],
    ),
    _DocumentSpec(
        canon_version_id="CV-001",
        title="Civic Atlas of the Realm",
        doc_type="codex",
        claims=[
            (
                "The Sunward Order maintained its primary headquarters inside Glass Citadel (Years 80-300).",
                "FAC-001",
                "headquartered_at",
                "LOC-001",
                80,
                300,
            ),
            (
                "The Ashen Concord operated from Ember Market's basalt halls (Years 90-300).",
                "FAC-002",
                "headquartered_at",
                "LOC-003",
                90,
                300,
            ),
            (
                "Archivist Veyla led the Tidebound Archive from Year 150 to Year 260.",
                "NPC-001",
                "leads_faction",
                "FAC-003",
                150,
                260,
            ),
            (
                "Magistrate Oren governed Glass Citadel's civil assembly from Year 160 to Year 250.",
                "NPC-002",
                "governs_location",
                "LOC-001",
                160,
                250,
            ),
        ],
    ),
)

_REVISION_DOCUMENT = _DocumentSpec(
    canon_version_id="CV-002",
    title="Revised Chronicles of Vaelor Ashcrown",
    doc_type="chronicle",
    claims=[
        (
            "In the Canon v2.0 revision, Vaelor Ashcrown belonged to the Ashen Concord from Year 100 to Year 250 rather than the Sunward Order.",
            "CHR-002",
            "belongs_to_faction",
            "FAC-002",
            100,
            250,
        ),
        (
            "Under Canon v2.0, the Solstice Shard was archived at Tidebound Harbor from Year 180 to Year 260.",
            "ITM-005",
            "stored_at",
            "LOC-004",
            180,
            260,
        ),
    ],
)


@dataclass(frozen=True)
class LorePublishedEventSpec:
    virtual_tick: int
    payload: dict[str, Any]


def seed_m3_entities_and_base_canon(
    session: Session,
    world_id: str,
    game_version: str,
    day_index: int,
) -> None:
    """Seed base CanonVersion (CV-001) and all 35 Entities (sharing M2 CHR-* & ITM-* IDs)."""
    session.add(
        CanonVersion(
            world_id=world_id,
            canon_version_id="CV-001",
            label="Canon v1.0 — Age of Glass",
            game_version=game_version,
            introduced_day=day_index,
            is_active=True,
        )
    )

    entities: list[Entity] = []
    for ch in CHARACTERS_CATALOG:
        entities.append(
            Entity(
                world_id=world_id,
                entity_id=str(ch["character_id"]),
                entity_type="character",
                name=str(ch["name"]),
                summary=(
                    f"{ch['rarity'].title()} {ch['element']} {ch['role']} hero of Solstice Shard."
                ),
            )
        )
    for it in ITEMS_CATALOG:
        entities.append(
            Entity(
                world_id=world_id,
                entity_id=str(it["item_id"]),
                entity_type="item",
                name=str(it["name"]),
                summary=(
                    f"{it['rarity'].title()} {it['category']} relic catalogued in Solstice Shard."
                ),
            )
        )
    for eid, name, summary in LORE_LOCATIONS:
        entities.append(
            Entity(
                world_id=world_id,
                entity_id=eid,
                entity_type="location",
                name=name,
                summary=summary,
            )
        )
    for eid, name, summary in LORE_FACTIONS:
        entities.append(
            Entity(
                world_id=world_id,
                entity_id=eid,
                entity_type="faction",
                name=name,
                summary=summary,
            )
        )
    for eid, name, summary in LORE_NPCS:
        entities.append(
            Entity(
                world_id=world_id,
                entity_id=eid,
                entity_type="npc",
                name=name,
                summary=summary,
            )
        )
    session.add_all(entities)
    session.flush()


def _has_canon_conflict(
    session: Session, world_id: str, params: dict[str, Any], *, include_planned: bool = False
) -> bool:
    canon = params.get("canon_version_id", "CV-001")
    subject = params.get("subject", "CHR-001")
    predicate = params.get("predicate", "belongs_to_faction")
    obj = params.get("object", "FAC-002")
    start = params.get("valid_from", 120)
    end = params.get("valid_to", 210)
    if include_planned:
        for document in (*_BASELINE_DOCUMENTS, _REVISION_DOCUMENT):
            if document.canon_version_id == canon and any(
                s == subject and p == predicate and o != obj and low <= end and high >= start
                for _, s, p, o, low, high in document.claims
            ):
                return True

    return session.scalar(
        select(Relation.relation_id).where(
            Relation.world_id == world_id,
            Relation.canon_version_id == canon,
            Relation.subject == subject,
            Relation.predicate == predicate,
            Relation.object != obj,
            Relation.valid_from <= end,
            Relation.valid_to >= start,
            Relation.valid_from <= Relation.valid_to,
            Relation.passage_id.is_not(None),
        ).limit(1)
    ) is not None


def validate_lore_incident(
    session: Session, world_id: str, kind: str, params: dict[str, Any], start_day: int, next_day: int
) -> None:
    validate_lore_incident_entities(kind, params)
    if kind not in _LORE_INCIDENTS:
        return
    if params.get("canon_version_id") == "CV-002" and start_day == next_day:
        baseline = session.scalar(
            select(LoreDocument.document_id).where(
                LoreDocument.world_id == world_id,
                LoreDocument.title == _BASELINE_DOCUMENTS[0].title,
            ).limit(1)
        )
        if baseline is None:
            raise InvalidIncidentError("CV-002 is published after the first lore-enabled day")
    if kind == "canon_conflict" and not _has_canon_conflict(session, world_id, params, include_planned=True):
        raise InvalidIncidentError("canon_conflict must overlap a different claim in the same canon")


def generate_m3_lore_day(
    session: Session,
    world_id: str,
    day_index: int,
    day_start_tick: int,
    game_version: str,
    active_incidents: list[Incident],
) -> list[LorePublishedEventSpec]:
    """Generate deterministic M3 lore documents, passages, relations, control groups, and incidents."""
    published_events: list[LorePublishedEventSpec] = []
    if session.get(CanonVersion, (world_id, "CV-001")) is None:
        seed_m3_entities_and_base_canon(session, world_id, game_version, day_index)

    baseline_published = session.scalar(
        select(LoreDocument.document_id).where(
            LoreDocument.world_id == world_id,
            LoreDocument.title == _BASELINE_DOCUMENTS[0].title,
        ).limit(1)
    ) is not None
    revision_published = session.scalar(
        select(LoreDocument.document_id).where(
            LoreDocument.world_id == world_id,
            LoreDocument.title == _REVISION_DOCUMENT.title,
        ).limit(1)
    ) is not None

    doc_seq = (
        session.scalar(
            select(func.count())
            .select_from(LoreDocument)
            .where(LoreDocument.world_id == world_id)
        )
        or 0
    )
    rel_seq = (
        session.scalar(
            select(func.count())
            .select_from(Relation)
            .where(Relation.world_id == world_id)
        )
        or 0
    )
    tick_cursor = day_start_tick + 600

    def add_document_with_claims(
        canon_version_id: str,
        title: str,
        doc_type: str,
        claims: list[_Claim],
        # Each claim: (passage_text, subject, predicate, object, valid_from, valid_to)
    ) -> None:
        nonlocal doc_seq, rel_seq, tick_cursor
        doc_seq += 1
        doc_num = doc_seq
        document_id = f"DOC-{doc_num:03d}"
        session.add(
            LoreDocument(
                world_id=world_id,
                document_id=document_id,
                canon_version_id=canon_version_id,
                title=title,
                doc_type=doc_type,
                published_day=day_index,
                game_version=game_version,
            )
        )
        session.flush()

        for p_idx, (ptext, subj, pred, obj, v_from, v_to) in enumerate(claims, start=1):
            passage_id = f"PSG-{doc_num:03d}-{p_idx:02d}"
            session.add(
                LorePassage(
                    world_id=world_id,
                    passage_id=passage_id,
                    document_id=document_id,
                    passage_index=p_idx,
                    text=ptext,
                )
            )
            session.flush()

            rel_seq += 1
            relation_id = f"REL-{rel_seq:04d}"
            session.add(
                Relation(
                    world_id=world_id,
                    relation_id=relation_id,
                    canon_version_id=canon_version_id,
                    subject=subj,
                    predicate=pred,
                    object=obj,
                    valid_from=v_from,
                    valid_to=v_to,
                    passage_id=passage_id,
                    published_day=day_index,
                )
            )
            tick_cursor += 15
            published_events.append(
                LorePublishedEventSpec(
                    virtual_tick=tick_cursor,
                    payload={
                        "document_id": document_id,
                        "passage_id": passage_id,
                        "relation_id": relation_id,
                        "canon_version": canon_version_id,
                        "subject": subj,
                        "predicate": pred,
                        "object": obj,
                        "valid_from": v_from,
                        "valid_to": v_to,
                    },
                )
            )

    # Publish the baseline on the first enabled day, including upgraded worlds.
    if not baseline_published:
        for document in _BASELINE_DOCUMENTS:
            add_document_with_claims(
                document.canon_version_id, document.title, document.doc_type, document.claims
            )

    # Publish the cross-version control on the next enabled day.
    elif not revision_published:
        existing_cv2 = session.get(CanonVersion, (world_id, "CV-002"))
        if existing_cv2 is None:
            session.add(
                CanonVersion(
                    world_id=world_id,
                    canon_version_id="CV-002",
                    label="Canon v2.0 — Shattered Solstice Revision",
                    game_version=game_version,
                    introduced_day=day_index,
                    is_active=True,
                )
            )
            session.flush()

        document = _REVISION_DOCUMENT
        add_document_with_claims(
            document.canon_version_id, document.title, document.doc_type, document.claims
        )

    # Day >= 2: Conflict-free daily codex dispatch (non-overlapping future year bands)
    else:
        band_start = 300 + (day_index - 2) * 10
        band_end = band_start + 9
        char_id = f"CHR-{(day_index % 6) + 7:03d}"
        loc_id = LORE_LOCATIONS[day_index % len(LORE_LOCATIONS)][0]
        add_document_with_claims(
            canon_version_id="CV-001",
            title=f"Frontier Dispatch — Era {band_start}",
            doc_type="codex",
            claims=[
                (
                    f"Archive dispatch for Day {day_index}: patrol unit {char_id} surveyed {loc_id} during Years {band_start}-{band_end}.",
                    char_id,
                    "patrolled_location",
                    loc_id,
                    band_start,
                    band_end,
                )
            ],
        )

    # -----------------------------------------------------------------------
    # M3 Injected Incidents (ONLY generated when explicitly registered)
    # -----------------------------------------------------------------------
    session.flush()
    for inc in active_incidents:
        if inc.type not in _LORE_INCIDENTS:
            continue
        if tick_cursor + 15 >= day_start_tick + 86_400:
            raise InvalidIncidentError("Too many lore publications for one day")
        target_cv = str(inc.params.get("canon_version_id", "CV-001"))
        if session.get(CanonVersion, (world_id, target_cv)) is None:
            raise InvalidIncidentError(
                f"Canon {target_cv} is unavailable for {inc.incident_id}. Cancel or reschedule the incident."
            )
        if inc.type == "canon_conflict":
            subj = str(inc.params.get("subject", "CHR-001"))
            pred = str(inc.params.get("predicate", "belongs_to_faction"))
            obj = str(inc.params.get("object", "FAC-002"))
            v_from = int(inc.params.get("valid_from", 120))
            v_to = int(inc.params.get("valid_to", 210))
            if not _has_canon_conflict(session, world_id, inc.params):
                raise InvalidIncidentError(
                    f"No overlapping canon claim for {inc.incident_id}. Cancel or adjust the incident."
                )
            add_document_with_claims(
                canon_version_id=target_cv,
                title=f"Archive Addendum (Day {day_index})",
                doc_type="chronicle",
                claims=[
                    (
                        f"The manuscript records {subj} ({pred}) {obj} during Years {v_from}-{v_to}.",
                        subj,
                        pred,
                        obj,
                        v_from,
                        v_to,
                    )
                ],
            )
        elif inc.type == "timeline_error":
            subj = str(inc.params.get("subject", "CHR-003"))
            pred = str(inc.params.get("predicate", "stationed_at"))
            obj = str(inc.params.get("object", "LOC-003"))
            v_from = int(inc.params.get("valid_from", 340))
            v_to = int(inc.params.get("valid_to", 210))
            add_document_with_claims(
                canon_version_id=target_cv,
                title=f"Era Ledger (Day {day_index})",
                doc_type="chronicle",
                claims=[
                    (
                        f"Chronicle entry recording {subj} at {obj} from Year {v_from} until Year {v_to}.",
                        subj,
                        pred,
                        obj,
                        v_from,
                        v_to,
                    )
                ],
            )
        elif inc.type == "missing_source":
            subj = str(inc.params.get("subject", "ITM-001"))
            pred = str(inc.params.get("predicate", "forged_by"))
            obj = str(inc.params.get("object", "FAC-003"))
            v_from = int(inc.params.get("valid_from", 70))
            v_to = int(inc.params.get("valid_to", 95))
            rel_seq += 1
            relation_id = f"REL-{rel_seq:04d}"
            session.add(
                Relation(
                    world_id=world_id,
                    relation_id=relation_id,
                    canon_version_id=target_cv,
                    subject=subj,
                    predicate=pred,
                    object=obj,
                    valid_from=v_from,
                    valid_to=v_to,
                    passage_id=None,
                    published_day=day_index,
                )
            )
            tick_cursor += 15
            published_events.append(
                LorePublishedEventSpec(
                    virtual_tick=tick_cursor,
                    payload={
                        "document_id": None,
                        "passage_id": None,
                        "relation_id": relation_id,
                        "canon_version": target_cv,
                        "subject": subj,
                        "predicate": pred,
                        "object": obj,
                        "valid_from": v_from,
                        "valid_to": v_to,
                    },
                )
            )

    return published_events
