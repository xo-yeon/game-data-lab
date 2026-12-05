import { NextRequest, NextResponse } from "next/server";
import { proxyToApi } from "@/lib/server-api";

const RESOURCE_PATH_MAP: Record<string, string> = {
  items: "items",
  characters: "characters",
  inventories: "inventories",
  "gacha-tables": "gacha-tables",
  quests: "quests",
  "stage-attempts": "stage-attempts",
  products: "products",
  purchases: "purchases",
  "liveops-events": "liveops-events",
  patches: "patches",
  notices: "notices",
  guilds: "guilds",
  tickets: "tickets",
  reviews: "reviews",
  reports: "reports",
  "canon-versions": "canon-versions",
  "lore-documents": "lore/documents",
  "lore-passages": "lore/passages",
  "lore-entities": "lore/entities",
  "lore-relations": "lore/relations",
  builds: "builds",
  "test-cases": "test-cases",
  "test-runs": "test-runs",
  "api-requests": "api-requests",
  logs: "logs",
  traces: "traces",
  "service-incidents": "service-incidents",
  "recovery-actions": "recovery-actions",
};

export async function GET(
  req: NextRequest,
  context: { params: Promise<{ worldId: string; resource: string }> },
) {
  const { worldId, resource } = await context.params;
  const targetPath = RESOURCE_PATH_MAP[resource];
  if (!targetPath) {
    return NextResponse.json(
      { detail: `Unsupported domain resource: ${resource}` },
      { status: 400 },
    );
  }
  const qs = req.nextUrl.searchParams.toString();
  const suffix = qs ? `?${qs}` : "";
  return proxyToApi(
    `/worlds/${encodeURIComponent(worldId)}/${targetPath}${suffix}`,
    { method: "GET", auth: "read" },
  );
}
