"""M4 QA, observability, traces/logs, service incidents, and recovery actions engine."""

from __future__ import annotations

from dataclasses import dataclass
import hashlib
import random
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from gdl.catalogs import API_ROUTES, TEST_CASES_CATALOG
from gdl.models import (
    ApiRequest,
    Build,
    Incident,
    LogEntry,
    Patch,
    RecoveryAction,
    ServiceIncident,
    Span,
    TestCase,
    TestRun,
)

_ROUTES_BY_PATH = {route: (method, service, requires_user) for method, route, service, requires_user in API_ROUTES}


@dataclass(frozen=True)
class QaEventSpec:
    virtual_tick: int
    user_id: str | None
    payload: dict[str, Any]
    game_version: str
    event_type: str = "api_request"


def _synthetic_sha(seed: int, tag: str) -> str:
    return hashlib.sha256(f"{seed}:sha:{tag}".encode("utf-8")).hexdigest()[:12]


def _qa_rng(seed: int, salt: str) -> random.Random:
    digest = hashlib.sha256(f"{seed}:m4-qa:{salt}".encode("utf-8")).digest()
    return random.Random(int.from_bytes(digest[:8], "big"))


def _latest_stable_build(session: Session, world_id: str, excluding: str) -> Build | None:
    return session.scalar(
        select(Build)
        .where(
            Build.world_id == world_id,
            Build.build_id != excluding,
            Build.status == "released",
        )
        .order_by(Build.built_day.desc(), Build.build_id.desc())
        .limit(1)
    )


def requested_build_is_rolled_back(session: Session, world_id: str, version: str) -> bool:
    latest = _latest_build(session, world_id)
    return latest is not None and latest.game_version == version and latest.status == "rolled_back"


def _latest_build(session: Session, world_id: str) -> Build | None:
    return session.scalar(
        select(Build)
        .where(Build.world_id == world_id)
        .order_by(Build.built_day.desc(), Build.build_id.desc())
        .limit(1)
    )


def _ensure_build_for_version(
    session: Session,
    world_id: str,
    seed: int,
    game_version: str,
    day_index: int,
    day_start_tick: int,
) -> Build:
    latest = _latest_build(session, world_id)
    if latest is not None and latest.game_version == game_version:
        if latest.status == "released":
            return latest
        stable = _latest_stable_build(session, world_id, latest.build_id)
        if stable is not None:
            return stable

    build_count = session.scalar(
        select(func.count()).select_from(Build).where(Build.world_id == world_id)
    ) or 0
    patch = session.scalar(
        select(Patch)
        .where(Patch.world_id == world_id, Patch.game_version == game_version)
        .order_by(Patch.release_day.desc(), Patch.patch_id.desc())
        .limit(1)
    )
    build_id = f"BLD-{build_count + 1:03d}"
    build = Build(
        world_id=world_id,
        build_id=build_id,
        game_version=game_version,
        patch_id=patch.patch_id if patch is not None else None,
        commit_sha=_synthetic_sha(seed, f"{build_id}:{game_version}"),
        built_day=day_index,
        virtual_tick=day_start_tick,
        status="released",
    )
    session.add(build)
    session.flush()
    return build


def generate_m4_qa_day(
    session: Session,
    world_id: str,
    seed: int,
    day_index: int,
    day_start_tick: int,
    game_version: str,
    active_user_ids: list[str],
    player_ids: list[str],
    active_incidents: list[Incident],
) -> tuple[
    list[TestRun],
    list[ApiRequest],
    list[Span],
    list[LogEntry],
    list[ServiceIncident],
    list[RecoveryAction],
    list[QaEventSpec],
]:
    """Generate M4 builds, test runs, API requests, spans, logs, service incidents, and recovery actions."""
    rng = _qa_rng(seed, f"day_{day_index}")
    build = _ensure_build_for_version(
        session, world_id, seed, game_version, day_index, day_start_tick
    )

    inc_5xx = [i for i in active_incidents if i.type == "api_5xx"]
    inc_timeout = [i for i in active_incidents if i.type == "timeout"]
    inc_dup = [i for i in active_incidents if i.type == "duplicate_request"]
    inc_reg = [i for i in active_incidents if i.type == "regression_after_patch"]
    inc_flaky = [i for i in active_incidents if i.type == "flaky_test"]

    prior_build = _latest_stable_build(session, world_id, build.build_id) if inc_reg else None
    rollback_tick = (
        day_start_tick + 8_000 + (max(i.params.get("count", 18) for i in inc_reg) - 1) * 95 + 1800
        if prior_build is not None
        else None
    )

    def build_at(tick: int) -> Build:
        if prior_build is not None and rollback_tick is not None and tick >= rollback_tick:
            return prior_build
        return build

    test_cases = list(
        session.scalars(
            select(TestCase)
            .where(TestCase.world_id == world_id)
            .order_by(TestCase.test_case_id.asc())
        )
    )

    if not test_cases:
        test_cases = [TestCase(world_id=world_id, **case) for case in TEST_CASES_CATALOG]
        session.add_all(test_cases)
        session.flush()

    test_runs: list[TestRun] = []
    tr_counter = 0
    flaky_targets = {
        str(i.params.get("test_case_id", "TC-005")) for i in inc_flaky
    }

    for tc in test_cases:
        has_regression = bool(inc_reg) and tc.is_critical and tc.test_case_id in (
            "TC-002", "TC-003", "TC-004",
        )
        attempts = 3 + int(has_regression) if tc.test_case_id in flaky_targets else 1
        for attempt_i in range(attempts):
            tr_counter += 1
            run_tick = day_start_tick + 300 + tr_counter * 10
            if has_regression and attempt_i == 0:
                status_val = "failed"
                err_sig: str | None = "AssertionError: post_release_contract_mismatch"
                dur = rng.randint(180, 620)
            elif tc.test_case_id in flaky_targets:
                status_val = ("failed", "flaky", "passed")[attempt_i - int(has_regression)]
                err_sig = (
                    None
                    if status_val == "passed"
                    else "TimingMismatchError: intermittent_async_race"
                )
                dur = rng.randint(250, 950)
            else:
                status_val = "passed"
                err_sig = None
                dur = rng.randint(35, 240)

            test_runs.append(
                TestRun(
                    world_id=world_id,
                    test_run_id=f"TR-{day_index:04d}-{tr_counter:04d}",
                    day_index=day_index,
                    virtual_tick=run_tick,
                    build_id=build.build_id,
                    test_case_id=tc.test_case_id,
                    status=status_val,
                    duration_ms=dur,
                    error_signature=err_sig,
                )
            )

    # API requests, spans, logs, and api_request events
    api_requests: list[ApiRequest] = []
    spans: list[Span] = []
    logs: list[LogEntry] = []
    api_events: list[QaEventSpec] = []

    req_counter = 0
    span_counter = 0
    log_counter = 0
    request_users = active_user_ids or player_ids

    def emit_request_trace(
        tick: int,
        method: str,
        route: str,
        svc: str,
        user_id: str | None,
        status_code: int,
        latency_ms: int,
        request_key: str | None,
        span_status: str,
        log_level: str,
        log_message: str,
        error_code: str | None,
    ) -> None:
        nonlocal req_counter, span_counter, log_counter
        request_build = build_at(tick)
        req_counter += 1
        if request_key is None:
            request_key = f"RK-{day_index:04d}-{req_counter:06d}"
        trace_id = f"TRC-{day_index:04d}-{req_counter:05d}"
        request_id = f"REQ-{day_index:04d}-{req_counter:06d}"

        span_counter += 1
        root_span_id = f"SPN-{day_index:04d}-{span_counter:06d}"
        span_counter += 1
        child_span_id = f"SPN-{day_index:04d}-{span_counter:06d}"

        log_counter += 1
        log_id = f"LOG-{day_index:04d}-{log_counter:06d}"

        api_requests.append(
            ApiRequest(
                world_id=world_id,
                request_id=request_id,
                day_index=day_index,
                virtual_tick=tick,
                trace_id=trace_id,
                build_id=request_build.build_id,
                user_id=user_id,
                method=method,
                route=route,
                status_code=status_code,
                latency_ms=latency_ms,
                request_key=request_key,
            )
        )
        spans.append(
            Span(
                world_id=world_id,
                span_id=root_span_id,
                day_index=day_index,
                trace_id=trace_id,
                parent_span_id=None,
                build_id=request_build.build_id,
                service="gateway",
                operation=f"{method} {route}",
                start_tick=tick,
                duration_ms=latency_ms,
                status=span_status,
            )
        )
        spans.append(
            Span(
                world_id=world_id,
                span_id=child_span_id,
                day_index=day_index,
                trace_id=trace_id,
                parent_span_id=root_span_id,
                build_id=request_build.build_id,
                service=svc,
                operation=f"handle:{route}",
                start_tick=tick,
                duration_ms=max(1, int(latency_ms * 0.72)),
                status=span_status,
            )
        )
        logs.append(
            LogEntry(
                world_id=world_id,
                log_id=log_id,
                day_index=day_index,
                virtual_tick=tick,
                trace_id=trace_id,
                span_id=child_span_id,
                build_id=request_build.build_id,
                level=log_level,
                service=svc,
                message=log_message,
                error_code=error_code,
            )
        )
        api_events.append(
            QaEventSpec(
                virtual_tick=tick,
                user_id=user_id,
                game_version=request_build.game_version,
                payload={
                    "route": route,
                    "status_code": status_code,
                    "latency_ms": latency_ms,
                    "trace_id": trace_id,
                    "request_id": request_id,
                    "build_id": request_build.build_id,
                },
            )
        )

    # Normal baseline requests (both anonymous user_id=None and authenticated user_id)
    baseline_count = max(24, min(90, len(active_user_ids) // 2 + 18))
    for i in range(baseline_count):
        method, route, svc, req_user = API_ROUTES[i % len(API_ROUTES)]
        uid = rng.choice(request_users) if req_user else None
        tick = day_start_tick + rng.randint(100, 85_000)
        latency = rng.randint(18, 165)
        emit_request_trace(
            tick=tick,
            method=method,
            route=route,
            svc=svc,
            user_id=uid,
            status_code=200,
            latency_ms=latency,
            request_key=None,
            span_status="ok",
            log_level="INFO",
            log_message=f"Completed {method} {route} in {latency}ms",
            error_code=None,
        )

    service_incidents: list[ServiceIncident] = []
    recovery_actions: list[RecoveryAction] = []
    sinc_counter = 0
    rec_counter = 0

    def open_service_incident(
        tick: int,
        severity: str,
        route: str,
        symptom: str,
        action_type: str,
        action_notes: str,
        recovery_tick: int,
        target_version: str | None = None,
    ) -> None:
        nonlocal sinc_counter, rec_counter
        affected_build = build_at(tick)
        resolved = action_type in ("rollback", "restart")
        sinc_counter += 1
        rec_counter += 1
        sinc_id = f"SINC-{day_index:04d}-{sinc_counter:03d}"
        act_id = f"REC-{day_index:04d}-{rec_counter:03d}"
        service_incidents.append(
            ServiceIncident(
                world_id=world_id,
                service_incident_id=sinc_id,
                opened_day=day_index,
                resolved_day=day_index if resolved else None,
                virtual_tick=tick,
                build_id=affected_build.build_id,
                severity=severity,
                status="resolved" if resolved else "mitigated",
                affected_route=route,
                symptom_summary=symptom,
            )
        )
        recovery_actions.append(
            RecoveryAction(
                world_id=world_id,
                action_id=act_id,
                day_index=day_index,
                virtual_tick=recovery_tick,
                service_incident_id=sinc_id,
                build_id=affected_build.build_id,
                action_type=action_type,
                target_version=target_version,
                notes=action_notes,
            )
        )
        api_events.extend((
            QaEventSpec(tick, None, {"service_incident_id": sinc_id},
                        affected_build.game_version, "service_incident_opened"),
            QaEventSpec(recovery_tick, None, {"action_id": act_id},
                        affected_build.game_version, "recovery_action_recorded"),
        ))

    # Incident: api_5xx
    for inc in inc_5xx:
        target_route = inc.params.get("route", "/api/v1/gacha/pull")
        method, service, requires_user = _ROUTES_BY_PATH[target_route]
        err_count = inc.params.get("count", 16)
        first_tick = day_start_tick + 12_000
        for idx in range(err_count):
            tick = first_tick + idx * 120
            uid = rng.choice(request_users) if requires_user else None
            code = rng.choice((500, 502, 503))
            lat = rng.randint(120, 480)
            emit_request_trace(
                tick=tick,
                method=method,
                route=target_route,
                svc=service,
                user_id=uid,
                status_code=code,
                latency_ms=lat,
                request_key=None,
                span_status="error",
                log_level="ERROR",
                log_message=f"Unhandled server error ({code}) while serving {target_route}",
                error_code=f"ERR_HTTP_{code}",
            )
        open_service_incident(
            tick=first_tick + min(300, (err_count - 1) * 120),
            recovery_tick=first_tick + (err_count - 1) * 120 + 1800,
            severity="sev2",
            route=target_route,
            symptom=f"Elevated HTTP 5xx error rate observed on {target_route}.",
            action_type="restart",
            action_notes=f"Restarted worker pool handling {target_route} and verified error rate drop.",
        )

    # Incident: timeout
    for inc in inc_timeout:
        target_route = inc.params.get("route", "/api/v1/shop/buy")
        method, service, requires_user = _ROUTES_BY_PATH[target_route]
        t_count = inc.params.get("count", 14)
        first_tick = day_start_tick + 24_000
        for idx in range(t_count):
            tick = first_tick + idx * 150
            uid = rng.choice(request_users) if requires_user else None
            lat = rng.randint(3200, 6400)
            emit_request_trace(
                tick=tick,
                method=method,
                route=target_route,
                svc=service,
                user_id=uid,
                status_code=504,
                latency_ms=lat,
                request_key=None,
                span_status="timeout",
                log_level="ERROR",
                log_message=f"Downstream call exceeded deadline ({lat}ms) on {target_route}",
                error_code="ERR_GATEWAY_TIMEOUT",
            )
        open_service_incident(
            tick=first_tick + min(300, (t_count - 1) * 150),
            recovery_tick=first_tick + (t_count - 1) * 150 + 1800,
            severity="sev2",
            route=target_route,
            symptom=f"Severe tail-latency and HTTP 504 timeout surge detected on {target_route}.",
            action_type="mitigate",
            action_notes=f"Applied connection pool limit and circuit breaker for {target_route}.",
        )

    # Incident: duplicate_request
    for inc in inc_dup:
        target_route = inc.params.get("route", "/api/v1/quests/claim")
        method, service, requires_user = _ROUTES_BY_PATH[target_route]
        dup_groups = inc.params.get("groups", 8)
        first_tick = day_start_tick + 36_000
        for g_idx in range(dup_groups):
            uid = rng.choice(request_users) if requires_user else None
            shared_key = f"RK-{day_index:04d}-{req_counter + 1:06d}"
            base_t = first_tick + g_idx * 90
            for rep in range(3):
                lat = rng.randint(30, 140)
                emit_request_trace(
                    tick=base_t + rep,
                    method=method,
                    route=target_route,
                    svc=service,
                    user_id=uid,
                    status_code=200 if rep == 0 else 409,
                    latency_ms=lat,
                    request_key=shared_key,
                    span_status="ok" if rep == 0 else "error",
                    log_level="INFO" if rep == 0 else "WARN",
                    log_message=(
                        f"Accepted request key {shared_key}"
                        if rep == 0
                        else f"Repeated submission detected for request key {shared_key}"
                    ),
                    error_code=None if rep == 0 else "WARN_DUPLICATE_KEY",
                )

    # Incident: regression_after_patch (high 5xx + critical test failure + rollback recovery)
    for inc in inc_reg:
        target_route = inc.params.get("route", "/api/v1/gacha/pull")
        method, service, requires_user = _ROUTES_BY_PATH[target_route]
        err_count = inc.params.get("count", 18)
        first_tick = day_start_tick + 8_000
        for idx in range(err_count):
            tick = first_tick + idx * 95
            uid = rng.choice(request_users) if requires_user else None
            lat = rng.randint(150, 550)
            emit_request_trace(
                tick=tick,
                method=method,
                route=target_route,
                svc=service,
                user_id=uid,
                status_code=500,
                latency_ms=lat,
                request_key=None,
                span_status="error",
                log_level="ERROR",
                log_message=f"Build {build.build_id} ({build.game_version}) threw 500 on {target_route}",
                error_code="ERR_RELEASE_500",
            )
        target_version = prior_build.game_version if prior_build is not None else None
        action_type = "rollback" if prior_build is not None else "mitigate"
        notes = (
            f"Restored previously released version {target_version}."
            if prior_build is not None
            else f"Limited traffic to {target_route} while the release checks were investigated."
        )
        open_service_incident(
            tick=first_tick + min(240, (err_count - 1) * 95),
            recovery_tick=rollback_tick if rollback_tick is not None else first_tick + (err_count - 1) * 95 + 1800,
            severity="sev1",
            route=target_route,
            symptom=f"Critical 5xx errors and failed release checks observed on {target_route}.",
            action_type=action_type,
            action_notes=notes,
            target_version=target_version,
        )

    if rollback_tick is not None:
        build.status = "rolled_back"

    if build.built_day == day_index:
        api_events.append(QaEventSpec(
            build.virtual_tick, None, {"build_id": build.build_id},
            build.game_version, "build_released",
        ))
    api_events.extend(
        QaEventSpec(run.virtual_tick, None, {"test_run_id": run.test_run_id, "build_id": run.build_id},
                    build.game_version, "test_run_completed")
        for run in test_runs
    )

    return (
        test_runs,
        api_requests,
        spans,
        logs,
        service_incidents,
        recovery_actions,
        api_events,
    )
