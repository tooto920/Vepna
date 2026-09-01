#!/bin/sh
set -eu

: "${VEPNA_MIGRATE_DB_PASSWORD:?VEPNA_MIGRATE_DB_PASSWORD is required}"
: "${VEPNA_APP_DB_PASSWORD:?VEPNA_APP_DB_PASSWORD is required}"
: "${VEPNA_RETAIN_DB_PASSWORD:?VEPNA_RETAIN_DB_PASSWORD is required}"

psql --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" \
  --set=ON_ERROR_STOP=1 \
  --set=db_name="$POSTGRES_DB" \
  --set=migrate_password="$VEPNA_MIGRATE_DB_PASSWORD" \
  --set=app_password="$VEPNA_APP_DB_PASSWORD" \
  --set=retain_password="$VEPNA_RETAIN_DB_PASSWORD" <<'SQL'
CREATE ROLE vepna_migrate LOGIN PASSWORD :'migrate_password'
  NOSUPERUSER BYPASSRLS NOCREATEDB NOCREATEROLE NOINHERIT;
CREATE ROLE vepna_app LOGIN PASSWORD :'app_password'
  NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE NOINHERIT;
CREATE ROLE vepna_retain LOGIN PASSWORD :'retain_password'
  NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE NOINHERIT;

-- The entrypoint bootstrap superuser never leaves the PostgreSQL container.
-- Alembic gets a separate owner role; BYPASSRLS is required for schema/data
-- migrations and deterministic integration fixture cleanup. The API never
-- receives these credentials and always connects as NOBYPASSRLS vepna_app.
ALTER DATABASE :"db_name" OWNER TO vepna_migrate;
GRANT CONNECT ON DATABASE :"db_name" TO vepna_migrate, vepna_app, vepna_retain;
SQL
