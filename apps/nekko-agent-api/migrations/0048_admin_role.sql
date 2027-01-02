-- The admin role for the accounts on ADMIN_EMAILS (src/admins.ts) that exist with a
-- proven email. The list in code is what allows an admin; this only gives the role.
-- Someone who has not signed in yet is added later by an admin (POST /v1/staff/members).
insert into staff_members (user_id, role)
select id, 'admin' from users
 where email_verified
   and lower(email) in ('philip@nekkolabs.com', 'davide@nekkolabs.com', 'travis@nekkolabs.com', 'matt@nekkolabs.com')
on conflict (user_id) do update set role = 'admin', updated_at = now();
