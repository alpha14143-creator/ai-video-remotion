// 測試用：真的點數服務（記憶體資料庫）＋測試簽發的登入憑證
import { makeDb } from "../../points/test/d1shim.js";
import points from "../../points/src/index.js";
import * as core from "../../points/src/core.js";

const enc = (x) => Buffer.from(typeof x === "string" ? x : JSON.stringify(x)).toString("base64url");
export async function setup() {
  const { publicKey, privateKey } = await crypto.subtle.generateKey(
    { name: "RSASSA-PKCS1-v1_5", modulusLength: 2048, publicExponent: new Uint8Array([1, 0, 1]), hash: "SHA-256" }, true, ["sign", "verify"]);
  const jwk = { ...(await crypto.subtle.exportKey("jwk", publicKey)), kid: "t" };
  globalThis.fetch = async (u) => { if (String(u).includes("/cdn-cgi/access/certs")) return Response.json({ keys: [jwk] }); throw new Error("no network"); };
  const head = `${enc({ alg: "RS256", kid: "t" })}.${enc({ aud: "aud", email: "owner@example.com", exp: Date.now() / 1000 + 3600 })}`;
  const token = `${head}.${Buffer.from(await crypto.subtle.sign("RSASSA-PKCS1-v1_5", privateKey, Buffer.from(head))).toString("base64url")}`;
  const DB = makeDb();
  const ctx = { waitUntil: (p) => p };
  const penv = { DB, ADMIN_KEY: "secret", PUBLIC_BASE: "https://p.example" };
  const env = {
    TEAM_DOMAIN: "t.example", POLICY_AUD: "aud", ALLOWED_EMAILS: "owner@example.com", POINTS_ADMIN_KEY: "secret",
    BUCKET: { get: async () => null }, POINTS: { fetch: (r) => points.fetch(r, penv, ctx) },
  };
  return { env, DB, token, core, cfg: core.config(penv) };
}
