/**
 * Cloudflare Worker (Free Plan — Zero Credit Card)
 * Streaming CORS Proxy for Personal Google Drive PS1 Backup (.chd)
 *
 * Security & Compliance:
 *  - NO private Google Drive FILE_ID hardcoded in source code; configured exclusively via Worker env var `GDRIVE_FILE_ID`.
 *  - Restricts browser CORS access strictly to `ALLOWED_ORIGINS` (defaults to the project's GitHub Pages + localhost).
 *  - Streams binary bytes directly via Web Streams (zero full-file buffering in RAM; respects Free Plan 128 MiB RAM & 10 ms CPU limits).
 *  - Automatically resolves Google Drive >25 MB virus-scan confirmation forms (hidden `uuid`/`confirm` inputs + cookies).
 *  - Sends `Cache-Control: private, no-store` and `X-Robots-Tag: noindex, nofollow`.
 *
 * MIT License — Crash Bandicoot 3 PSX Reverse Engineering Project
 */

const DEFAULT_ALLOWED_ORIGINS = [
  "https://wagnerxoliveira.github.io",
  "http://127.0.0.1:8765",
  "http://localhost:8765",
];

const DEFAULT_FILENAME = "Crash3_Warped_USA.chd";

function parseAllowedOrigins(env) {
  const raw = (env && env.ALLOWED_ORIGINS) ? String(env.ALLOWED_ORIGINS) : "";
  if (!raw.trim()) return DEFAULT_ALLOWED_ORIGINS;
  return raw
    .split(",")
    .map((s) => s.trim().replace(/\/+$/, ""))
    .filter(Boolean);
}

function resolveCorsOrigin(request, allowedOrigins) {
  const origin = request.headers.get("Origin");
  if (!origin) return { origin: null, allowed: true };
  const normalized = origin.trim().replace(/\/+$/, "");
  const allowed = allowedOrigins.includes(normalized);
  return { origin: normalized, allowed };
}

function buildCorsHeaders(origin) {
  const headers = new Headers();
  if (origin) {
    headers.set("Access-Control-Allow-Origin", origin);
    headers.set("Vary", "Origin");
  }
  headers.set("Access-Control-Allow-Methods", "GET, HEAD, OPTIONS");
  headers.set("Access-Control-Allow-Headers", "Range, If-Range, Content-Type, Accept");
  headers.set("Access-Control-Expose-Headers", "Content-Length, Content-Range, Accept-Ranges, ETag");
  headers.set("Access-Control-Max-Age", "86400");
  headers.set("Cross-Origin-Resource-Policy", "cross-origin");
  return headers;
}

function jsonResponse(payload, status = 200, corsOrigin = null) {
  const headers = buildCorsHeaders(corsOrigin);
  headers.set("Content-Type", "application/json; charset=utf-8");
  headers.set("Cache-Control", "private, no-store");
  headers.set("X-Robots-Tag", "noindex, nofollow");
  return new Response(JSON.stringify(payload, null, 2), { status, headers });
}

function extractCookies(headers) {
  let setCookies = [];
  if (typeof headers.getSetCookie === "function") {
    setCookies = headers.getSetCookie();
  } else {
    const single = headers.get("set-cookie");
    if (single) setCookies = [single];
  }
  const pairs = [];
  for (const raw of setCookies) {
    const first = String(raw || "").split(";")[0].trim();
    if (first && first.includes("=")) {
      pairs.push(first);
    }
  }
  return pairs.join("; ");
}

function decodeHtmlEntities(str) {
  return String(str || "")
    .replace(/&amp;/g, "&")
    .replace(/&quot;/g, '"')
    .replace(/&#39;/g, "'")
    .replace(/&lt;/g, "<")
    .replace(/&gt;/g, ">");
}

function extractDriveConfirmUrl(html, fileId) {
  const text = String(html || "");

  // Strategy 1: Parse <form id="download-form" action="..."> and all hidden inputs
  const formMatch =
    text.match(/<form[^>]*id=["']download-form["'][^>]*action=["']([^"']+)["'][^>]*>([\s\S]*?)<\/form>/i) ||
    text.match(/<form[^>]*action=["']([^"']*drive\.usercontent\.google\.com\/download[^"']*)["'][^>]*>([\s\S]*?)<\/form>/i);

  if (formMatch) {
    const actionUrl = decodeHtmlEntities(formMatch[1]);
    const formBody = formMatch[2];
    let target;
    try {
      target = new URL(actionUrl, "https://drive.usercontent.google.com");
    } catch {
      target = new URL("https://drive.usercontent.google.com/download");
    }

    const inputRegex = /<input\b[^>]*>/gi;
    let m;
    while ((m = inputRegex.exec(formBody)) !== null) {
      const tag = m[0];
      const nameMatch = tag.match(/\bname=["']([^"']+)["']/i);
      const valMatch = tag.match(/\bvalue=["']([^"']*)["']/i);
      if (nameMatch) {
        target.searchParams.set(
          decodeHtmlEntities(nameMatch[1]),
          valMatch ? decodeHtmlEntities(valMatch[1]) : ""
        );
      }
    }
    if (!target.searchParams.has("id")) target.searchParams.set("id", fileId);
    if (!target.searchParams.has("export")) target.searchParams.set("export", "download");
    if (!target.searchParams.has("confirm")) target.searchParams.set("confirm", "t");
    return target.toString();
  }

  // Strategy 2: Extract uuid / confirm parameters directly from page HTML
  const uuidMatch = text.match(/name=["']uuid["'][^>]*value=["']([^"']+)["']/i) || text.match(/[?&]uuid=([0-9A-Za-z_-]+)/i);
  const confirmMatch = text.match(/name=["']confirm["'][^>]*value=["']([^"']+)["']/i) || text.match(/[?&]confirm=([0-9A-Za-z_-]+)/i);
  if (uuidMatch || confirmMatch) {
    const target = new URL("https://drive.usercontent.google.com/download");
    target.searchParams.set("id", fileId);
    target.searchParams.set("export", "download");
    target.searchParams.set("confirm", confirmMatch ? decodeHtmlEntities(confirmMatch[1]) : "t");
    if (uuidMatch) target.searchParams.set("uuid", decodeHtmlEntities(uuidMatch[1]));
    return target.toString();
  }

  // Strategy 3: Direct download href fallback
  const hrefMatch = text.match(/href=["'](https?:\/\/drive\.usercontent\.google\.com\/download\?[^"']+|\/uc\?export=download[^"']+)["']/i);
  if (hrefMatch) {
    const rawHref = decodeHtmlEntities(hrefMatch[1]);
    return new URL(rawHref, "https://drive.google.com").toString();
  }

  return null;
}

async function fetchGoogleDriveBinary(fileId, rangeHeader) {
  const initialUrl = `https://drive.usercontent.google.com/download?id=${encodeURIComponent(fileId)}&export=download&confirm=t`;
  const reqHeaders = new Headers({
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
    "Accept": "*/*",
  });
  if (rangeHeader) {
    reqHeaders.set("Range", rangeHeader);
  }

  let upstream = await fetch(initialUrl, {
    method: "GET",
    headers: reqHeaders,
    redirect: "follow",
  });

  const ct1 = (upstream.headers.get("content-type") || "").toLowerCase();
  if (ct1.includes("text/html")) {
    const html1 = await upstream.text();
    const cookies = extractCookies(upstream.headers);
    const confirmUrl = extractDriveConfirmUrl(html1, fileId);
    if (!confirmUrl) {
      return {
        ok: false,
        status: 502,
        error: "Google Drive returned HTML instead of binary content. Verify sharing is set to 'Anyone with the link -> Viewer' and download quota is available.",
      };
    }

    const confirmHeaders = new Headers(reqHeaders);
    if (cookies) confirmHeaders.set("Cookie", cookies);

    upstream = await fetch(confirmUrl, {
      method: "GET",
      headers: confirmHeaders,
      redirect: "follow",
    });

    const ct2 = (upstream.headers.get("content-type") || "").toLowerCase();
    if (ct2.includes("text/html")) {
      await upstream.text().catch(() => "");
      return {
        ok: false,
        status: 502,
        error: "Google Drive returned HTML even after automatic virus-scan confirmation (likely temporary download quota or restricted permissions).",
      };
    }
  }

  if (!upstream.ok && upstream.status !== 206) {
    await upstream.body?.cancel?.().catch(() => {});
    return {
      ok: false,
      status: upstream.status,
      error: `Upstream Google Drive HTTP ${upstream.status}`,
    };
  }

  return { ok: true, response: upstream };
}

export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    const allowedOrigins = parseAllowedOrigins(env);
    const { origin, allowed } = resolveCorsOrigin(request, allowedOrigins);

    if (request.method === "OPTIONS") {
      if (!allowed) {
        return new Response("CORS origin not allowed", { status: 403 });
      }
      return new Response(null, {
        status: 204,
        headers: buildCorsHeaders(origin),
      });
    }

    if (!allowed) {
      return jsonResponse(
        { ok: false, error: "Origin not permitted by ALLOWED_ORIGINS policy." },
        403,
        null
      );
    }

    const fileId = (env && env.GDRIVE_FILE_ID) ? String(env.GDRIVE_FILE_ID).trim() : "";
    const filename = (env && env.ROM_FILENAME) ? String(env.ROM_FILENAME).trim() : DEFAULT_FILENAME;

    if (url.pathname === "/health" || url.pathname === "/status") {
      return jsonResponse(
        {
          ok: true,
          service: "crash3-drive-proxy",
          configured: Boolean(fileId),
          filename,
        },
        200,
        origin
      );
    }

    if (request.method !== "GET" && request.method !== "HEAD") {
      return jsonResponse({ ok: false, error: "Method not allowed. Use GET, HEAD, or OPTIONS." }, 405, origin);
    }

    if (!fileId) {
      return jsonResponse(
        {
          ok: false,
          error: "Worker not configured yet: add GDRIVE_FILE_ID in Cloudflare Worker Settings -> Variables and Secrets.",
        },
        503,
        origin
      );
    }

    // For HEAD requests, probe bytes=0-0 from Google Drive so we obtain exact total size via Content-Range
    // without downloading the entire file.
    if (request.method === "HEAD") {
      const probe = await fetchGoogleDriveBinary(fileId, "bytes=0-0");
      if (!probe.ok) {
        return jsonResponse({ ok: false, error: probe.error }, probe.status, origin);
      }
      const upstream = probe.response;
      await upstream.body?.cancel?.().catch(() => {});

      const outHeaders = buildCorsHeaders(origin);
      outHeaders.set("Content-Type", "application/octet-stream");
      outHeaders.set("Content-Disposition", `inline; filename="${filename}"`);
      outHeaders.set("Accept-Ranges", "bytes");
      outHeaders.set("Cache-Control", "private, no-store");
      outHeaders.set("X-Robots-Tag", "noindex, nofollow");

      const contentRange = upstream.headers.get("content-range");
      const totalMatch = contentRange && contentRange.match(/\/(\d+)$/);
      if (totalMatch) {
        outHeaders.set("Content-Length", totalMatch[1]);
      } else {
        const len = upstream.headers.get("content-length");
        if (len) outHeaders.set("Content-Length", len);
      }
      const etag = upstream.headers.get("etag");
      if (etag) outHeaders.set("ETag", etag);

      return new Response(null, { status: 200, headers: outHeaders });
    }

    // Streaming GET (supports full download and HTTP Range partial requests)
    const rangeHeader = request.headers.get("Range");
    const result = await fetchGoogleDriveBinary(fileId, rangeHeader);
    if (!result.ok) {
      return jsonResponse({ ok: false, error: result.error }, result.status, origin);
    }

    const upstream = result.response;
    const outHeaders = buildCorsHeaders(origin);
    outHeaders.set("Content-Type", "application/octet-stream");
    outHeaders.set("Content-Disposition", `inline; filename="${filename}"`);
    outHeaders.set("Accept-Ranges", "bytes");
    outHeaders.set("Cache-Control", "private, no-store");
    outHeaders.set("X-Robots-Tag", "noindex, nofollow");

    for (const h of ["content-length", "content-range", "etag", "last-modified"]) {
      const val = upstream.headers.get(h);
      if (val) outHeaders.set(h, val);
    }

    return new Response(upstream.body, {
      status: upstream.status,
      headers: outHeaders,
    });
  },
};
