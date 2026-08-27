#!/bin/sh
set -eu

: "${VEPNA_APP_DB_PASSWORD:?VEPNA_APP_DB_PASSWORD is required}"
: "${VEPNA_RETAIN_DB_PASSWORD:?VEPNA_RETAIN_DB_PASSWORD is required}"

psql --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" \
  --set=ON_ERROR_STOP=1 \
  --set=db_name="$POSTGRES_DB" \
  --set=app_password="$VEPNA_APP_DB_PASSWORD" \
  --set=retain_password="$VEPNA_RETAIN_DB_PASSWORD" <<'SQL'
CREATE ROLE vepna_app LOGIN PASSWORD :'app_password'
  NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE NOINHERIT;
CREATE ROLE vepna_retain LOGIN PASSWORD :'retain_password'
  NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE NOINHERIT;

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
GRANT CONNECT ON DATABASE :"db_name" TO vepna_app, vepna_retain;
SQL
