#!/bin/bash
set -euo pipefail
: "${OPENMAIC_DB_USER:=openmaic}"
: "${OPENMAIC_DB_PASSWORD:?OPENMAIC_DB_PASSWORD doit être défini dans .env}"
psql --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" -v ON_ERROR_STOP=1 \
  --set=db_user="$OPENMAIC_DB_USER" --set=db_password="$OPENMAIC_DB_PASSWORD" <<'SQL'
SELECT format('CREATE ROLE %I LOGIN PASSWORD %L', :'db_user', :'db_password')
WHERE NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = :'db_user')\gexec
SELECT format('CREATE DATABASE %I OWNER %I ENCODING %L', 'openmaic', :'db_user', 'UTF8')
WHERE NOT EXISTS (SELECT 1 FROM pg_database WHERE datname = 'openmaic')\gexec
SQL
