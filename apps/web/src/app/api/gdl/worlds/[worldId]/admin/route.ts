import { NextRequest } from "next/server";
import { proxyToApi } from "@/lib/server-api";

export async function GET(
  _req: NextRequest,
  context: { params: Promise<{ worldId: string }> },
) {
  const { worldId } = await context.params;
  return proxyToApi(`/worlds/${encodeURIComponent(worldId)}/admin`, {
    method: "GET",
    auth: "admin",
  });
}
