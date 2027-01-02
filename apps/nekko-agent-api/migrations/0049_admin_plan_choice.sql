-- The plan an admin chose to use (spec/platform/admin-plan-switch.md). Null: none chosen, so Pro.
-- Kept apart from users.plan, which billing writes. Counts only while the account is an admin.
alter table staff_members
  add column preview_plan text check (preview_plan in ('free', 'pro', 'team')),
  add column preview_plan_at timestamptz;
