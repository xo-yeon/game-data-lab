"use client";

import { useCallback, useEffect, useState } from "react";
import { MetricsChart } from "@/components/MetricsChart";
import {
  DEFAULT_WORLD_CONFIG,
  type DailyMetric,
  type DomainToggles,
  type GameEvent,
  type IncidentItem,
  type IncidentType,
  type WorldAdmin,
  type WorldConfig,
  type WorldPublic,
} from "@/lib/types";

interface ApiErrorShape {
  detail?: string | { loc: (string | number)[]; msg: string }[];
}

const M2_RESOURCES: { id: string; label: string }[] = [
  { id: "items", label: "아이템" },
  { id: "characters", label: "캐릭터" },
  { id: "gacha-tables", label: "가챠 확률표" },
  { id: "inventories", label: "인벤토리" },
  { id: "quests", label: "퀘스트" },
  { id: "stage-attempts", label: "스테이지" },
  { id: "products", label: "상품" },
  { id: "purchases", label: "결제/환불" },
  { id: "patches", label: "패치" },
  { id: "liveops-events", label: "운영 이벤트" },
  { id: "notices", label: "공지" },
  { id: "guilds", label: "길드" },
  { id: "tickets", label: "문의" },
  { id: "reviews", label: "M2 리뷰" },
  { id: "reports", label: "M2 신고" },
  { id: "canon-versions", label: "M3 정사 버전" },
  { id: "lore-documents", label: "M3 세계관 문서" },
  { id: "lore-passages", label: "M3 근거 단락" },
  { id: "lore-entities", label: "M3 개체" },
  { id: "lore-relations", label: "M3 관계" },
  { id: "builds", label: "M4 빌드" },
  { id: "test-cases", label: "M4 테스트 사례" },
  { id: "test-runs", label: "M4 테스트 실행" },
  { id: "api-requests", label: "M4 API 요청" },
  { id: "logs", label: "M4 로그" },
  { id: "traces", label: "M4 트레이스/스팬" },
  { id: "service-incidents", label: "M4 관측 장애" },
  { id: "recovery-actions", label: "M4 대응/롤백" },
];

const M2_DOMAIN_CHECKBOXES: { key: keyof DomainToggles; label: string }[] = [
  { key: "m1_core", label: "M1 유저 · 접속 · 경제 원장" },
  { key: "m2_progression", label: "M2 진행 (레벨 · 퀘스트 · 스테이지)" },
  { key: "m2_items_gacha", label: "M2 아이템 · 캐릭터 · 가챠" },
  { key: "m2_monetization", label: "M2 매출 (가상 상품 · 결제 · 환불)" },
  { key: "m2_liveops", label: "M2 운영 (패치 · 이벤트 · 공지)" },
  { key: "m2_community", label: "M2 커뮤니티 (길드 · 신고 · 문의 · 리뷰)" },
  { key: "m3_lore", label: "M3 세계관 (문서 · 개체 · 관계 · 정사 버전)" },
  { key: "m4_qa", label: "M4 품질·장애 (빌드 · 테스트 · API · 로그 · 트레이스)" },
];

async function fetchJson<T>(url: string, init?: RequestInit): Promise<T> {
  const res = await fetch(url, init);
  const data = (await res.json().catch(() => ({}))) as T & ApiErrorShape;
  if (!res.ok) {
    const detail = Array.isArray(data.detail)
      ? data.detail.map(({ loc, msg }) => `${loc.slice(1).join(".")} ${msg}`).join(", ")
      : data.detail;
    throw new Error(detail || `Request failed (${res.status})`);
  }
  return data;
}

export function LabDashboard() {
  const [health, setHealth] = useState<{ status: string; db: string } | null>(null);
  const [worlds, setWorlds] = useState<WorldPublic[]>([]);
  const [selectedId, setSelectedId] = useState<string>("");
  const [worldAdmin, setWorldAdmin] = useState<WorldAdmin | null>(null);
  const [configDraft, setConfigDraft] = useState<WorldConfig>(DEFAULT_WORLD_CONFIG);

  const [metrics, setMetrics] = useState<DailyMetric[]>([]);
  const [events, setEvents] = useState<GameEvent[]>([]);
  const [eventsCursorHistory, setEventsCursorHistory] = useState<number[]>([0]);
  const [nextAfterSeq, setNextAfterSeq] = useState<number>(0);
  const [hasMoreEvents, setHasMoreEvents] = useState<boolean>(false);
  const [incidents, setIncidents] = useState<IncidentItem[]>([]);

  // M2 Domain Explorer
  const [domainResource, setDomainResource] = useState<string>("purchases");
  const [domainRows, setDomainRows] = useState<Record<string, unknown>[]>([]);

  // New world form
  const [newName, setNewName] = useState("Solstice Shard Dev");
  const [newWorldId, setNewWorldId] = useState("");
  const [newSeed, setNewSeed] = useState("42");
  const [newUserCount, setNewUserCount] = useState("100");
  const [showCreateForm, setShowCreateForm] = useState(false);

  // New incident form
  const [incType, setIncType] = useState<IncidentType>("activity_drop");
  const [incStartDay, setIncStartDay] = useState("0");
  const [incEndDay, setIncEndDay] = useState("0");
  const [incParamsText, setIncParamsText] = useState("{}");

  const [previewRevision, setPreviewRevision] = useState(0);
  const [batchDays, setBatchDays] = useState("10");
  const [batchProgress, setBatchProgress] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [statusMsg, setStatusMsg] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const loadWorlds = useCallback(async (preferredId?: string) => {
    const [h, w] = await Promise.all([
      fetchJson<{ status: string; db: string }>("/api/gdl/health"),
      fetchJson<{ worlds: WorldPublic[] }>("/api/gdl/worlds"),
    ]);
    setHealth(h);
    setWorlds(w.worlds);
    setSelectedId((prev) => {
      if (preferredId) return preferredId;
      if (prev && w.worlds.some((item) => item.world_id === prev)) return prev;
      return w.worlds[0]?.world_id ?? "";
    });
  }, []);

  const loadEventsPage = useCallback(async (worldId: string, afterSeq: number, signal?: AbortSignal) => {
    const res = await fetchJson<{
      events: GameEvent[];
      next_after_seq: number;
      has_more: boolean;
    }>(
      `/api/gdl/worlds/${encodeURIComponent(worldId)}/events?after_seq=${afterSeq}&limit=25`,
      { signal },
    );
    if (signal?.aborted) return;
    setEvents(res.events);
    setNextAfterSeq(res.next_after_seq);
    setHasMoreEvents(res.has_more);
  }, []);

  const loadWorldDetails = useCallback(
    async (worldId: string, signal?: AbortSignal, resetDraft = true) => {
      const worldPath = `/api/gdl/worlds/${encodeURIComponent(worldId)}`;
      const [adm, met, inc] = await Promise.all([
        fetchJson<WorldAdmin>(`${worldPath}/admin`, { signal }),
        fetchJson<{ metrics: DailyMetric[] }>(`${worldPath}/metrics`, { signal }),
        fetchJson<{ incidents: IncidentItem[] }>(`${worldPath}/incidents`, { signal }),
        loadEventsPage(worldId, 0, signal),
      ]);
      if (signal?.aborted) return;
      setWorldAdmin(adm);
      if (resetDraft) setConfigDraft(adm.config);
      setMetrics(met.metrics);
      setIncidents(inc.incidents);
      setIncStartDay(String(adm.next_day_index));
      setIncEndDay(String(adm.next_day_index));
      setEventsCursorHistory([0]);
    },
    [loadEventsPage],
  );

  useEffect(() => {
    loadWorlds().catch((e: unknown) => {
      setErrorMsg(e instanceof Error ? e.message : "초기화 실패");
    });
  }, [loadWorlds]);

  useEffect(() => {
    if (!selectedId) return;
    const controller = new AbortController();
    loadWorldDetails(selectedId, controller.signal).catch((error: unknown) => {
      if (!controller.signal.aborted) {
        setErrorMsg(error instanceof Error ? error.message : "World 조회 실패");
      }
    });
    return () => controller.abort();
  }, [selectedId, loadWorldDetails]);

  useEffect(() => {
    if (!selectedId) return;
    const controller = new AbortController();
    setDomainRows([]);
    fetchJson<{ items: Record<string, unknown>[] }>(
      `/api/gdl/worlds/${encodeURIComponent(selectedId)}/domain/${encodeURIComponent(domainResource)}?limit=15`,
      { signal: controller.signal },
    ).then(({ items }) => {
      if (!controller.signal.aborted) setDomainRows(items);
    }).catch((error: unknown) => {
      if (!controller.signal.aborted) {
        setErrorMsg(error instanceof Error ? error.message : "영역 데이터 조회 실패");
      }
    });
    return () => controller.abort();
  }, [selectedId, domainResource, previewRevision]);

  const worldReady = worldAdmin?.world_id === selectedId;

  async function handleCreateWorld(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setErrorMsg(null);
    setStatusMsg(null);
    try {
      const payload: Record<string, unknown> = {
        name: newName.trim(),
        seed: newSeed.trim() ? Number(newSeed) : 42,
        config: {
          ...DEFAULT_WORLD_CONFIG,
          user_count: Math.max(10, Math.min(1000, Number(newUserCount) || 100)),
        },
      };
      if (newWorldId.trim()) {
        payload.world_id = newWorldId.trim();
      }
      const created = await fetchJson<WorldAdmin>("/api/gdl/worlds", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      setShowCreateForm(false);
      setNewWorldId("");
      await loadWorlds(created.world_id);
      setStatusMsg(`World '${created.world_id}' 생성 완료`);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "World 생성 실패");
    } finally {
      setBusy(false);
    }
  }

  async function handleSaveConfig(e: React.FormEvent) {
    e.preventDefault();
    if (busy || !worldReady) return;
    setBusy(true);
    setErrorMsg(null);
    setStatusMsg(null);
    try {
      const updated = await fetchJson<WorldAdmin>(
        `/api/gdl/worlds/${encodeURIComponent(selectedId)}/config`,
        {
          method: "PATCH",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(configDraft),
        },
      );
      setWorldAdmin(updated);
      setConfigDraft(updated.config);
      setStatusMsg("설정 저장 완료 (다음 생성되는 날부터 적용됩니다)");
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "설정 저장 실패");
    } finally {
      setBusy(false);
    }
  }

  async function handleGenerateDays(rawCount: number) {
    if (busy || !worldReady || !worldAdmin) return;
    const count = Math.max(1, Math.min(31, Math.floor(rawCount) || 1));
    const startDay = worldAdmin.next_day_index;
    const targetWorldId = worldAdmin.world_id;
    setBusy(true);
    setErrorMsg(null);
    setStatusMsg(null);
    let generated = 0;
    let totalEvents = 0;
    try {
      for (let i = 0; i < count; i += 1) {
        const expectedDay = startDay + i;
        setBatchProgress(`${i + 1}/${count} (Day ${expectedDay})`);
        const res = await fetchJson<{
          day_index: number;
          event_count: number;
          idempotent: boolean;
        }>(`/api/gdl/worlds/${encodeURIComponent(targetWorldId)}/days`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ expected_day_index: expectedDay }),
        });
        generated += 1;
        totalEvents += res.event_count;
      }
      await loadWorlds(targetWorldId);
      await loadWorldDetails(targetWorldId, undefined, false);
      setPreviewRevision((revision) => revision + 1);
      const endDay = startDay + generated - 1;
      setStatusMsg(
        generated === 1
          ? `Day ${startDay} 생성 완료 (${totalEvents.toLocaleString()}건 이벤트)`
          : `Day ${startDay}~${endDay} (${generated}일) 연속 생성 완료 (총 ${totalEvents.toLocaleString()}건 이벤트)`,
      );
    } catch (err) {
      if (generated > 0) {
        await loadWorlds(targetWorldId).catch(() => undefined);
        await loadWorldDetails(targetWorldId, undefined, false).catch(() => undefined);
        setPreviewRevision((revision) => revision + 1);
      }
      const msg = err instanceof Error ? err.message : "하루 생성 실패";
      setErrorMsg(
        generated > 0 ? `${generated}일 생성 후 중단됨: ${msg}` : msg,
      );
    } finally {
      setBatchProgress(null);
      setBusy(false);
    }
  }

  async function handleAddIncident(e: React.FormEvent) {
    e.preventDefault();
    if (busy || !worldReady) return;
    setBusy(true);
    setErrorMsg(null);
    setStatusMsg(null);
    try {
      const parsedParams = incParamsText.trim()
        ? (JSON.parse(incParamsText) as Record<string, unknown>)
        : {};
      const created = await fetchJson<IncidentItem>(
        `/api/gdl/worlds/${encodeURIComponent(selectedId)}/incidents`,
        {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            type: incType,
            start_day: Number(incStartDay),
            end_day: Number(incEndDay),
            params: parsedParams,
          }),
        },
      );
      setIncidents((prev) => [...prev, created]);
      setStatusMsg(
        `사건 ${created.incident_id} (${created.type}, Day ${created.start_day}~${created.end_day}) 등록 완료`,
      );
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "사건 등록 실패");
    } finally {
      setBusy(false);
    }
  }

  async function handleCancelIncident(incidentId: string) {
    if (busy || !worldReady) return;
    setBusy(true);
    setErrorMsg(null);
    setStatusMsg(null);
    try {
      const path = `/api/gdl/worlds/${encodeURIComponent(selectedId)}/incidents`;
      await fetchJson(`${path}/${encodeURIComponent(incidentId)}/cancel`, { method: "POST" });
      const result = await fetchJson<{ incidents: IncidentItem[] }>(path);
      setIncidents(result.incidents);
      setStatusMsg(`사건 ${incidentId}의 향후 주입을 취소했습니다.`);
    } catch (error) {
      setErrorMsg(error instanceof Error ? error.message : "사건 취소 실패");
    } finally {
      setBusy(false);
    }
  }

  async function changeEventsPage(history: number[]) {
    if (busy || !worldReady) return;
    setBusy(true);
    setErrorMsg(null);
    try {
      await loadEventsPage(selectedId, history[history.length - 1] ?? 0);
      setEventsCursorHistory(history);
    } catch (error) {
      setErrorMsg(error instanceof Error ? error.message : "이벤트 조회 실패");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="mx-auto max-w-7xl px-4 py-6 sm:px-6 lg:px-8">
      {/* Header */}
      <header className="mb-6 flex flex-wrap items-center justify-between gap-4 border-b border-slate-200 pb-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-900">
            Game Data Lab{" "}
            <span className="text-sm font-medium text-blue-600">M1 · M2 · M3 · M4</span>
          </h1>
          <p className="text-sm text-slate-600">
            합성 수집형 RPG 데이터 생성기 · 로컬 PostgreSQL · 서버 측 키 프록시
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-3">
          <span
            className={`inline-flex items-center gap-1.5 rounded-full px-3 py-1 text-xs font-medium ${
              health?.status === "ok"
                ? "bg-emerald-50 text-emerald-700 ring-1 ring-emerald-200"
                : "bg-rose-50 text-rose-700 ring-1 ring-rose-200"
            }`}
          >
            <span className="h-2 w-2 rounded-full bg-current" />
            {health?.status === "ok" ? "API & DB 정상" : "API 연결 확인 필요"}
          </span>

          <select
            value={selectedId}
            disabled={busy}
            onChange={(e) => {
              setWorldAdmin(null);
              setErrorMsg(null);
              setStatusMsg(null);
              setSelectedId(e.target.value);
            }}
            className="rounded-md border border-slate-300 bg-white px-3 py-1.5 text-sm shadow-xs"
            aria-label="World 선택"
          >
            {worlds.length === 0 ? (
              <option value="">World 없음</option>
            ) : (
              worlds.map((w) => (
                <option key={w.world_id} value={w.world_id}>
                  {w.name} ({w.world_id}, Day {w.next_day_index})
                </option>
              ))
            )}
          </select>

          <button
            type="button"
            onClick={() => setShowCreateForm((v) => !v)}
            className="rounded-md bg-slate-900 px-3.5 py-1.5 text-sm font-medium text-white hover:bg-slate-800"
          >
            {showCreateForm ? "닫기" : "+ 새 World"}
          </button>
        </div>
      </header>

      {/* Banners */}
      {statusMsg && (
        <div className="mb-4 rounded-md border border-emerald-200 bg-emerald-50 px-4 py-2.5 text-sm text-emerald-800">
          {statusMsg}
        </div>
      )}
      {errorMsg && (
        <div className="mb-4 rounded-md border border-rose-200 bg-rose-50 px-4 py-2.5 text-sm text-rose-800">
          {errorMsg}
        </div>
      )}

      {/* Create World Panel */}
      {showCreateForm && (
        <form
          onSubmit={handleCreateWorld}
          className="mb-6 grid gap-4 rounded-xl border border-slate-200 bg-white p-5 shadow-xs sm:grid-cols-4"
        >
          <div>
            <label className="mb-1 block text-xs font-medium text-slate-700">
              World 이름
            </label>
            <input
              type="text"
              required
              value={newName}
              onChange={(e) => setNewName(e.target.value)}
              className="w-full rounded-md border border-slate-300 px-3 py-1.5 text-sm"
            />
          </div>
          <div>
            <label className="mb-1 block text-xs font-medium text-slate-700">
              World ID (선택, 소문자/숫자/_/-)
            </label>
            <input
              type="text"
              placeholder="비우면 자동 생성"
              value={newWorldId}
              onChange={(e) => setNewWorldId(e.target.value)}
              className="w-full rounded-md border border-slate-300 px-3 py-1.5 text-sm"
            />
          </div>
          <div>
            <label className="mb-1 block text-xs font-medium text-slate-700">
              Seed (정수)
            </label>
            <input
              type="number"
              required
              min={-2147483648}
              max={2147483647}
              value={newSeed}
              onChange={(e) => setNewSeed(e.target.value)}
              className="w-full rounded-md border border-slate-300 px-3 py-1.5 text-sm"
            />
          </div>
          <div>
            <label className="mb-1 block text-xs font-medium text-slate-700">
              초기 유저 수 (10~1000)
            </label>
            <input
              type="number"
              min={10}
              max={1000}
              required
              value={newUserCount}
              onChange={(e) => setNewUserCount(e.target.value)}
              className="w-full rounded-md border border-slate-300 px-3 py-1.5 text-sm"
            />
          </div>
          <div className="sm:col-span-4 flex justify-end">
            <button
              type="submit"
              disabled={busy}
              className="rounded-md bg-blue-600 px-4 py-2 text-sm font-medium text-white hover:bg-blue-700 disabled:opacity-50"
            >
              World 생성
            </button>
          </div>
        </form>
      )}

      {!worldReady || !worldAdmin ? (
        <div className="rounded-xl border border-dashed border-slate-300 bg-white p-10 text-center text-sm text-slate-600">
          {selectedId
            ? errorMsg ? "World 상세 조회에 실패했습니다." : "선택한 World를 불러오는 중입니다."
            : "오른쪽 위의 + 새 World 버튼으로 첫 World를 생성하세요."}
        </div>
      ) : (
        <div className="grid gap-6 lg:grid-cols-12">
          {/* Left Column */}
          <div className="space-y-6 lg:col-span-4">
            {/* Day Generator */}
            <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
              <div className="mb-3 flex items-center justify-between">
                <h2 className="text-base font-semibold text-slate-900">
                  가상 하루 생성
                </h2>
                <span className="rounded bg-slate-100 px-2 py-0.5 text-xs font-mono text-slate-700">
                  seed={worldAdmin.seed}
                </span>
              </div>
              <p className="mb-4 text-xs text-slate-600">
                시작 UTC: <span className="font-mono">{worldAdmin.epoch_start_utc}</span>
                <br />
                다음 생성 예정일: <strong>Day {worldAdmin.next_day_index}</strong>
              </p>
              <button
                type="button"
                disabled={busy}
                onClick={() => handleGenerateDays(1)}
                className="w-full rounded-lg bg-blue-600 px-4 py-2.5 text-sm font-semibold text-white shadow-xs hover:bg-blue-700 disabled:opacity-50"
              >
                {busy
                  ? batchProgress
                    ? `생성 중... ${batchProgress}`
                    : "처리 중..."
                  : `Day ${worldAdmin.next_day_index} 하루 생성`}
              </button>

              <div className="mt-3 border-t border-slate-100 pt-3">
                <p className="mb-2 text-[11px] font-medium text-slate-600">
                  여러 날 미리 생성 (1~31일 연속)
                </p>
                <div className="flex items-center gap-2">
                  <input
                    type="number"
                    min={1}
                    max={31}
                    disabled={busy}
                    value={batchDays}
                    onChange={(e) => setBatchDays(e.target.value)}
                    aria-label="연속 생성 일수"
                    className="w-16 rounded-md border border-slate-300 px-2 py-1.5 text-xs font-mono"
                  />
                  <button
                    type="button"
                    disabled={busy}
                    onClick={() => handleGenerateDays(Number(batchDays))}
                    className="flex-1 rounded-md border border-blue-200 bg-blue-50 px-3 py-1.5 text-xs font-semibold text-blue-700 hover:bg-blue-100 disabled:opacity-50"
                  >
                    {batchDays || "10"}일 연속 생성
                  </button>
                  <button
                    type="button"
                    disabled={busy}
                    onClick={() => handleGenerateDays(10)}
                    className="rounded-md border border-slate-300 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-50"
                  >
                    +10일
                  </button>
                </div>
              </div>
            </section>

            {/* Config Editor */}
            <form
              onSubmit={handleSaveConfig}
              className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs"
            >
              <h2 className="mb-1 text-base font-semibold text-slate-900">
                에디터 설정
              </h2>
              <p className="mb-4 text-xs text-slate-500">
                변경 사항은 다음에 생성하는 날부터 적용됩니다.
              </p>

              <div className="space-y-3 text-sm">
                <div className="grid grid-cols-2 gap-3">
                  <label className="block">
                    <span className="text-xs font-medium text-slate-700">
                      유저 수 (10~1000)
                    </span>
                    <input
                      type="number"
                      min={10}
                      max={1000}
                      value={configDraft.user_count}
                      onChange={(e) =>
                        setConfigDraft({
                          ...configDraft,
                          user_count: Number(e.target.value),
                        })
                      }
                      className="mt-1 w-full rounded-md border border-slate-300 px-3 py-1.5"
                    />
                  </label>
                  <label className="block">
                    <span className="text-xs font-medium text-slate-700">
                      일일 접속률 (0~1)
                    </span>
                    <input
                      type="number"
                      step="0.05"
                      min={0}
                      max={1}
                      value={configDraft.daily_login_rate}
                      onChange={(e) =>
                        setConfigDraft({
                          ...configDraft,
                          daily_login_rate: Number(e.target.value),
                        })
                      }
                      className="mt-1 w-full rounded-md border border-slate-300 px-3 py-1.5"
                    />
                  </label>
                </div>

                <div className="grid grid-cols-2 gap-3">
                  <label className="block">
                    <span className="text-xs font-medium text-slate-700">
                      퀘스트 보상 골드
                    </span>
                    <input
                      type="number"
                      min={0}
                      value={configDraft.quest_reward_gold}
                      onChange={(e) =>
                        setConfigDraft({
                          ...configDraft,
                          quest_reward_gold: Number(e.target.value),
                        })
                      }
                      className="mt-1 w-full rounded-md border border-slate-300 px-3 py-1.5"
                    />
                  </label>
                  <label className="block">
                    <span className="text-xs font-medium text-slate-700">
                      상점 가격 골드
                    </span>
                    <input
                      type="number"
                      min={1}
                      value={configDraft.shop_price_gold}
                      onChange={(e) =>
                        setConfigDraft({
                          ...configDraft,
                          shop_price_gold: Number(e.target.value),
                        })
                      }
                      className="mt-1 w-full rounded-md border border-slate-300 px-3 py-1.5"
                    />
                  </label>
                </div>

                <div className="grid grid-cols-2 gap-3">
                  <label className="block">
                    <span className="text-xs font-medium text-slate-700">
                      상점 구매 확률
                    </span>
                    <input
                      type="number"
                      step="0.05"
                      min={0}
                      max={1}
                      value={configDraft.purchase_probability}
                      onChange={(e) =>
                        setConfigDraft({
                          ...configDraft,
                          purchase_probability: Number(e.target.value),
                        })
                      }
                      className="mt-1 w-full rounded-md border border-slate-300 px-3 py-1.5"
                    />
                  </label>
                  <label className="block">
                    <span className="text-xs font-medium text-slate-700">
                      게임 버전 (변경 시 패치 생성)
                    </span>
                    <input
                      type="text"
                      value={configDraft.game_version}
                      onChange={(e) =>
                        setConfigDraft({
                          ...configDraft,
                          game_version: e.target.value,
                        })
                      }
                      className="mt-1 w-full rounded-md border border-slate-300 px-3 py-1.5"
                    />
                  </label>
                </div>

                <div className="grid grid-cols-3 gap-2">
                  <label className="block">
                    <span className="text-[11px] font-medium text-slate-700">
                      가챠 확률
                    </span>
                    <input
                      type="number"
                      step="0.05"
                      min={0}
                      max={1}
                      value={configDraft.gacha_pull_probability}
                      onChange={(e) =>
                        setConfigDraft({
                          ...configDraft,
                          gacha_pull_probability: Number(e.target.value),
                        })
                      }
                      className="mt-1 w-full rounded-md border border-slate-300 px-2 py-1.5 text-xs"
                    />
                  </label>
                  <label className="block">
                    <span className="text-[11px] font-medium text-slate-700">
                      결제 확률
                    </span>
                    <input
                      type="number"
                      step="0.02"
                      min={0}
                      max={1}
                      value={configDraft.iap_purchase_probability}
                      onChange={(e) =>
                        setConfigDraft({
                          ...configDraft,
                          iap_purchase_probability: Number(e.target.value),
                        })
                      }
                      className="mt-1 w-full rounded-md border border-slate-300 px-2 py-1.5 text-xs"
                    />
                  </label>
                  <label className="block">
                    <span className="text-[11px] font-medium text-slate-700">
                      기본 환불률
                    </span>
                    <input
                      type="number"
                      step="0.01"
                      min={0}
                      max={1}
                      value={configDraft.base_refund_rate}
                      onChange={(e) =>
                        setConfigDraft({
                          ...configDraft,
                          base_refund_rate: Number(e.target.value),
                        })
                      }
                      className="mt-1 w-full rounded-md border border-slate-300 px-2 py-1.5 text-xs"
                    />
                  </label>
                </div>

                <div className="rounded-md bg-slate-50 p-3 space-y-1.5">
                  <p className="mb-1 text-xs font-semibold text-slate-700">
                    생성 영역 토글 (M1~M4 전체 활성)
                  </p>
                  {M2_DOMAIN_CHECKBOXES.map(({ key, label }) => (
                    <label
                      key={key}
                      className="flex items-center gap-2 text-xs text-slate-800"
                    >
                      <input
                        type="checkbox"
                        checked={configDraft.domains[key]}
                        onChange={(e) =>
                          setConfigDraft({
                            ...configDraft,
                            domains: {
                              ...configDraft.domains,
                              [key]: e.target.checked,
                            },
                          })
                        }
                      />
                      {label}
                    </label>
                  ))}
                </div>
              </div>

              <button
                type="submit"
                disabled={busy}
                className="mt-4 w-full rounded-md border border-slate-300 bg-slate-900 px-4 py-2 text-sm font-medium text-white hover:bg-slate-800 disabled:opacity-50"
              >
                설정 저장
              </button>
            </form>

            {/* Incident Injector */}
            <section className="rounded-xl border border-amber-200 bg-white p-5 shadow-xs">
              <div className="mb-3 flex items-center justify-between">
                <h2 className="text-base font-semibold text-slate-900">
                  사건 주입 (관리 전용)
                </h2>
                <span className="rounded bg-amber-50 px-2 py-0.5 text-xs font-medium text-amber-800">
                  읽기 API 비공개
                </span>
              </div>

              <form onSubmit={handleAddIncident} className="space-y-3 text-sm">
                <label className="block">
                  <span className="text-xs font-medium text-slate-700">
                    사건 유형 (M1~M4 전체 13종)
                  </span>
                  <select
                    value={incType}
                    onChange={(e) => {
                      const next = e.target.value as IncidentType;
                      setIncType(next);
                      if (next === "activity_drop")
                        setIncParamsText('{"factor": 0.3}');
                      if (next === "reward_duplicate")
                        setIncParamsText('{"rate": 0.6, "extra_grants": 1}');
                      if (next === "farming")
                        setIncParamsText('{"user_ratio": 0.15, "extra_rewards": 8}');
                      if (next === "refund_spike")
                        setIncParamsText('{"refund_rate": 0.55}');
                      if (next === "gacha_rate_mismatch")
                        setIncParamsText('{"legendary_multiplier": 0.1}');
                      if (next === "canon_conflict")
                        setIncParamsText('{"canon_version_id": "CV-001", "subject": "CHR-001", "predicate": "belongs_to_faction", "object": "FAC-002", "valid_from": 120, "valid_to": 210}');
                      if (next === "timeline_error")
                        setIncParamsText('{"subject": "CHR-003", "valid_from": 340, "valid_to": 210}');
                      if (next === "missing_source")
                        setIncParamsText('{"subject": "ITM-001", "predicate": "forged_by", "object": "FAC-003"}');
                      if (next === "api_5xx")
                        setIncParamsText('{"route": "/api/v1/gacha/pull", "count": 16}');
                      if (next === "timeout")
                        setIncParamsText('{"route": "/api/v1/shop/buy", "count": 14}');
                      if (next === "duplicate_request")
                        setIncParamsText('{"route": "/api/v1/quests/claim", "groups": 8}');
                      if (next === "regression_after_patch")
                        setIncParamsText('{"route": "/api/v1/gacha/pull", "count": 18}');
                      if (next === "flaky_test")
                        setIncParamsText('{"test_case_id": "TC-005"}');
                    }}
                    className="mt-1 w-full rounded-md border border-slate-300 bg-white px-3 py-1.5"
                  >
                    <option value="activity_drop">activity_drop (접속 급감)</option>
                    <option value="reward_duplicate">reward_duplicate (보상 중복 지급)</option>
                    <option value="farming">farming (비정상 반복 파밍)</option>
                    <option value="refund_spike">refund_spike (환불 급증)</option>
                    <option value="gacha_rate_mismatch">gacha_rate_mismatch (가챠 확률 불일치)</option>
                    <option value="canon_conflict">canon_conflict (정사 충돌)</option>
                    <option value="timeline_error">timeline_error (연대기 오류)</option>
                    <option value="missing_source">missing_source (근거 단락 누락)</option>
                    <option value="api_5xx">api_5xx (API 5xx 급증)</option>
                    <option value="timeout">timeout (응답 타임아웃)</option>
                    <option value="duplicate_request">duplicate_request (중복 요청 폭주)</option>
                    <option value="regression_after_patch">regression_after_patch (패치 후 회귀 장애)</option>
                    <option value="flaky_test">flaky_test (불안정 테스트)</option>
                  </select>
                </label>

                <div className="grid grid-cols-2 gap-3">
                  <label className="block">
                    <span className="text-xs font-medium text-slate-700">
                      시작 Day
                    </span>
                    <input
                      type="number"
                      min={0}
                      value={incStartDay}
                      onChange={(e) => setIncStartDay(e.target.value)}
                      className="mt-1 w-full rounded-md border border-slate-300 px-3 py-1.5"
                    />
                  </label>
                  <label className="block">
                    <span className="text-xs font-medium text-slate-700">
                      종료 Day
                    </span>
                    <input
                      type="number"
                      min={0}
                      value={incEndDay}
                      onChange={(e) => setIncEndDay(e.target.value)}
                      className="mt-1 w-full rounded-md border border-slate-300 px-3 py-1.5"
                    />
                  </label>
                </div>

                <label className="block">
                  <span className="text-xs font-medium text-slate-700">
                    파라미터 (JSON)
                  </span>
                  <input
                    type="text"
                    value={incParamsText}
                    onChange={(e) => setIncParamsText(e.target.value)}
                    className="mt-1 w-full rounded-md border border-slate-300 px-3 py-1.5 font-mono text-xs"
                  />
                </label>

                <button
                  type="submit"
                  disabled={busy}
                  className="w-full rounded-md bg-amber-600 px-4 py-2 text-sm font-medium text-white hover:bg-amber-700 disabled:opacity-50"
                >
                  사건 등록
                </button>
              </form>

              {incidents.length > 0 && (
                <ul className="mt-4 space-y-2 border-t border-slate-100 pt-3 text-xs">
                  {incidents.map((inc) => (
                    <li
                      key={inc.incident_id}
                      className="rounded-md bg-slate-50 px-2.5 py-2"
                    >
                      <div className="flex items-center justify-between font-medium text-slate-800">
                        <span>
                          {inc.incident_id} · {inc.type}
                        </span>
                        <span className="font-mono text-slate-500">
                          {inc.cancelled ? "취소됨" : `Day ${inc.start_day}~${inc.end_day}`}
                        </span>
                      </div>
                      <div className="mt-0.5 font-mono text-[11px] text-slate-500">
                        {JSON.stringify(inc.params)}
                      </div>
                      {!inc.cancelled && inc.end_day >= worldAdmin.next_day_index && (
                        <button
                          type="button"
                          disabled={busy}
                          onClick={() => void handleCancelIncident(inc.incident_id)}
                          className="mt-2 text-xs font-medium text-blue-700 disabled:opacity-50"
                        >
                          향후 주입 취소
                        </button>
                      )}
                    </li>
                  ))}
                </ul>
              )}
            </section>
          </div>

          {/* Right Column */}
          <div className="space-y-6 lg:col-span-8">
            {/* Daily Metrics */}
            <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
              <div className="mb-4 flex items-center justify-between">
                <h2 className="text-base font-semibold text-slate-900">
                  일별 지표 (Daily Metrics)
                </h2>
                <span className="text-xs text-slate-500">
                  총 {metrics.length}일 생성됨
                </span>
              </div>

              <MetricsChart metrics={metrics} />

              {metrics.length > 0 && (
                <div className="mt-4 overflow-x-auto">
                  <table className="w-full border-collapse text-left text-xs">
                    <thead>
                      <tr className="border-b border-slate-200 text-slate-500">
                        <th className="py-2 pr-3">Day</th>
                        <th className="py-2 pr-3">DAU</th>
                        <th className="py-2 pr-3">Sessions</th>
                        <th className="py-2 pr-3">Currency Supply</th>
                        <th className="py-2">Currency Sink</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100 font-mono">
                      {metrics.map((m) => (
                        <tr key={m.day_index} className="hover:bg-slate-50">
                          <td className="py-2 pr-3 font-semibold text-slate-800">
                            {m.day_index}
                          </td>
                          <td className="py-2 pr-3">{m.dau}</td>
                          <td className="py-2 pr-3">{m.sessions}</td>
                          <td className="py-2 pr-3 text-emerald-700">
                            +{m.currency_supply.toLocaleString()}
                          </td>
                          <td className="py-2 text-amber-700">
                            -{m.currency_sink.toLocaleString()}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </section>

            {/* M2 Domain Explorer */}
            <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
              <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
                <div>
                  <h2 className="text-base font-semibold text-slate-900">
                    영역별 데이터 미리보기 (M2~M4 읽기 API)
                  </h2>
                  <p className="text-xs text-slate-500">
                    <code className="font-mono">
                      GET /api/v1/worlds/{worldAdmin.world_id}/{domainResource}
                    </code>
                  </p>
                </div>
                <select
                  value={domainResource}
                  onChange={(e) => setDomainResource(e.target.value)}
                  className="rounded-md border border-slate-300 bg-white px-2.5 py-1 text-xs"
                  aria-label="M2 영역 선택"
                >
                  {M2_RESOURCES.map((r) => (
                    <option key={r.id} value={r.id}>
                      {r.label} (/{r.id})
                    </option>
                  ))}
                </select>
              </div>

              {domainRows.length === 0 ? (
                <p className="py-4 text-center text-xs text-slate-500">
                  조회된 레코드가 없습니다. 하루를 생성한 뒤 다시 확인해 보세요.
                </p>
              ) : (
                <div className="max-h-64 overflow-auto rounded border border-slate-100 bg-slate-50 p-2 font-mono text-[11px]">
                  {domainRows.map((row, i) => (
                    <div
                      key={i}
                      className="border-b border-slate-200/70 py-1 last:border-b-0"
                    >
                      {JSON.stringify(row)}
                    </div>
                  ))}
                </div>
              )}
            </section>

            {/* Events Preview */}
            <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
              <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
                <div>
                  <h2 className="text-base font-semibold text-slate-900">
                    이벤트 미리보기 (읽기 API)
                  </h2>
                  <p className="text-xs text-slate-500">
                    <code className="font-mono">after_seq</code> 커서 기반 증분 조회 미리보기
                  </p>
                </div>
                <div className="flex items-center gap-2">
                  <button
                    type="button"
                    disabled={busy || eventsCursorHistory.length <= 1}
                    onClick={() => void changeEventsPage(eventsCursorHistory.slice(0, -1))}
                    className="rounded border border-slate-300 px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-40"
                  >
                    이전
                  </button>
                  <button
                    type="button"
                    disabled={busy || !hasMoreEvents}
                    onClick={() => void changeEventsPage([...eventsCursorHistory, nextAfterSeq])}
                    className="rounded border border-slate-300 px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-40"
                  >
                    다음 (after_seq={nextAfterSeq})
                  </button>
                </div>
              </div>

              {events.length === 0 ? (
                <p className="py-6 text-center text-sm text-slate-500">
                  표시할 이벤트가 없습니다.
                </p>
              ) : (
                <div className="overflow-x-auto">
                  <table className="w-full border-collapse text-left text-xs">
                    <thead>
                      <tr className="border-b border-slate-200 text-slate-500">
                        <th className="py-2 pr-3">seq</th>
                        <th className="py-2 pr-3">event_id</th>
                        <th className="py-2 pr-3">type</th>
                        <th className="py-2 pr-3">tick</th>
                        <th className="py-2 pr-3">user</th>
                        <th className="py-2 pr-3">ver</th>
                        <th className="py-2">payload</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100 font-mono text-[11px]">
                      {events.map((ev) => (
                        <tr key={ev.seq} className="hover:bg-slate-50">
                          <td className="py-2 pr-3 text-slate-500">{ev.seq}</td>
                          <td className="py-2 pr-3 text-slate-800">{ev.event_id}</td>
                          <td className="py-2 pr-3">
                            <span className="rounded bg-blue-50 px-1.5 py-0.5 text-blue-700">
                              {ev.event_type}
                            </span>
                          </td>
                          <td className="py-2 pr-3">{ev.virtual_tick}</td>
                          <td className="py-2 pr-3">{ev.user_id ?? "null"}</td>
                          <td className="py-2 pr-3">{ev.game_version}</td>
                          <td className="py-2 text-slate-600">
                            {JSON.stringify(ev.payload)}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </section>
          </div>
        </div>
      )}
    </div>
  );
}
