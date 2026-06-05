-- 01_init.sql — Run once at postgres container initialization.
-- Mounted from ./infra/postgres-init into /docker-entrypoint-initdb.d/ (dev)
-- and from infra/postgres-init/ via the Quadlet volume bind (prod).

CREATE EXTENSION IF NOT EXISTS "uuid-ossp";
CREATE EXTENSION IF NOT EXISTS "pg_trgm";
