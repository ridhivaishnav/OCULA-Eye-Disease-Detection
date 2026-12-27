// Gateway between the OCULA web app on Vercel and its Cloudflare D1 database.
//
// There is no shared password. Every request must carry the short-lived OIDC token that
// Vercel signs for one specific project and environment, set by the variables:
//   VERCEL_TEAM     team slug, e.g. "my-team"
//   VERCEL_PROJECT  project name, e.g. "ocula-eye-screening"

const KEY_CACHE_MS = 60 * 60 * 1000;
let keyCache = { issuer: "", expires: 0, keys: [] };

const json = (body, status = 200) => Response.json(body, { status, headers: { "Cache-Control": "no-store" } });

function decodeBase64Url(text) {
  const binary = atob(text.replace(/-/g, "+").replace(/_/g, "/"));
  return Uint8Array.from(binary, (c) => c.charCodeAt(0));
}

const decodeJson = (part) => JSON.parse(new TextDecoder().decode(decodeBase64Url(part)));

async function signingKeys(issuer) {
  if (keyCache.issuer !== issuer || keyCache.expires < Date.now()) {
    const response = await fetch(`${issuer}/.well-known/jwks`);
    if (!response.ok) throw new Error("Could not load Vercel signing keys");
    keyCache = { issuer, expires: Date.now() + KEY_CACHE_MS, keys: (await response.json()).keys };
  }
  return keyCache.keys;
}

async function isTrustedApp(request, env) {
  const [scheme, token] = (request.headers.get("Authorization") || "").split(" ");
  const parts = (token || "").split(".");
  if (scheme !== "Bearer" || parts.length !== 3) return false;

  try {
    const header = decodeJson(parts[0]);
    const claims = decodeJson(parts[1]);
    const issuer = `https://oidc.vercel.com/${env.VERCEL_TEAM}`;
    const now = Date.now() / 1000;
    if (
      header.alg !== "RS256" ||
      claims.iss !== issuer ||
      claims.aud !== `https://vercel.com/${env.VERCEL_TEAM}` ||
      claims.sub !== `owner:${env.VERCEL_TEAM}:project:${env.VERCEL_PROJECT}:environment:production` ||
      !(claims.exp > now) ||
      (claims.nbf && claims.nbf > now + 60)
    ) {
      return false;
    }
    const jwk = (await signingKeys(issuer)).find((key) => key.kid === header.kid);
    if (!jwk) return false;
    const algorithm = { name: "RSASSA-PKCS1-v1_5", hash: "SHA-256" };
    const key = await crypto.subtle.importKey("jwk", jwk, algorithm, false, ["verify"]);
    const signed = new TextEncoder().encode(`${parts[0]}.${parts[1]}`);
    return await crypto.subtle.verify(algorithm, key, decodeBase64Url(parts[2]), signed);
  } catch (error) {
    console.error("Token check failed:", error.message);
    return false;
  }
}

export default {
  // POST { statements: [{ sql, params }] } runs all statements in one transaction
  async fetch(request, env) {
    if (request.method !== "POST" || new URL(request.url).pathname !== "/query") {
      return json({ error: "Not found" }, 404);
    }
    if (!(await isTrustedApp(request, env))) return json({ error: "Unauthorized" }, 401);

    try {
      const { statements } = await request.json();
      const results = await env.DB.batch(statements.map(({ sql, params }) => env.DB.prepare(sql).bind(...params)));
      return json({
        results: results.map((r) => ({
          rows: r.results || [],
          last_id: r.meta.last_row_id || 0,
          changes: r.meta.changes || 0,
        })),
      });
    } catch (error) {
      console.error("Query failed:", error.message);
      return json({ error: "Query failed" }, 500);
    }
  },
};
