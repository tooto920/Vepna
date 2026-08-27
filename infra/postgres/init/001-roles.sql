-- Development-only roles. Production credentials must come from a secret
-- manager and must never be copied from this file.
CREATE ROLE vepna_app LOGIN PASSWORD 'vepna_app_dev' NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT;
CREATE ROLE vepna_retain LOGIN PASSWORD 'vepna_retain_dev' NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT;

-- The bootstrap user is only a migration owner in this development stack;
-- remove default superuser and role-creation privileges before the API starts.
DO $$
BEGIN
  EXECUTE format(
    'ALTER ROLE %I NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE',
    current_user
  );
END
$$;
GRANT CONNECT ON DATABASE vepna TO vepna_app, vepna_retain;
