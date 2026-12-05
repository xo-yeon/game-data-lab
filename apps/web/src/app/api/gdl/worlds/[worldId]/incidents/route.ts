import { NextRequest } from "next/server";
import { proxyToApi } from "@/lib/server-api";

export async function GET(
  _req: NextRequest,
  context: { params: Promise<{ worldId: string }> },
) {
  const { worldId } = await context.params;
  return proxyToApi(`/worlds/${encodeURIComponent(worldId)}/incidents`, {
    method: "GET",
    auth: "admin",
  });
}

export async function POST(
  req: NextRequest,
  context: { params: Promise<{ worldId: string }> },
) {
  const { worldId } = await context.params;
  const body = await req.json();
  return proxyToApi(`/worlds/${encodeURIComponent(worldId)}/incidents`, {
    method: "POST",
    auth: "admin",
    body,
  });
}
