import { proxyToApi } from "@/lib/server-api";

export async function GET() {
  return proxyToApi("/health", { method: "GET", auth: "none" });
}
