---
title: Admin accounts and the plan switch
area: platform
status: in-progress
---

# Admin accounts and the plan switch

Status: [steps 1 and 2 of the [order of work](#order-of-work) implemented 2027-01-02, not yet deployed; the rest is planned]. Related: [plans and billing](plans-and-billing.md), [team dashboard](team-dashboard.md), [organizations](organizations.md), [Relay](nekko-cloud-relay.md).

## Intent

The founders use every Nekko Cloud plan as a customer would, on their own accounts, without paying and without test accounts. An admin picks Free, Pro or Enterprise and the product behaves as it does for a customer on that plan. The only addition to the interface is the switch itself.

Following how each plan is doing (accounts, trials, cancellations) is a separate piece of work: see [Plan numbers](#plan-numbers).

## Who is an admin

An account is an admin only when all three hold, checked by the service on every request:

1. Its email is in `ADMIN_EMAILS`, a list fixed in the API's code: philip, davide, travis and matt @nekkolabs.com.
2. That email was proven at sign-in (`users.email_verified`).
3. `staff_members.role` is `admin`.

- No environment variable adds to or replaces the list. `NEKKO_ADMIN_EMAILS` is removed from the service. `ADMIN_EMAILS` is separate from `DEFAULT_STAFF_EMAILS`, which `NEKKO_STAFF_EMAILS` can replace.
- The same rule applies to the team dashboard's admin actions. Promoting someone outside the list is refused, not silently ignored.
- Adding an admin takes a reviewed PR and the role. Removing one takes only a role change, with no release.
- Tests and the local dev server pass their own list to `buildServer`. The production entry point never does.
- Staff who are not admins keep what they have (unreleased features), and get no switch.

Asking for a passkey before admin actions is a possible follow-up.

### Granting the role

A migration sets `role = 'admin'` for the four accounts that exist with a proven email. Migrations run when the service starts, so nobody runs a query by hand. An account that has not signed in by then is not created or promoted; it signs in, then an existing admin adds it.

`PATCH /v1/staff/members/:id` only changes an existing member today. Adding a member needs a new admin-only route, which refuses emails outside the list for the `admin` role.

## Three values, one of them new

| Value | Where | Who writes it | Used for |
|---|---|---|---|
| Billed plan | `users.plan` | Billing | Invoices, checkout, referrals, plan numbers |
| Chosen plan | `staff_members.preview_plan` (new, nullable) | The admin's switch | Input to the effective plan |
| Effective plan | Computed, never stored | Nobody | Every feature gate and quota |

- For an admin, the effective plan is the chosen plan, or Pro when none was chosen. For everyone else it is the billed plan.
- `admin` is never a value of `plan`. Installed apps only know `free`, `pro` and `team`.
- Stripe events keep writing `users.plan` and never touch the chosen plan.
- Losing any of the three admin conditions returns the account to its billed plan on the next request.
- The choice does not expire. Taking the admin role away clears it, so a later promotion starts at Pro.

The API keeps sending the effective plan in `account.plan`, and `canSync` follows it, so existing apps need no change to read it. Admins also get `account.admin: { chosenPlan }`; other accounts do not get the field.

One function computes the effective plan. Places that read `users.plan` directly for a gate must use it: `authenticate`, `/v1/auth/me`, the share owner lookups and live editing (`shares.ts`), and the machine hours sweep (`machines.ts`). Billing writes only the billed plan. The billing page's `plan` is the effective one, so it agrees with the rest of the app. On Free an admin sees the trial or Upgrade a customer sees; pressing it says admins are not charged.

## The team bypass goes away

A staff account passes some plan checks on any plan. For an admin that bypass is off (steps 2 and 4): the plan they chose decides, so Free is Free. Staff who are not admins keep it until step 3 removes it from:

- `apps/nekko-agent-api/src/relay.ts` (`allowed`)
- `crates/nekko-cloud/src/relay_channel.rs` (`relay_included`)
- `packages/shared/src/cloud.ts` (`hasPaidPlan`, which the desktop's Fleet, Remote access and plan page use)

`staff` still decides who sees unreleased features. The switches for those features show for staff on any plan, so an admin can reach them on Free or Pro too.

An installed desktop app keeps its bypass until it updates, so Free is only faithful on an updated app.

## The switch

- It sits in Account > Plan and billing, on desktop, iOS and Android, and shows only when `account.admin` is present.
- It offers Free, Pro and Enterprise, with the current one marked. There is no banner elsewhere.
- Before a change that affects other people or stops something running, it says what will happen and asks once.
- The plan changes only after the service confirms. Offline or on an error, the old plan stays and the error shows.
- `PUT /v1/staff/preview-plan { plan }`. Anyone who is not an admin gets a 404. Hypergate tokens are refused.
- The change and its audit row are written in one transaction. The row holds the account, old plan, new plan and time.

## What happens when the plan drops

These rules apply to every drop, including a customer's trial ending or cancellation. The switch has no downgrade path of its own.

| Area | Behaviour |
|---|---|
| Fleet, new work | Nothing new is sent. Chats waiting in line stay, and say why |
| Fleet, running reply | It finishes where it is |
| Fleet, this computer | It withdraws from the list, and remembers that it was shared so going back up resumes it |
| Fleet on your own server | Stays. Free includes it for customers too |
| Sync | Stops sending. Data here and in the cloud is kept |
| Relay | The app asks for no new ticket. When its connections close is [open](#open-decision-when-relay-closes) |
| Cloud machines | Stopped by the sweep, since Free has no hours |
| Organizations | Membership and data stay. Changes that need a paid plan are refused |
| Shared files | Stay readable. Editing by others and editing together stop, because they depend on the owner's plan |
| Over the lower plan's quota | New writes are refused. Nothing is deleted |

### Open decision: when Relay closes

Not decided; it blocks step 3 only. Today a downgrade takes effect within a ticket's life (6 hours, see [Relay](nekko-cloud-relay.md)), which in practice is 3 to 6 hours because tickets renew halfway.

- **Proposed:** for everyone, the app closes its Relay connections once running replies that use them have finished, and never later than the ticket's end. The person is told why, and that Tailscale or their own server still connects a phone on Free.
- **Alternative:** keep today's 6 hours for everyone, admins included.

Either way customers and admins get the same behaviour, and the service does not revoke tickets: an old or modified app can use one until it runs out.

**Machines are not deleted while an admin previews Free.** A stopped machine is normally deleted after 7 unused days, and an admin testing Free should not lose one. The same holds for 7 days after any switch, so the machine is still there on the way back to Pro. This exception is for admins only.

### Other devices

The plan belongs to the account, so it changes on every device. The device that switched tells the others through the account channel before closing its own connection. A device that missed it follows at its next account read (every 10 minutes). The service enforces the new plan at once in either case.

## Billing

- Checkout and trial start answer 409 `admin-account` for an admin, whatever plan is chosen, so nobody pays by mistake.
- An admin who already has a subscription can still open the portal and cancel it. The switch does not change or cancel it.
- No billing email or notice follows from a switch.
- Admins are left out of referral credit.

The switch does not exercise checkout, renewals or coupons. Those are tested with Stripe in test mode, including a 100% and a 10% coupon; neither has been run yet.

## Plan numbers

Separate work, after the switch. The dashboard can filter users by plan today, but its overview has no numbers per plan. It should show accounts per billed plan, new subscriptions, trials and cancellations. Admins are excluded and never counted by chosen plan. A change to how it counts belongs in [team-dashboard.md](team-dashboard.md).

## Acceptance criteria

- Each of the three admin conditions, missing alone, gives no switch, a 404 from the route and the billed plan.
- Setting `NEKKO_ADMIN_EMAILS` or `NEKKO_STAFF_EMAILS` makes nobody an admin.
- For each plan, an admin and a customer get the same answer from every route with a plan gate.
- A Stripe event for an admin changes the billed plan only.
- Switching Pro to Free with a Fleet reply running: the reply finishes, nothing new starts, the computer leaves the list. Switching back restores sharing.
- A second signed-in device follows without a restart.
- Going Free and back to Pro loses no chat, file, organization, share or machine.
- Every switch has an audit row.
- Desktop, iOS and Android show the switch to admins only.

## Order of work

1. Admin rule, role migration, route to add a member, removal of `NEKKO_ADMIN_EMAILS`.
2. Effective plan on the service, the switch's route and audit, checkout refusal.
3. Downgrade behaviour and removal of the team bypass. It comes after 1 and 2, so the team does not lose Relay in between.
4. The switch on desktop, then iOS and Android, from an approved design.
5. Plan numbers.

## To settle while building

- Whether an open live-editing room closes when the owner's plan drops, or only refuses new people.
- Whether organization owners on Free should block anything for other members. The proposal is no.
- Which phone features keep a paid state in memory and need to drop it.
