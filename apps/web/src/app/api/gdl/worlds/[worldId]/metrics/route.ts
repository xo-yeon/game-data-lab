import { NextRequest } from "next/server";
import { proxyToApi } from "@/lib/server-api";

export async function GET(
  req: NextRequest,
  context: { params: Promise<{ worldId: string }> },
) {
  const { worldId } = await context.params;
  const qs = req.nextUrl.searchParams.toString();
  const suffix = qs ? `?${qs}` : "";
  return proxyToApi(
    `/worlds/${encodeURIComponent(worldId)}/metrics/daily${suffix}`,
    { method: "GET", auth: "read" },
  );
}
