/** Admins and the plan they choose to use (spec/platform/admin-plan-switch.md). */
import { generateKeyPairSync } from "node:crypto";
import { PGlite } from "@electric-sql/pglite";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ADMIN_EMAILS, isAdmin, planOf } from "./admins.js";
import { issueToken } from "./auth.js";
import { Stripe, syncCustomer } from "./billing.js";
import type { Db } from "./db.js";
import { MemoryDriver } from "./fly.js";
import { deleteUnusedMachines, sweepMachineHours, UNUSED_DAYS } from "./machines.js";
import { migrate } from "./migrate.js";
import { creditReferrer } from "./referrals.js";
import { buildServer } from "./server.js";
import { SimulatedBillingProvider, simSettingsFromEnv } from "./simulated-billing.js";
import { pgliteDb } from "./test-db.js";

let db: Db;
let app: ReturnType<typeof buildServer>;
let stripeCalls: string[];
/** The Stripe price of the customer's one active subscription; none when null. */
let subscribed: string | null;
const stripe = new Stripe({
  secretKey: "sk_test", webhookSecret: "whsec_test", prices: { pro: "price_pro" },
  fetch: async (input, init) => {
    const path = new URL(String(input)).pathname;
    stripeCalls.push(`${init?.method ?? "GET"} ${path}`);
    const body = path === "/v1/subscriptions" ? { data: subscribed ? [{ status: "active", items: { data: [{ price: { id: subscribed } }] } }] : [] } : { url: "https://billing.test/p" };
    return new Response(JSON.stringify(body), { status: 200, headers: { "content-type": "application/json" } });
  },
});

beforeEach(async () => {
  db = pgliteDb(new PGlite());
  await migrate(db, undefined, { lock: false });
  stripeCalls = [];
  subscribed = null;
  app = buildServer({ db, allowedOrigins: [], stripe });
});
afterEach(async () => { await app.close(); await db.close(); });

async function user(email: string, plan = "free") {
  const { rows } = await db.query<{ id: string }>("insert into users (email, plan, email_verified) values ($1, $2, true) returning id", [email, plan]);
  return { id: rows[0].id, token: await issueToken(db, rows[0].id) };
}
async function admin(plan = "free", email = ADMIN_EMAILS[0]) {
  const u = await user(email, plan);
  await db.query("insert into staff_members (user_id, role) values ($1, 'admin')", [u.id]);
  return u;
}
type Method = "GET" | "POST" | "PUT" | "PATCH";
const call = (token: string | null, method: Method, url: string, payload?: object, on = app) =>
  on.inject({ method, url, headers: token ? { authorization: `Bearer ${token}` } : {}, payload });
const choose = (token: string, plan: unknown) => call(token, "PUT", "/v1/staff/preview-plan", { plan });
const me = async (token: string) => (await call(token, "GET", "/v1/auth/me")).json().account;
const billed = async (id: string) => (await db.query<{ plan: string }>("select plan from users where id = $1", [id])).rows[0].plan;

describe("the plan an admin uses", () => {
  it("is Pro until they choose, then what they chose, and never changes the billed plan", async () => {
    const a = await admin();
    expect(await me(a.token)).toMatchObject({ plan: "pro", canSync: true, admin: { chosenPlan: "pro" } });
    for (const [plan, canSync] of [["free", false], ["team", true], ["pro", true]] as const) {
      const res = await choose(a.token, plan);
      expect(res.statusCode).toBe(200);
      expect(res.json()).toEqual({ plan, admin: { chosenPlan: plan } });
      expect(await me(a.token)).toMatchObject({ plan, canSync, admin: { chosenPlan: plan } });
      expect(await billed(a.id)).toBe("free");
    }
  });

  it("is the billed one for everyone else, who are told nothing of admins", async () => {
    const u = await user("someone@example.com", "pro");
    const account = await me(u.token);
    expect(account.plan).toBe("pro");
    expect(account).not.toHaveProperty("admin");
  });

  it.each(["not on the list", "email not proven", "role missing"])("does not count when one condition fails: %s", async (why) => {
    const a = await admin("free");
    await choose(a.token, "team");
    if (why === "not on the list") await db.query("update users set email = 'x@nekkolabs.com' where id = $1", [a.id]);
    if (why === "email not proven") await db.query("update users set email_verified = false where id = $1", [a.id]);
    if (why === "role missing") await db.query("update staff_members set role = 'staff' where user_id = $1", [a.id]);
    expect(await isAdmin(db, a.id)).toBe(false);
    expect(await me(a.token)).toMatchObject({ plan: "free", canSync: false });
    expect(await me(a.token)).not.toHaveProperty("admin");
    expect((await choose(a.token, "pro")).statusCode).toBe(404);
  });

  it("is not kept for someone who stops being an admin and is made one again", async () => {
    const a = await admin();
    const b = await admin("free", ADMIN_EMAILS[1]);
    await choose(b.token, "free");
    for (const role of ["staff", "admin"]) expect((await call(a.token, "PATCH", `/v1/staff/members/${b.id}`, { role })).statusCode).toBe(200);
    expect((await me(b.token)).plan).toBe("pro");
  });

  it("a Stripe event changes the billed plan only", async () => {
    const a = await admin();
    await db.query("update users set stripe_customer_id = 'cus_1' where id = $1", [a.id]);
    await choose(a.token, "free");
    subscribed = "price_pro";
    await syncCustomer(db, stripe, "cus_1");
    expect(await planOf(db, a.id)).toEqual({ plan: "free", billedPlan: "pro", admin: true });
    await choose(a.token, "team");
    subscribed = null;
    await syncCustomer(db, stripe, "cus_1");
    expect(await planOf(db, a.id)).toEqual({ plan: "team", billedPlan: "free", admin: true });
  });
});

describe("PUT /v1/staff/preview-plan", () => {
  it("does not exist for anyone but an admin, and needs a plan", async () => {
    expect((await call(null, "PUT", "/v1/staff/preview-plan", { plan: "pro" })).statusCode).toBe(401);
    expect((await choose((await user("someone@example.com")).token, "pro")).statusCode).toBe(404);
    const a = await admin();
    for (const plan of ["admin", "", null, 1, undefined]) expect((await choose(a.token, plan)).statusCode).toBe(400);
    expect((await call(a.token, "PUT", "/v1/staff/preview-plan")).statusCode).toBe(400);
  });

  it("refuses a Hypergate token", async () => {
    const a = await admin();
    expect((await choose(await issueToken(db, a.id, null, "hypergate-mcp"), "free")).statusCode).toBe(401);
  });

  it("writes one audit row per change", async () => {
    const a = await admin();
    for (const plan of ["pro", "free", "free", "team"]) await choose(a.token, plan);
    const { rows } = await db.query("select actor_id, target_id, detail from staff_audit_log where action = 'switch_plan' order by id");
    expect(rows).toEqual([{ from: "pro", to: "free" }, { from: "free", to: "team" }].map((detail) => ({ actor_id: a.id, target_id: a.id, detail })));
  });
});

describe("gates", () => {
  it("answer an admin as they answer a customer on the same plan", async () => {
    const fleet = buildServer({ db, allowedOrigins: [], fleetEnabled: true, orgsEnabled: true });
    const a = await admin();
    for (const plan of ["free", "pro", "team"]) {
      const customer = await user(`${plan}@example.com`, plan);
      await choose(a.token, plan);
      for (const [method, url] of [["GET", "/v1/sync/state"], ["PUT", "/v1/fleet/self"], ["POST", "/v1/fleet/self/heartbeat"], ["POST", "/v1/orgs"]] as const) {
        const [mine, theirs] = await Promise.all([a, customer].map((u) => call(u.token, method, url, method === "GET" ? undefined : {}, fleet)));
        const answer = (r: typeof mine) => [r.statusCode, { ...r.json(), account: undefined }]; // the account's own id
        expect(answer(mine), `${plan} ${method} ${url}`).toEqual(answer(theirs));
        if (method !== "GET") expect(mine.statusCode === 402, `${plan} ${url}`).toBe(plan === "free");
      }
    }
    await fleet.close();
  });
});

describe("Nekko Cloud Relay", () => {
  it("follows the plan an admin chose, while other team accounts keep it on any plan", async () => {
    const relay = buildServer({ db, allowedOrigins: [], relay: { signingKey: generateKeyPairSync("ed25519").privateKey, url: "wss://relay.test" } });
    await db.query("insert into feature_flags (key, state) values ('cloud-relay', 'team') on conflict (key) do update set state = 'team'");
    const a = await admin();
    const ticket = async (token: string) => (await call(token, "POST", "/v1/relay/ticket", { scope: "account" }, relay)).statusCode;
    expect(await ticket(a.token)).toBe(200);
    await choose(a.token, "free");
    expect(await ticket(a.token)).toBe(402);
    expect(await ticket((await user(ADMIN_EMAILS[1])).token)).toBe(200);
    await relay.close();
  });
});

describe("billing", () => {
  const on = () => db.query("insert into feature_flags (key, state) values ('billing', 'on') on conflict (key) do update set state = 'on'");

  it("never starts a checkout for an admin, on any plan", async () => {
    await on();
    const a = await admin();
    for (const plan of ["free", "pro", "team"]) {
      await choose(a.token, plan);
      const res = await call(a.token, "POST", "/v1/billing/checkout", { plan: "pro" });
      expect([res.statusCode, res.json().error], plan).toEqual([409, "admin-account"]);
    }
    expect(stripeCalls).toEqual([]);
  });

  it("still opens the portal for an admin who has a subscription", async () => {
    await on();
    const a = await admin("pro");
    await db.query("update users set stripe_customer_id = 'cus_1' where id = $1", [a.id]);
    await choose(a.token, "free");
    expect((await call(a.token, "POST", "/v1/billing/portal")).statusCode).toBe(200);
  });

  it("shows the trial a Free customer sees, and starts none", async () => {
    await on();
    const sim = buildServer({ db, allowedOrigins: [], billingProvider: new SimulatedBillingProvider(simSettingsFromEnv({})) });
    const a = await admin();
    await choose(a.token, "free");
    expect((await call(a.token, "GET", "/v1/billing/account", undefined, sim)).json()).toMatchObject({ plan: "free", trialAvailable: true });
    for (const url of ["/v1/billing/trial", "/v1/billing/checkout"]) {
      const res = await call(a.token, "POST", url, { ageConfirmed: true, buyerCountry: "US" }, sim);
      expect([res.statusCode, res.json().error], url).toEqual([409, "admin-account"]);
    }
    expect((await db.query("select 1 from trial_email_hashes")).rows).toHaveLength(0);
    await sim.close();
  });

  it("gives an admin no referral credit", async () => {
    const a = await admin();
    await db.query("update users set stripe_customer_id = 'cus_admin' where id = $1", [a.id]);
    const friend = await user("friend@example.com", "pro");
    await db.query("update users set stripe_customer_id = 'cus_friend', referred_by = $2 where id = $1", [friend.id, a.id]);
    const settings = { trialDays: 0, linkBase: "", referral: { enabled: true, prefix: "r-", referredTrialDays: 0, referrerCreditMonths: 1, capPerYear: 4 } };
    expect(await creditReferrer(db, stripe, "cus_friend", "in_1", settings, async () => ({ amount: 100, currency: "usd" }))).toBe("skipped");
    expect(stripeCalls).toEqual([]);
  });
});

describe("cloud machines", () => {
  const driver = { stop: async () => {}, state: async () => ({ state: "running" as const }), destroy: async () => {} } as never;
  const machine = async (userId: string, running: boolean) => (await db.query<{ id: string }>(
    `insert into cloud_machines (user_id, name, region, room, key_hash, relay_access_hash, state, started_at, last_used_at, scope, provider_ref)
     values ($1, 'm', 'iad', md5(random()::text), sha256(random()::text::bytea), sha256(random()::text::bytea), $2, $3, now() - interval '30 days', '{}', 'ref') returning id`,
    [userId, running ? "running" : "stopped", running ? new Date() : null])).rows[0].id;
  const state = async (id: string) => (await db.query<{ state: string }>("select state from cloud_machines where id = $1", [id])).rows[0].state;

  it("stop on Free, and run on Pro whatever billing says", async () => {
    const a = await admin();
    const id = await machine(a.id, true);
    expect(await sweepMachineHours(db, driver)).toBe(0);
    await choose(a.token, "free");
    expect(await sweepMachineHours(db, driver)).toBe(1);
    expect(await state(id)).toBe("stopped");
  });

  it("keeps a machine when its admin switches plans after cleanup selects it", async () => {
    const a = await admin();
    const id = await machine(a.id, false);
    const host = new MemoryDriver();
    const destroy = vi.spyOn(host, "destroy");
    const sweepDb: Db = {
      ...db,
      async query<T>(text: string, params?: unknown[]) {
        const result = await db.query<T>(text, params);
        if (text.startsWith("select c.id,") && text.includes("from cloud_machines")) {
          // Finish the switch after the sweep's candidate read, before it can destroy anything.
          expect(result.rows).toEqual([expect.objectContaining({ id })]);
          expect((await choose(a.token, "team")).statusCode).toBe(200);
        }
        return result;
      },
    };

    const deleted = await deleteUnusedMachines(sweepDb, host);
    expect(destroy).not.toHaveBeenCalled();
    expect(deleted).toBe(0);
    expect(await state(id)).toBe("stopped");
  });

  it("are not deleted while an admin is on Free, nor just after, but are later", async () => {
    const a = await admin();
    const customer = await user("free@example.com");
    const kept = await machine(a.id, false);
    const gone = await machine(customer.id, false);
    await choose(a.token, "free");
    await db.query("update staff_members set preview_plan_at = now() - interval '30 days'");
    expect(await deleteUnusedMachines(db, driver)).toBe(1);
    expect([await state(kept), await state(gone)]).toEqual(["stopped", "deleted"]);
    await choose(a.token, "pro");
    expect(await deleteUnusedMachines(db, driver)).toBe(0);
    await db.query("update staff_members set preview_plan_at = now() - make_interval(days => $1)", [UNUSED_DAYS + 1]);
    expect(await deleteUnusedMachines(db, driver)).toBe(1);
  });
});
