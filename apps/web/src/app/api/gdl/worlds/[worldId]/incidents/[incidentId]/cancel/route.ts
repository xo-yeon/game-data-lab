import { NextRequest } from "next/server";
import { proxyToApi } from "@/lib/server-api";

export async function POST(
  _req: NextRequest,
  context: { params: Promise<{ worldId: string; incidentId: string }> },
) {
  const { worldId, incidentId } = await context.params;
  return proxyToApi(
    `/worlds/${encodeURIComponent(worldId)}/incidents/${encodeURIComponent(incidentId)}/cancel`,
    { method: "POST", auth: "admin" },
  );
}
