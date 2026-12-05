import { NextRequest } from "next/server";
import { proxyToApi } from "@/lib/server-api";

export async function PATCH(
  req: NextRequest,
  context: { params: Promise<{ worldId: string }> },
) {
  const { worldId } = await context.params;
  const body = await req.json();
  return proxyToApi(`/worlds/${encodeURIComponent(worldId)}/config`, {
    method: "PATCH",
    auth: "admin",
    body,
  });
}
