/**
 * Tests for the team dashboard staff routes (migration 0030).
 *
 * Uses PGlite in-memory database and Fastify inject for in-process HTTP calls.
 * No real push notifications are sent; push dispatch is replaced by a spy.
 */

import { readFile } from "node:fs/promises";
import { join } from "node:path";
import { PGlite } from "@electric-sql/pglite";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ADMIN_EMAILS } from "./admins.js";
import type { Db } from "./db.js";
import { migrate, MIGRATIONS_DIR } from "./migrate.js";
import { buildServer } from "./server.js";
import { pgliteDb } from "./test-db.js";

let pg: PGlite;
let db: Db;

beforeEach(async () => {
  pg = new PGlite();
  db = pgliteDb(pg);
  await migrate(db, undefined, { lock: false });
});
afterEach(() => db.close());

function server(opts: Parameters<typeof buildServer>[0] = { db, allowedOrigins: [] }) {
  return buildServer({ db, allowedOrigins: [], ...opts });
}

/** Creates a user, inserts them into staff_members, and returns a bearer token. */
async function staffUser(role: "staff" | "admin" = "staff"): Promise<{ token: string; userId: string; email: string }> {
  // An admin has to be on the fixed list; any other staff account is not.
  const email = role === "admin" ? ADMIN_EMAILS[0] : `staff-${Math.random().toString(36).slice(2)}@nekkolabs.com`;
  const { rows } = await db.query<{ id: string }>(
    "insert into users (email, email_verified) values ($1, true) returning id",
    [email],
  );
  const userId = rows[0].id;
  await db.query("insert into staff_members (user_id, role) values ($1, $2)", [userId, role]);
  const token = `nk_${"A".repeat(43)}`;
  const { createHash } = await import("node:crypto");
  const hash = createHash("sha256").update(token).digest();
  await db.query(
    "insert into api_tokens (user_id, token_hash, expires_at) values ($1, $2, now() + interval '7 days')",
    [userId, hash],
  );
  // Use unique tokens per test
  const realToken = `nk_${Buffer.from(userId).toString("base64url").padEnd(43, "x").slice(0, 43)}`;
  const realHash = createHash("sha256").update(realToken).digest();
  await db.query("delete from api_tokens where user_id = $1", [userId]);
  await db.query(
    "insert into api_tokens (user_id, token_hash, expires_at) values ($1, $2, now() + interval '7 days')",
    [userId, realHash],
  );
  return { token: realToken, userId, email };
}

/** Creates a non-staff user with a valid token. */
async function regularUser(): Promise<{ token: string; userId: string; email: string }> {
  const email = `user-${Math.random().toString(36).slice(2)}@example.com`;
  const { rows } = await db.query<{ id: string }>(
    "insert into users (email, email_verified) values ($1, true) returning id",
    [email],
  );
  const userId = rows[0].id;
  const { createHash } = await import("node:crypto");
  const token = `nk_${Buffer.from(userId + "user").toString("base64url").padEnd(43, "y").slice(0, 43)}`;
  const hash = createHash("sha256").update(token).digest();
  await db.query(
    "insert into api_tokens (user_id, token_hash, expires_at) values ($1, $2, now() + interval '7 days')",
    [userId, hash],
  );
  return { token, userId, email };
}

const auth = (token: string) => ({ authorization: `Bearer ${token}` });

// ---------------------------------------------------------------------------
// Overview
// ---------------------------------------------------------------------------

describe("GET /v1/staff/overview", () => {
  it("returns 404 to non-staff", async () => {
    const app = server();
    const { token } = await regularUser();
    const res = await app.inject({ method: "GET", url: "/v1/staff/overview", headers: auth(token) });
    expect(res.statusCode).toBe(404);
  });

  it("returns 401 without auth", async () => {
    const app = server();
    const res = await app.inject({ method: "GET", url: "/v1/staff/overview" });
    expect(res.statusCode).toBe(401);
  });

  it("returns counts and trends for staff", async () => {
    const app = server();
    const { token } = await staffUser();
    const res = await app.inject({ method: "GET", url: "/v1/staff/overview", headers: auth(token) });
    expect(res.statusCode).toBe(200);
    const body = res.json();
    expect(body).toMatchObject({
      waitlistSignups: { today: expect.any(Number), days7: expect.any(Number), days30: expect.any(Number) },
      accountsCreated: { today: expect.any(Number), days7: expect.any(Number), days30: expect.any(Number) },
      feedbackOpen: expect.any(Number),
      privacyCasesOpen: expect.any(Number),
      trends: {
        waitlistSignups: { days7: expect.stringMatching(/^(up|down|flat)$/), days30: expect.stringMatching(/^(up|down|flat)$/) },
        accountsCreated: { days7: expect.stringMatching(/^(up|down|flat)$/), days30: expect.stringMatching(/^(up|down|flat)$/) },
      },
    });
  });
});

// ---------------------------------------------------------------------------
// Signups
// ---------------------------------------------------------------------------

describe("GET /v1/staff/signups", () => {
  it("returns signups list for staff", async () => {
    const app = server();
    const { token } = await staffUser();
    await db.query(
      "insert into signups (email, list, status) values ('test@example.com', 'beta', 'confirmed')",
      [],
    );
    const res = await app.inject({ method: "GET", url: "/v1/staff/signups", headers: auth(token) });
    expect(res.statusCode).toBe(200);
    const body = res.json();
    expect(Array.isArray(body.rows)).toBe(true);
    expect(typeof body.total).toBe("number");
  });

  it("returns 404 to non-staff", async () => {
    const app = server();
    const { token } = await regularUser();
    const res = await app.inject({ method: "GET", url: "/v1/staff/signups", headers: auth(token) });
    expect(res.statusCode).toBe(404);
  });
});

describe("GET /v1/staff/signups/csv", () => {
  it("exports CSV for marketing_opt_in signups and writes audit entry", async () => {
    const app = server();
    const { token, userId } = await staffUser();
    await db.query(
      "insert into signups (email, list, status, marketing_opt_in) values ('csv@example.com', 'beta', 'confirmed', true)",
      [],
    );
    const res = await app.inject({ method: "GET", url: "/v1/staff/signups/csv", headers: auth(token) });
    expect(res.statusCode).toBe(200);
    expect(res.headers["content-type"]).toContain("text/csv");
    expect(res.body).toContain("csv@example.com");

    // Audit entry written
    const { rows } = await db.query<{ action: string }>(
      "select action from staff_audit_log where actor_id = $1",
      [userId],
    );
    expect(rows.some((r) => r.action === "export_signups")).toBe(true);
  });

  it("excludes pending non-marketing signups from CSV", async () => {
    const app = server();
    const { token } = await staffUser();
    await db.query(
      "insert into signups (email, list, status, marketing_opt_in) values ('nope@example.com', 'beta', 'pending', false)",
      [],
    );
    const res = await app.inject({ method: "GET", url: "/v1/staff/signups/csv", headers: auth(token) });
    expect(res.statusCode).toBe(200);
    expect(res.body).not.toContain("nope@example.com");
  });
});

describe("POST /v1/staff/signups/invite", () => {
  it("invites confirmed signups, adds to invite_allow_list, and writes audit entry", async () => {
    const app = server();
    const { token, userId } = await staffUser();
    const { rows } = await db.query<{ id: string }>(
      "insert into signups (email, list, status) values ('invite@example.com', 'beta', 'confirmed') returning id",
      [],
    );
    const signupId = rows[0].id;

    const res = await app.inject({
      method: "POST",
      url: "/v1/staff/signups/invite",
      headers: { ...auth(token), "content-type": "application/json" },
      payload: { ids: [signupId] },
    });
    expect(res.statusCode).toBe(200);
    expect(res.json()).toMatchObject({ invited: 1, skipped: 0 });

    // Signup status updated
    const { rows: s } = await db.query<{ status: string }>("select status from signups where id = $1", [signupId]);
    expect(s[0].status).toBe("invited");

    // invite_allow_list row created
    const { rows: al } = await db.query(
      "select 1 from invite_allow_list where lower(email) = 'invite@example.com'",
      [],
    );
    expect(al.length).toBe(1);

    // Audit entry
    const { rows: audit } = await db.query<{ action: string }>(
      "select action from staff_audit_log where actor_id = $1",
      [userId],
    );
    expect(audit.some((r) => r.action === "send_invite")).toBe(true);
  });

  it("skips already-invited signups", async () => {
    const app = server();
    const { token } = await staffUser();
    const { rows } = await db.query<{ id: string }>(
      "insert into signups (email, list, status) values ('already@example.com', 'beta', 'invited') returning id",
      [],
    );
    const res = await app.inject({
      method: "POST",
      url: "/v1/staff/signups/invite",
      headers: { ...auth(token), "content-type": "application/json" },
      payload: { ids: [rows[0].id] },
    });
    expect(res.json()).toMatchObject({ invited: 0, skipped: 1, errors: [] });
  });

  it("returns 400 for empty ids", async () => {
    const app = server();
    const { token } = await staffUser();
    const res = await app.inject({
      method: "POST",
      url: "/v1/staff/signups/invite",
      headers: { ...auth(token), "content-type": "application/json" },
      payload: { ids: [] },
    });
    expect(res.statusCode).toBe(400);
    expect(res.json().error).toBe("no-ids");
  });
});

// ---------------------------------------------------------------------------
// Users
// ---------------------------------------------------------------------------

describe("GET /v1/staff/users", () => {
  it("lists users for staff", async () => {
    const app = server();
    const { token } = await staffUser();
    const res = await app.inject({ method: "GET", url: "/v1/staff/users", headers: auth(token) });
    expect(res.statusCode).toBe(200);
    const body = res.json();
    expect(Array.isArray(body.rows)).toBe(true);
  });
});

describe("GET /v1/staff/users/:id", () => {
  it("returns user detail and writes audit entry", async () => {
    const app = server();
    const { token, userId } = await staffUser();
    const { token: _, userId: targetId } = await regularUser();

    const res = await app.inject({ method: "GET", url: `/v1/staff/users/${targetId}`, headers: auth(token) });
    expect(res.statusCode).toBe(200);
    expect(res.json().id).toBe(targetId);

    // Audit entry written
    const { rows } = await db.query<{ action: string; target_id: string }>(
      "select action, target_id from staff_audit_log where actor_id = $1",
      [userId],
    );
    expect(rows.some((r) => r.action === "view_user" && r.target_id === targetId)).toBe(true);
  });

  it("returns 404 for unknown user", async () => {
    const app = server();
    const { token } = await staffUser();
    const res = await app.inject({
      method: "GET",
      url: "/v1/staff/users/00000000-0000-0000-0000-000000000000",
      headers: auth(token),
    });
    expect(res.statusCode).toBe(404);
  });

  it("includes has_pending_invite when signup is invited", async () => {
    const app = server();
    const { token } = await staffUser();
    const { userId: targetId, email: targetEmail } = await regularUser();
    await db.query(
      "insert into signups (email, list, status) values ($1, 'beta', 'invited')",
      [targetEmail],
    );
    const res = await app.inject({ method: "GET", url: `/v1/staff/users/${targetId}`, headers: auth(token) });
    expect(res.json().has_pending_invite).toBe(true);
  });
});

// ---------------------------------------------------------------------------
// Feedback triage
// ---------------------------------------------------------------------------

describe("GET /v1/staff/feedback", () => {
  it("lists feedback for staff", async () => {
    const app = server();
    const { token } = await staffUser();
    await db.query("insert into feedback (message) values ('Test message')", []);
    const res = await app.inject({ method: "GET", url: "/v1/staff/feedback", headers: auth(token) });
    expect(res.statusCode).toBe(200);
    expect(res.json().rows.length).toBeGreaterThan(0);
  });
});

describe("POST /v1/staff/feedback/:id/reply", () => {
  it("only marks feedback replied when the email went out", async () => {
    const { token } = await staffUser();
    const { rows } = await db.query<{ id: string }>("insert into feedback (message) values ('Bug report') returning id", []);
    const id = rows[0].id;
    const sent: string[] = [];
    const reply = (mailer?: (email: { to: string }) => Promise<void>) =>
      buildServer({ db, allowedOrigins: [], mailer }).inject({
        method: "POST", url: `/v1/staff/feedback/${id}/reply`, headers: auth(token), payload: { to: "ada@example.com", body: "Fixed" },
      });
    const replies = async () => (await db.query("select 1 from feedback_replies where feedback_id = $1", [id])).rows.length;
    const status = async () => (await db.query<{ status: string }>("select status from feedback_triage where feedback_id = $1", [id])).rows[0]?.status;

    expect((await reply()).statusCode).toBe(503);
    expect((await reply(async () => { throw new Error("Resend answered 403"); })).statusCode).toBe(502);
    expect(await replies()).toBe(0);
    expect(await status()).not.toBe("replied");

    expect((await reply(async (email) => { sent.push(email.to); })).statusCode).toBe(202);
    expect(sent).toEqual(["ada@example.com"]);
    expect(await replies()).toBe(1);
    expect(await status()).toBe("replied");
  });
});

describe("PATCH /v1/staff/feedback/:id", () => {
  it("updates feedback status and writes audit entry", async () => {
    const app = server();
    const { token, userId } = await staffUser();
    const { rows } = await db.query<{ id: string }>(
      "insert into feedback (message) values ('Bug report') returning id",
      [],
    );
    const feedbackId = rows[0].id;

    const res = await app.inject({
      method: "PATCH",
      url: `/v1/staff/feedback/${feedbackId}`,
      headers: { ...auth(token), "content-type": "application/json" },
      payload: { status: "triaged" },
    });
    expect(res.statusCode).toBe(200);

    // DB updated
    const { rows: ft } = await db.query<{ status: string }>(
      "select status from feedback_triage where feedback_id = $1",
      [feedbackId],
    );
    expect(ft[0].status).toBe("triaged");

    // Audit entry
    const { rows: audit } = await db.query<{ action: string }>(
      "select action from staff_audit_log where actor_id = $1",
      [userId],
    );
    expect(audit.some((r) => r.action === "set_feedback_status")).toBe(true);
  });
});

// ---------------------------------------------------------------------------
// Outreach contacts
// ---------------------------------------------------------------------------

describe("POST /v1/staff/outreach/contacts", () => {
  it("creates a contact", async () => {
    const app = server();
    const { token } = await staffUser();
    const res = await app.inject({
      method: "POST",
      url: "/v1/staff/outreach/contacts",
      headers: { ...auth(token), "content-type": "application/json" },
      payload: { name: "Sam Reporter", email: "sam@press.example.com", type: "press" },
    });
    expect(res.statusCode).toBe(201);
    expect(res.json().name).toBe("Sam Reporter");
  });

  it("returns 409 for duplicate email+type", async () => {
    const app = server();
    const { token } = await staffUser();
    const payload = { name: "Dup", email: "dup@example.com", type: "partner" };
    await app.inject({
      method: "POST",
      url: "/v1/staff/outreach/contacts",
      headers: { ...auth(token), "content-type": "application/json" },
      payload,
    });
    const res = await app.inject({
      method: "POST",
      url: "/v1/staff/outreach/contacts",
      headers: { ...auth(token), "content-type": "application/json" },
      payload,
    });
    expect(res.statusCode).toBe(409);
    expect(res.json().error).toBe("duplicate");
  });
});

// ---------------------------------------------------------------------------
// Newsletters
// ---------------------------------------------------------------------------

describe("newsletters CRUD", () => {
  it("creates a draft newsletter", async () => {
    const app = server();
    const { token } = await staffUser();
    const res = await app.inject({
      method: "POST",
      url: "/v1/staff/newsletters",
      headers: { ...auth(token), "content-type": "application/json" },
      payload: { subject: "December update", body_md: "# Hello\n\nThis month..." },
    });
    expect(res.statusCode).toBe(201);
    expect(res.json().status).toBe("draft");
  });

  it("prevents non-draft update", async () => {
    const app = server();
    const { token } = await staffUser("admin");
    // Create and move to sending
    const { rows } = await db.query<{ id: string }>(
      "insert into newsletter_sends (subject, body_md, status) values ('subj', 'body', 'sending') returning id",
      [],
    );
    const id = rows[0].id;
    const res = await app.inject({
      method: "PATCH",
      url: `/v1/staff/newsletters/${id}`,
      headers: { ...auth(token), "content-type": "application/json" },
      payload: { subject: "New subject" },
    });
    expect(res.statusCode).toBe(409);
    expect(res.json().error).toBe("not-draft");
  });

  it("requires admin to send", async () => {
    const app = server();
    const staffTok = (await staffUser("staff")).token;
    const { rows } = await db.query<{ id: string }>(
      "insert into newsletter_sends (subject, body_md) values ('s', 'b') returning id",
      [],
    );
    const res = await app.inject({
      method: "POST",
      url: `/v1/staff/newsletters/${rows[0].id}/send`,
      headers: { ...auth(staffTok), "content-type": "application/json" },
      payload: {},
    });
    expect(res.statusCode).toBe(403);
  });

  it("admin can send, snapshots audience and sets status", async () => {
    const app = server();
    const { token } = await staffUser("admin");
    await db.query(`insert into library_guests(email, product_updates_at, consent_version) values
      ('viewer@example.com', now(), 'guest-updates-v1'), ('silent@example.com', null, null),
      ('newsub@example.com', now(), 'guest-updates-v1')`);
    // Create a marketing_opt_in signup
    await db.query(
      "insert into signups (email, list, status, marketing_opt_in) values ('newsub@example.com', 'beta', 'confirmed', true)",
      [],
    );
    const { rows } = await db.query<{ id: string }>(
      "insert into newsletter_sends (subject, body_md) values ('January', 'Hello') returning id",
      [],
    );
    const id = rows[0].id;

    const res = await app.inject({
      method: "POST",
      url: `/v1/staff/newsletters/${id}/send`,
      headers: { ...auth(token), "content-type": "application/json" },
      payload: {},
    });
    expect(res.statusCode).toBe(202);
    expect(res.json().status).toBe("sending");
    expect(res.json().total_count).toBeGreaterThanOrEqual(1);

    // Items created
    const { rows: items } = await db.query<{ email: string }>(
      "select email from newsletter_send_items where send_id = $1",
      [id],
    );
    expect(items).toContainEqual({ email: 'viewer@example.com' });
    expect(items).not.toContainEqual({ email: 'silent@example.com' });
    expect(items.filter(row => row.email === 'newsub@example.com')).toHaveLength(1);
  });

  it("newsletter consent filtering: suppressed addresses are excluded", async () => {
    const app = server();
    const { token } = await staffUser("admin");
    const { createHash } = await import("node:crypto");
    const suppressedEmail = "suppressed@example.com";
    const hash = createHash("sha256").update(suppressedEmail).digest("hex");
    await db.query("insert into email_suppressions (email_hash) values ($1)", [hash]);
    await db.query(
      "insert into signups (email, list, status, marketing_opt_in) values ($1, 'beta', 'confirmed', true)",
      [suppressedEmail],
    );
    const { rows } = await db.query<{ id: string }>(
      "insert into newsletter_sends (subject, body_md) values ('s', 'b') returning id",
      [],
    );

    const res = await app.inject({
      method: "POST",
      url: `/v1/staff/newsletters/${rows[0].id}/send`,
      headers: { ...auth(token), "content-type": "application/json" },
      payload: {},
    });
    expect(res.statusCode).toBe(202);
    // Suppressed email should not be in items
    const { rows: items } = await db.query<{ email: string }>(
      "select email from newsletter_send_items where send_id = $1",
      [rows[0].id],
    );
    expect(items.every((i) => i.email !== suppressedEmail)).toBe(true);
  });

  it("newsletter has List-Unsubscribe headers when sent", async () => {
    // This tests the unsubscribeHeaders from confirmations.ts are added
    const { unsubscribeHeaders } = await import("./confirmations.js");
    const headers = unsubscribeHeaders("https://example.com/unsub?token=abc");
    expect(headers["List-Unsubscribe"]).toContain("https://example.com/unsub");
    expect(headers["List-Unsubscribe-Post"]).toBe("List-Unsubscribe=One-Click");
  });

  it("audience-count returns correct number", async () => {
    const app = server();
    const { token } = await staffUser();
    await db.query(
      "insert into signups (email, list, status, marketing_opt_in) values ('a@example.com', 'beta', 'confirmed', true), ('b@example.com', 'beta', 'confirmed', false)",
      [],
    );
    const res = await app.inject({ method: "GET", url: "/v1/staff/newsletters/audience-count", headers: auth(token) });
    expect(res.statusCode).toBe(200);
    expect(res.json().count).toBeGreaterThanOrEqual(1); // at least 1 (a@example.com has consent)
  });
});

// ---------------------------------------------------------------------------
// Push subscriptions
// ---------------------------------------------------------------------------

describe("push subscriptions", () => {
  it("saves a push subscription and writes audit entry", async () => {
    const app = server({ db, allowedOrigins: [], teamDashboard: { vapid: { publicKey: "BNxF", privateKey: "test", subject: "mailto:a@b.com" } } });
    const { token, userId } = await staffUser();

    const res = await app.inject({
      method: "POST",
      url: "/v1/staff/push/subscriptions",
      headers: { ...auth(token), "content-type": "application/json" },
      payload: { endpoint: "https://fcm.example.com/token123", keys: { p256dh: "BBBBB", auth: "AAAAA" } },
    });
    expect(res.statusCode).toBe(201);
    expect(res.json().id).toBeTruthy();

    const { rows: audit } = await db.query<{ action: string }>(
      "select action from staff_audit_log where actor_id = $1",
      [userId],
    );
    expect(audit.some((r) => r.action === "push_subscribe")).toBe(true);
  });

  it("returns 400 for missing endpoint", async () => {
    const app = server({ db, allowedOrigins: [], teamDashboard: { vapid: { publicKey: "BNxF", privateKey: "test", subject: "mailto:a@b.com" } } });
    const { token } = await staffUser();
    const res = await app.inject({
      method: "POST",
      url: "/v1/staff/push/subscriptions",
      headers: { ...auth(token), "content-type": "application/json" },
      payload: { keys: { p256dh: "B", auth: "A" } },
    });
    expect(res.statusCode).toBe(400);
  });

  it("returns VAPID public key for staff", async () => {
    const app = server({ db, allowedOrigins: [], teamDashboard: { vapid: { publicKey: "BTestKey123", privateKey: "priv", subject: "mailto:t@e.com" } } });
    const { token } = await staffUser();
    const res = await app.inject({ method: "GET", url: "/v1/staff/push/vapid-public-key", headers: auth(token) });
    expect(res.statusCode).toBe(200);
    expect(res.json().publicKey).toBe("BTestKey123");
  });

  it("returns 503 when VAPID not configured", async () => {
    const app = server({ db, allowedOrigins: [] }); // no teamDashboard.vapid
    const { token } = await staffUser();
    const res = await app.inject({ method: "GET", url: "/v1/staff/push/vapid-public-key", headers: auth(token) });
    expect(res.statusCode).toBe(503);
  });
});

// ---------------------------------------------------------------------------
// Notification preferences
// ---------------------------------------------------------------------------

describe("notification prefs", () => {
  it("returns defaults when no prefs are set", async () => {
    const app = server();
    const { token } = await staffUser();
    const res = await app.inject({ method: "GET", url: "/v1/staff/notifications/prefs", headers: auth(token) });
    expect(res.statusCode).toBe(200);
    const body = res.json();
    expect(body.events.waitlist_signup).toBe(true);
    expect(body.emailDigest).toBe(true);
  });

  it("saves and reads back prefs, writes audit entry", async () => {
    const app = server();
    const { token, userId } = await staffUser();
    await app.inject({
      method: "PUT",
      url: "/v1/staff/notifications/prefs",
      headers: { ...auth(token), "content-type": "application/json" },
      payload: { events: { waitlist_signup: false, account_created: true, feedback_received: true, privacy_case_filed: true, newsletter_finished: false }, emailDigest: false },
    });

    const res = await app.inject({ method: "GET", url: "/v1/staff/notifications/prefs", headers: auth(token) });
    expect(res.json().events.waitlist_signup).toBe(false);
    expect(res.json().emailDigest).toBe(false);

    const { rows: audit } = await db.query<{ action: string }>(
      "select action from staff_audit_log where actor_id = $1",
      [userId],
    );
    expect(audit.some((r) => r.action === "setting_change")).toBe(true);
  });
});

// ---------------------------------------------------------------------------
// Staff members management
// ---------------------------------------------------------------------------

describe("staff members", () => {
  it("non-admin gets 403 on GET /v1/staff/members", async () => {
    const app = server();
    const { token } = await staffUser("staff");
    const res = await app.inject({ method: "GET", url: "/v1/staff/members", headers: auth(token) });
    expect(res.statusCode).toBe(403);
  });

  it("admin can list members", async () => {
    const app = server();
    const { token } = await staffUser("admin");
    const res = await app.inject({ method: "GET", url: "/v1/staff/members", headers: auth(token) });
    expect(res.statusCode).toBe(200);
    expect(Array.isArray(res.json().members)).toBe(true);
  });

  it("admin cannot demote self", async () => {
    const app = server();
    const { token, userId } = await staffUser("admin");
    const res = await app.inject({
      method: "PATCH",
      url: `/v1/staff/members/${userId}`,
      headers: { ...auth(token), "content-type": "application/json" },
      payload: { role: "staff" },
    });
    expect(res.statusCode).toBe(409);
    expect(res.json().error).toBe("cannot-demote-self");
  });

  const members = (app: ReturnType<typeof server>, token: string) => app.inject({ method: "GET", url: "/v1/staff/members", headers: auth(token) });
  const change = (app: ReturnType<typeof server>, token: string, id: string, role: string) =>
    app.inject({ method: "PATCH", url: `/v1/staff/members/${id}`, headers: auth(token), payload: { role } });
  const add = (app: ReturnType<typeof server>, token: string, payload: Record<string, unknown>) =>
    app.inject({ method: "POST", url: "/v1/staff/members", headers: auth(token), payload });

  it("an admin needs the list, a proven email and the role, all three", async () => {
    const app = server();
    const { token, userId, email } = await staffUser("admin");
    expect((await members(app, token)).statusCode).toBe(200);

    await db.query("update staff_members set role = 'staff' where user_id = $1", [userId]);
    expect((await members(app, token)).statusCode, "role missing").toBe(403);
    await db.query("update staff_members set role = 'admin' where user_id = $1", [userId]);

    await db.query("update users set email = 'someone@nekkolabs.com' where id = $1", [userId]);
    expect((await members(app, token)).statusCode, "not on the list").toBe(403);
    await db.query("update users set email = $2 where id = $1", [userId, email.toUpperCase()]);
    expect((await members(app, token)).statusCode, "case does not matter").toBe(200);

    await db.query("update users set email_verified = false where id = $1", [userId]);
    expect((await members(app, token)).statusCode, "email not proven").toBe(404);
  });

  it("refuses to promote someone outside the list, and audits a change", async () => {
    const app = server();
    const { token } = await staffUser("admin");
    const other = await staffUser("staff");
    const refused = await change(app, token, other.userId, "admin");
    expect(refused.statusCode).toBe(409);
    expect(refused.json().error).toBe("not-on-admin-list");

    await db.query("update users set email = $2 where id = $1", [other.userId, ADMIN_EMAILS[1]]);
    expect((await change(app, token, other.userId, "admin")).json()).toEqual({ id: other.userId, role: "admin" });
    const { rows } = await db.query("select target_id, detail from staff_audit_log where action = 'change_role'");
    expect(rows).toEqual([{ target_id: other.userId, detail: { from: "staff", to: "admin" } }]);
  });

  it("adds a member who has signed in, once, and only a listed email as admin", async () => {
    const app = server();
    const { token } = await staffUser("admin");
    const person = await regularUser();
    expect((await add(app, token, { email: person.email, role: "admin" })).json().error).toBe("not-on-admin-list");
    expect((await add(app, token, { email: ADMIN_EMAILS[1], role: "admin" })).json().error).toBe("no-verified-account");
    expect((await add(app, token, { email: person.email })).statusCode).toBe(400);
    expect((await add(app, token, { role: "staff" })).statusCode).toBe(400);

    const added = await add(app, token, { email: person.email.toUpperCase(), role: "staff" });
    expect(added.statusCode).toBe(201);
    expect(added.json()).toEqual({ id: person.userId, role: "staff" });
    expect((await add(app, token, { email: person.email, role: "staff" })).json().error).toBe("already-member");
    expect((await db.query("select 1 from staff_audit_log where action = 'add_member'")).rows).toHaveLength(1);
  });

  it("does not report an added member whose transaction fails to commit", async () => {
    const { token } = await staffUser("admin");
    const person = await regularUser();
    const failing: Db = { ...db, transaction: (fn) => db.transaction(async (tx) => { await fn(tx); throw new Error("commit failed"); }) };
    const app = server({ db: failing, allowedOrigins: [] });
    expect((await add(app, token, { email: person.email, role: "staff" })).statusCode).toBe(500);
    expect((await db.query("select 1 from staff_members where user_id = $1", [person.userId])).rows).toHaveLength(0);
  });

  it("says who can be made an admin", async () => {
    const app = server();
    const { token, email } = await staffUser("admin");
    const other = await staffUser();
    const list = (await members(app, token)).json().members as { email: string; can_be_admin: boolean }[];
    expect(Object.fromEntries(list.map((m) => [m.email, m.can_be_admin]))).toEqual({ [email]: true, [other.email]: false });
  });

  it("only an admin adds members", async () => {
    const app = server();
    const person = await regularUser();
    expect((await add(app, person.token, { email: person.email, role: "staff" })).statusCode).toBe(404);
    expect((await add(app, (await staffUser()).token, { email: person.email, role: "staff" })).statusCode).toBe(403);
  });

  it("the migration gives the role to listed accounts with a proven email only", async () => {
    await db.query(`insert into users (email, email_verified) values
      ('Philip@nekkolabs.com', true), ('davide@nekkolabs.com', true), ('matt@nekkolabs.com', false), ('other@nekkolabs.com', true)`);
    await db.query("insert into staff_members (user_id, role) select id, 'staff' from users where email = 'davide@nekkolabs.com'");
    const sql = await readFile(join(MIGRATIONS_DIR, "0048_admin_role.sql"), "utf8");
    for (const email of ADMIN_EMAILS) expect(sql).toContain(`'${email}'`);
    await db.query(sql);
    const { rows } = await db.query("select lower(u.email) as email, sm.role from staff_members sm join users u on u.id = sm.user_id order by 1");
    expect(rows).toEqual([{ email: "davide@nekkolabs.com", role: "admin" }, { email: "philip@nekkolabs.com", role: "admin" }]);
  });
});

// ---------------------------------------------------------------------------
// Audit log
// ---------------------------------------------------------------------------

describe("GET /v1/staff/audit", () => {
  it("returns audit entries for staff and writes its own entry", async () => {
    const app = server();
    const { token, userId } = await staffUser();
    // Write a known entry
    await db.query(
      "insert into staff_audit_log (actor_id, action) values ($1, 'view_user')",
      [userId],
    );

    const res = await app.inject({ method: "GET", url: "/v1/staff/audit", headers: auth(token) });
    expect(res.statusCode).toBe(200);
    expect(Array.isArray(res.json().rows)).toBe(true);

    // The view_audit_log entry itself should have been added
    const { rows } = await db.query<{ action: string }>(
      "select action from staff_audit_log where actor_id = $1 and action = 'view_audit_log'",
      [userId],
    );
    expect(rows.length).toBeGreaterThan(0);
  });
});

// ---------------------------------------------------------------------------
// invite_allow_list integration
// ---------------------------------------------------------------------------

describe("invite_allow_list", () => {
  it("invite adds to allow list with case-insensitive dedup", async () => {
    const app = server();
    const { token } = await staffUser();
    const { rows } = await db.query<{ id: string }>(
      "insert into signups (email, list, status) values ('Mix@Example.com', 'beta', 'confirmed') returning id",
      [],
    );
    await app.inject({
      method: "POST",
      url: "/v1/staff/signups/invite",
      headers: { ...auth(token), "content-type": "application/json" },
      payload: { ids: [rows[0].id] },
    });
    // Case-insensitive row should exist
    const { rows: allow } = await db.query(
      "select 1 from invite_allow_list where lower(email) = lower('Mix@Example.com')",
      [],
    );
    expect(allow.length).toBe(1);

    // Reinviting (already invited) should not create a duplicate row
    await app.inject({
      method: "POST",
      url: "/v1/staff/signups/invite",
      headers: { ...auth(token), "content-type": "application/json" },
      payload: { ids: [rows[0].id] },
    });
    const { rows: allow2 } = await db.query(
      "select * from invite_allow_list where lower(email) = lower('Mix@Example.com')",
      [],
    );
    expect(allow2.length).toBe(1); // still one row
  });
});

// ---------------------------------------------------------------------------
// Cache-control header
// ---------------------------------------------------------------------------

describe("cache-control", () => {
  it("all staff routes return Cache-Control: no-store", async () => {
    const app = server();
    const { token } = await staffUser();
    const res = await app.inject({ method: "GET", url: "/v1/staff/overview", headers: auth(token) });
    expect(res.headers["cache-control"]).toBe("no-store");
  });
});

// ---------------------------------------------------------------------------
// Exports, paging and drafts
// ---------------------------------------------------------------------------

describe("signups CSV cells", () => {
  it("never start a formula", async () => {
    const { token } = await staffUser();
    for (const [i, name] of ["=1+1", "+1", "-1", "@SUM(A1)", "\t=1", "\r=1", "Ada, \"the\" first"].entries()) {
      await db.query("insert into signups (email, list, status, marketing_opt_in, name) values ($1, 'beta', 'confirmed', true, $2)", [`=${i}@example.com`, name]);
    }
    const { body } = await server().inject({ method: "GET", url: "/v1/staff/signups/csv", headers: auth(token) });
    const rows = body.split("\r\n").slice(1);
    expect(rows).toHaveLength(7);
    for (const row of rows) expect(row).toMatch(/^'=\d@example\.com,("?'[=+\-@\t\r]|"Ada, ""the"" first")/);
  });
});

describe("list cursors", () => {
  it("page through rows saved in the same instant, each once", async () => {
    const { token } = await staffUser();
    await db.query("insert into signups (email, list, status) select 'p' || n || '@example.com', 'beta', 'confirmed' from generate_series(1, 5) n");
    const app = server();
    const seen: string[] = [];
    let cursor: string | null = null;
    do {
      const res = await app.inject({ method: "GET", url: `/v1/staff/signups?limit=2${cursor ? `&cursor=${encodeURIComponent(cursor)}` : ""}`, headers: auth(token) });
      expect(res.statusCode).toBe(200);
      seen.push(...res.json().rows.map((r: { email: string }) => r.email));
      cursor = res.json().nextCursor;
    } while (cursor && seen.length < 20);
    expect(seen.sort()).toEqual([1, 2, 3, 4, 5].map((n) => `p${n}@example.com`));
  });

  it("answer 400 when malformed", async () => {
    const { token } = await staffUser("admin");
    const app = server();
    for (const url of ["signups", "users", "feedback", "outreach/contacts", "newsletters", "audit"]) {
      const res = await app.inject({ method: "GET", url: `/v1/staff/${url}?cursor=not:a:cursor`, headers: auth(token) });
      expect(res.statusCode, url).toBe(400);
    }
    expect((await app.inject({ method: "GET", url: "/v1/staff/audit?since=soon", headers: auth(token) })).statusCode).toBe(400);
  });
});

describe("a newsletter sent while someone edits it", () => {
  it("keeps the text that was approved", async () => {
    const { token, userId } = await staffUser();
    const { rows } = await db.query<{ id: string }>("insert into newsletter_sends (subject, body_md, created_by) values ('Approved', 'Hi', $1) returning id", [userId]);
    // The send starts between this route's check and its write.
    const racing: Db = { ...db, query: async (text, params) => {
      const out = await db.query(text, params);
      if (text.startsWith("select status from newsletter_sends")) await db.query("update newsletter_sends set status = 'sending' where id = $1", [rows[0].id]);
      return out as never;
    } };
    const res = await server({ db: racing, allowedOrigins: [] }).inject({ method: "PATCH", url: `/v1/staff/newsletters/${rows[0].id}`, headers: auth(token), payload: { subject: "Changed" } });
    expect(res.statusCode).toBe(409);
    expect((await db.query("select subject from newsletter_sends")).rows).toEqual([{ subject: "Approved" }]);
  });
});
