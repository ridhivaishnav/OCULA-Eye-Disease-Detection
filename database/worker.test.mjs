// Run: node --test database/worker.test.mjs
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";

const source = readFileSync(new URL("./worker.js", import.meta.url));
const worker = (await import(`data:text/javascript;base64,${source.toString("base64")}`)).default;

const algorithm = { name: "RSASSA-PKCS1-v1_5", hash: "SHA-256", modulusLength: 2048, publicExponent: new Uint8Array([1, 0, 1]) };
const real = await crypto.subtle.generateKey(algorithm, true, ["sign", "verify"]);
const attacker = await crypto.subtle.generateKey(algorithm, true, ["sign", "verify"]);
const jwk = { ...(await crypto.subtle.exportKey("jwk", real.publicKey)), kid: "k1" };
globalThis.fetch = async (url) => {
  assert.equal(url, "https://oidc.vercel.com/team/.well-known/jwks");
  return Response.json({ keys: [jwk] });
};

const env = {
  VERCEL_TEAM: "team",
  VERCEL_PROJECT: "ocula",
  DB: {
    prepare: (sql) => ({ bind: (...params) => ({ sql, params }) }),
    batch: async (all) => all.map((s) => ({ results: [s], meta: { last_row_id: 7, changes: 1 } })),
  },
};
const now = Math.floor(Date.now() / 1000);
const valid = {
  iss: "https://oidc.vercel.com/team",
  aud: "https://vercel.com/team",
  sub: "owner:team:project:ocula:environment:production",
  exp: now + 600,
};
const b64 = (value) => Buffer.from(value).toString("base64url");

async function call({ claims = valid, header = { alg: "RS256", kid: "k1" }, keys = real, token } = {}) {
  const body = `${b64(JSON.stringify(header))}.${b64(JSON.stringify(claims))}`;
  const signature = await crypto.subtle.sign(algorithm.name, keys.privateKey, new TextEncoder().encode(body));
  return worker.fetch(new Request("https://db.example/query", {
    method: "POST",
    headers: { Authorization: `Bearer ${token ?? `${body}.${b64(new Uint8Array(signature))}`}` },
    body: JSON.stringify({ statements: [{ sql: "SELECT ?", params: [1] }] }),
  }), env);
}

test("accepts the production app", async () => {
  const response = await call();
  assert.equal(response.status, 200);
  assert.deepEqual(await response.json(), {
    results: [{ rows: [{ sql: "SELECT ?", params: [1] }], last_id: 7, changes: 1 }],
  });
});

for (const [name, options] of Object.entries({
  "a missing token": { token: "" },
  "a malformed token": { token: "a.b.c" },
  "another signer": { keys: attacker },
  "an unsigned token": { header: { alg: "none", kid: "k1" } },
  "an unknown key": { header: { alg: "RS256", kid: "k2" } },
  "an expired token": { claims: { ...valid, exp: now - 1 } },
  "a token without expiry": { claims: { ...valid, exp: undefined } },
  "another project": { claims: { ...valid, sub: "owner:team:project:other:environment:production" } },
  "a preview deployment": { claims: { ...valid, sub: "owner:team:project:ocula:environment:preview" } },
  "another audience": { claims: { ...valid, aud: "https://example.com" } },
  "another issuer": { claims: { ...valid, iss: "https://oidc.vercel.com/evil" } },
})) {
  test(`rejects ${name}`, async () => assert.equal((await call(options)).status, 401));
}

test("other paths do not exist", async () => {
  assert.equal((await worker.fetch(new Request("https://db.example/"), env)).status, 404);
});
