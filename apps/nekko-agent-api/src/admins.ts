import type { FastifyInstance } from "fastify";
import { authenticate, type Plan } from "./auth.js";
import type { Db } from "./db.js";

/**
 * The only accounts that can be admins (spec/platform/admin-plan-switch.md).
 * Fixed in code on purpose: no environment variable adds to or replaces it, so
 * a new admin takes a reviewed change. Being listed is not enough: see isAdminRow.
 */
export const ADMIN_EMAILS: readonly string[] = ["philip@nekkolabs.com", "davide@nekkolabs.com", "travis@nekkolabs.com", "matt@nekkolabs.com"];

export const adminEmailSet = (emails: readonly string[] = ADMIN_EMAILS): ReadonlySet<string> =>
  new Set(emails.map((e) => e.trim().toLowerCase()).filter(Boolean));

const DEFAULT_ADMINS = adminEmailSet();

declare module "fastify" {
  interface FastifyInstance {
    /** Set by buildServer when a test or the local dev server passes its own list. */
    adminEmails?: ReadonlySet<string>;
  }
}

/** What a query selects, from `users u left join staff_members sm on sm.user_id = u.id`, to know an account's plan. */
export const PLAN_COLUMNS = "u.plan, u.email, u.email_verified, sm.role as staff_role, sm.preview_plan, sm.preview_plan_at";
export interface PlanRow {
  /** What billing says. */
  plan: Plan;
  email: string;
  email_verified: boolean;
  staff_role: string | null;
  preview_plan: Plan | null;
  preview_plan_at: Date | null;
}

/** An admin: on the list, with that email proven at sign-in, and given the role in `staff_members`. All three. */
const isAdminRow = (r: Pick<PlanRow, "email" | "email_verified" | "staff_role">, admins: ReadonlySet<string> = DEFAULT_ADMINS): boolean =>
  r.staff_role === "admin" && r.email_verified && admins.has(r.email.toLowerCase());

export interface AccountPlan {
  /** The plan every feature gate and quota uses: what an admin chose (Pro until they choose), else the billed plan. */
  plan: Plan;
  /** What billing says, whatever an admin chose. */
  billedPlan: Plan;
  admin: boolean;
}

export function accountPlan(r: PlanRow, admins?: ReadonlySet<string>): AccountPlan {
  const admin = isAdminRow(r, admins);
  return { plan: admin ? r.preview_plan ?? "pro" : r.plan, billedPlan: r.plan, admin };
}

export async function planOf(db: Db, userId: string, admins?: ReadonlySet<string>): Promise<AccountPlan> {
  const { rows } = await db.query<PlanRow>(`select ${PLAN_COLUMNS} from users u left join staff_members sm on sm.user_id = u.id where u.id = $1`, [userId]);
  return rows[0] ? accountPlan(rows[0], admins) : { plan: "free", billedPlan: "free", admin: false };
}

export const isAdmin = async (db: Db, userId: string, admins?: ReadonlySet<string>): Promise<boolean> => (await planOf(db, userId, admins)).admin;

/** What an admin reads when they press Upgrade or start a trial: the page is a customer's, the payment is not. */
export const ADMIN_NOT_CHARGED = "Admins are not charged. Pick a plan under Use Nekko as.";

const PLANS: ReadonlySet<unknown> = new Set<Plan>(["free", "pro", "team"]);

/** Orders plan switches and unused-machine deletion for one account, even without a staff row. */
export async function lockPlanSwitch(tx: Db, userId: string): Promise<void> {
  await tx.query("select pg_advisory_xact_lock(hashtext('plan-switch:' || $1::text))", [userId]);
}

/** The switch: an admin uses another plan. Billing is not involved. */
export function registerAdminPlan(app: FastifyInstance, db: Db): void {
  app.put("/v1/staff/preview-plan", async (req, reply) => {
    reply.header("cache-control", "no-store");
    const caller = await authenticate(db, req);
    if (!caller) return reply.code(401).send({ error: "unauthenticated" });
    // A 404 rather than a 403: the route doesn't exist for anyone else.
    if (!caller.admin) return reply.code(404).send({ error: "not-found" });
    const plan = (req.body as { plan?: unknown } | null | undefined)?.plan;
    if (!PLANS.has(plan)) return reply.code(400).send({ error: "bad-plan" });
    return db.transaction(async (tx) => {
      await lockPlanSwitch(tx, caller.userId);
      // Also lock the staff row so a concurrent role change is seen in order.
      await tx.query("select 1 from staff_members where user_id = $1 for update", [caller.userId]);
      const now = await planOf(tx, caller.userId, app.adminEmails);
      if (!now.admin) return reply.code(404).send({ error: "not-found" });
      if (now.plan !== plan) {
        await tx.query("update staff_members set preview_plan = $2, preview_plan_at = now(), updated_at = now() where user_id = $1", [caller.userId, plan]);
        await tx.query(
          "insert into staff_audit_log (actor_id, action, target_kind, target_id, detail) values ($1, 'switch_plan', 'user', $2, $3::jsonb)",
          [caller.userId, caller.userId, JSON.stringify({ from: now.plan, to: plan })],
        );
      }
      return { plan, admin: { chosenPlan: plan } };
    });
  });
}
