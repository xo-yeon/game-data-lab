import { NextRequest } from "next/server";
import { proxyToApi } from "@/lib/server-api";

export async function GET() {
  return proxyToApi("/worlds", { method: "GET", auth: "read" });
}

export async function POST(req: NextRequest) {
  const body = await req.json();
  return proxyToApi("/worlds", { method: "POST", auth: "admin", body });
}
