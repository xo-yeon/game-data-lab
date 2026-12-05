import fs from "node:fs";
import path from "node:path";
import { NextResponse } from "next/server";

type AuthMode = "none" | "read" | "admin";

let cachedRootEnv: Record<string, string> | null = null;

function loadRootEnvFallback(): Record<string, string> {
  if (cachedRootEnv !== null) {
    return cachedRootEnv;
  }
  const parsed: Record<string, string> = {};
  const candidate = path.resolve(process.cwd(), "../../.env");
  if (fs.existsSync(candidate)) {
    const content = fs.readFileSync(candidate, "utf-8");
    for (const rawLine of content.split(/\r?\n/)) {
      const line = rawLine.trim();
      if (!line || line.startsWith("#")) continue;
      const eq = line.indexOf("=");
      if (eq <= 0) continue;
      const key = line.slice(0, eq).trim();
      const val = line.slice(eq + 1).trim();
      parsed[key] = val;
    }
  }
  cachedRootEnv = parsed;
  return parsed;
}

function getServerEnv(name: string): string {
  const direct = process.env[name];
  if (direct && direct.trim()) {
    return direct.trim();
  }
  const fallback = loadRootEnvFallback()[name];
  return fallback ? fallback.trim() : "";
}

export async function proxyToApi(
  apiPath: string,
  options: {
    method?: "GET" | "POST" | "PATCH";
    auth: AuthMode;
    body?: unknown;
  },
): Promise<NextResponse> {
  const baseUrl = getServerEnv("GDL_API_BASE_URL") || "http://127.0.0.1:8000";
  const headers: Record<string, string> = {
    Accept: "application/json",
  };

  if (options.auth === "admin") {
    const adminKey = getServerEnv("GDL_ADMIN_KEY");
    if (!adminKey) {
      return NextResponse.json(
        { detail: "Server GDL_ADMIN_KEY is not configured" },
        { status: 503 },
      );
    }
    headers.Authorization = `Bearer ${adminKey}`;
  } else if (options.auth === "read") {
    const readKey = getServerEnv("GDL_READ_KEY");
    if (!readKey) {
      return NextResponse.json(
        { detail: "Server GDL_READ_KEY is not configured" },
        { status: 503 },
      );
    }
    headers.Authorization = `Bearer ${readKey}`;
  }

  let bodyStr: string | undefined;
  if (options.body !== undefined) {
    headers["Content-Type"] = "application/json";
    bodyStr = JSON.stringify(options.body);
  }

  try {
    const upstream = await fetch(`${baseUrl}/api/v1${apiPath}`, {
      method: options.method ?? "GET",
      headers,
      body: bodyStr,
      cache: "no-store",
    });
    if (upstream.status === 204) {
      return new NextResponse(null, { status: 204 });
    }
    const text = await upstream.text();
    let parsed: unknown;
    try {
      parsed = text ? JSON.parse(text) : {};
    } catch {
      parsed = { detail: text };
    }
    return NextResponse.json(parsed, { status: upstream.status });
  } catch (err) {
    const message =
      err instanceof Error ? err.message : "Failed to reach backend API";
    return NextResponse.json(
      { detail: `API connection failed: ${message}` },
      { status: 502 },
    );
  }
}
