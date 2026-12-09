-- FindMyThings AI — PostgreSQL Bootstrap Script (Member 2)
-- Run as a PostgreSQL superuser before executing `alembic upgrade head`.

-- 1. Create database (run from psql connected to 'postgres' DB):
-- CREATE DATABASE findmythings;

-- 2. Enable UUID extension inside the 'findmythings' database:
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";
CREATE EXTENSION IF NOT EXISTS "pgcrypto";

-- 3. Apply full relational schema via Alembic:
--    alembic upgrade head
--
-- Tables created by Alembic revision 0001_initial_schema:
--   - users
--   - revoked_tokens
--   - households
--   - household_members (UNIQUE household_id, user_id; role CHECK)
--   - locations (self-referencing parent_id hierarchy)
--   - objects (household-isolated inventory + OCR metadata)
--   - object_images (Supabase Storage paths & URLs; zero binary blobs)
--   - location_observations (append-only temporal history)
--   - search_events (text/image/voice/ocr query log)
--   - object_associations (evidence-based co-location & co-search graph)
