"use client";

import type { DailyMetric } from "@/lib/types";

interface Props {
  metrics: DailyMetric[];
}

function buildPolyline(
  values: number[],
  maxVal: number,
  width: number,
  height: number,
  padX: number,
  padY: number,
): string {
  if (values.length === 0) return "";
  const safeMax = Math.max(1, maxVal);
  const innerW = width - padX * 2;
  const innerH = height - padY * 2;
  return values
    .map((v, idx) => {
      const x =
        values.length === 1
          ? padX + innerW / 2
          : padX + (idx / (values.length - 1)) * innerW;
      const y = padY + innerH - (v / safeMax) * innerH;
      return `${x.toFixed(1)},${y.toFixed(1)}`;
    })
    .join(" ");
}

export function MetricsChart({ metrics }: Props) {
  if (metrics.length === 0) {
    return (
      <div className="rounded-lg border border-dashed border-slate-300 bg-slate-50 p-6 text-center text-sm text-slate-500">
        아직 생성된 날이 없습니다. &ldquo;하루 생성&rdquo; 버튼을 눌러 데이터를 만들어 보세요.
      </div>
    );
  }

  const width = 560;
  const height = 180;
  const padX = 36;
  const padY = 20;

  const maxActivity = Math.max(
    1,
    ...metrics.map((m) => Math.max(m.dau, m.sessions)),
  );
  const maxCurrency = Math.max(
    1,
    ...metrics.map((m) => Math.max(m.currency_supply, m.currency_sink)),
  );

  const dauPoints = buildPolyline(
    metrics.map((m) => m.dau),
    maxActivity,
    width,
    height,
    padX,
    padY,
  );
  const sessionsPoints = buildPolyline(
    metrics.map((m) => m.sessions),
    maxActivity,
    width,
    height,
    padX,
    padY,
  );
  const supplyPoints = buildPolyline(
    metrics.map((m) => m.currency_supply),
    maxCurrency,
    width,
    height,
    padX,
    padY,
  );
  const sinkPoints = buildPolyline(
    metrics.map((m) => m.currency_sink),
    maxCurrency,
    width,
    height,
    padX,
    padY,
  );

  return (
    <div className="grid gap-4 md:grid-cols-2">
      <div className="rounded-lg border border-slate-200 bg-white p-3">
        <div className="mb-2 flex items-center justify-between text-xs font-medium text-slate-600">
          <span>접속 지표 (DAU / Sessions)</span>
          <span className="flex gap-3">
            <span className="text-blue-600">● DAU</span>
            <span className="text-indigo-500">● Sessions</span>
          </span>
        </div>
        <svg viewBox={`0 0 ${width} ${height}`} className="h-44 w-full">
          <line
            x1={padX}
            y1={height - padY}
            x2={width - padX}
            y2={height - padY}
            stroke="#cbd5e1"
            strokeWidth="1"
          />
          <text x={4} y={padY + 4} fontSize="10" fill="#64748b">
            {maxActivity}
          </text>
          <text x={4} y={height - padY} fontSize="10" fill="#64748b">
            0
          </text>
          <polyline
            fill="none"
            stroke="#2563eb"
            strokeWidth="2.5"
            points={dauPoints}
          />
          <polyline
            fill="none"
            stroke="#6366f1"
            strokeWidth="2"
            strokeDasharray="4 3"
            points={sessionsPoints}
          />
        </svg>
      </div>

      <div className="rounded-lg border border-slate-200 bg-white p-3">
        <div className="mb-2 flex items-center justify-between text-xs font-medium text-slate-600">
          <span>재화 흐름 (Supply / Sink)</span>
          <span className="flex gap-3">
            <span className="text-emerald-600">● Supply</span>
            <span className="text-amber-600">● Sink</span>
          </span>
        </div>
        <svg viewBox={`0 0 ${width} ${height}`} className="h-44 w-full">
          <line
            x1={padX}
            y1={height - padY}
            x2={width - padX}
            y2={height - padY}
            stroke="#cbd5e1"
            strokeWidth="1"
          />
          <text x={4} y={padY + 4} fontSize="10" fill="#64748b">
            {maxCurrency.toLocaleString()}
          </text>
          <text x={4} y={height - padY} fontSize="10" fill="#64748b">
            0
          </text>
          <polyline
            fill="none"
            stroke="#059669"
            strokeWidth="2.5"
            points={supplyPoints}
          />
          <polyline
            fill="none"
            stroke="#d97706"
            strokeWidth="2"
            points={sinkPoints}
          />
        </svg>
      </div>
    </div>
  );
}
