import type { Db } from "./db.js";

/**
 * The only accounts that can be admins (spec/platform/admin-plan-switch.md).
 * Fixed in code on purpose: no environment variable adds to or replaces it, so
 * a new admin takes a reviewed change. Being listed is not enough: see isAdmin.
 */
export const ADMIN_EMAILS: readonly string[] = ["philip@nekkolabs.com", "davide@nekkolabs.com", "travis@nekkolabs.com", "matt@nekkolabs.com"];

export const adminEmailSet = (emails: readonly string[] = ADMIN_EMAILS): ReadonlySet<string> =>
  new Set(emails.map((e) => e.trim().toLowerCase()).filter(Boolean));

/** An admin: on the list, with that email proven at sign-in, and given the role in `staff_members`. All three, read on every call. */
export async function isAdmin(db: Db, userId: string, emails: ReadonlySet<string>): Promise<boolean> {
  const { rows } = await db.query<{ email: string }>(
    `select lower(u.email) as email from staff_members sm join users u on u.id = sm.user_id
      where sm.user_id = $1 and sm.role = 'admin' and u.email_verified`,
    [userId],
  );
  return !!rows[0] && emails.has(rows[0].email);
}
