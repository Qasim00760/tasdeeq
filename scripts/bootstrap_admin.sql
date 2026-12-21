-- After migrations, paste into the Supabase SQL Editor as project owner.
-- Replace the placeholder with the confirmed user's UUID from Authentication > Users.
DO $$
DECLARE
    admin_id uuid := 'REPLACE_WITH_USER_UUID';
    workspace uuid;
BEGIN
    PERFORM 1 FROM auth.users WHERE id = admin_id AND email_confirmed_at IS NOT NULL FOR UPDATE;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'Confirm the email in Supabase Auth first';
    END IF;
    IF EXISTS (SELECT 1 FROM public.memberships WHERE actor = admin_id::text) THEN
        RAISE NOTICE 'User already has a membership. No changes made.';
        RETURN;
    END IF;
    INSERT INTO public.organizations(name) VALUES ('My workspace') RETURNING id INTO workspace;
    INSERT INTO public.memberships(organization_id, actor, label, role)
        VALUES (workspace, admin_id::text, 'Administrator', 'admin');
END $$;
