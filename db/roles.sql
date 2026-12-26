-- Least-privilege database roles and databases for this app.
-- Executed by db/init_db.sh with psql variables for passwords.

SELECT format('CREATE ROLE app_owner WITH LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS PASSWORD %L', :'app_owner_password')
WHERE NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'app_owner')\gexec

SELECT format('CREATE ROLE app_writer WITH LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS PASSWORD %L', :'app_writer_password')
WHERE NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'app_writer')\gexec

SELECT format('CREATE ROLE app_reader WITH LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS PASSWORD %L', :'app_reader_password')
WHERE NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'app_reader')\gexec

SELECT format('CREATE ROLE app_checkpoint WITH LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS PASSWORD %L', :'app_checkpoint_password')
WHERE NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'app_checkpoint')\gexec

SELECT format('CREATE ROLE app_auditor WITH LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS PASSWORD %L', :'app_auditor_password')
WHERE NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'app_auditor')\gexec

SELECT format('CREATE ROLE app_maint WITH LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE BYPASSRLS PASSWORD %L', :'app_maint_password')
WHERE NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'app_maint')\gexec

SELECT 'CREATE DATABASE gdelt_rag_live OWNER app_owner'
WHERE NOT EXISTS (SELECT 1 FROM pg_database WHERE datname = 'gdelt_rag_live')\gexec

SELECT 'CREATE DATABASE gdelt_rag_eval OWNER app_owner'
WHERE NOT EXISTS (SELECT 1 FROM pg_database WHERE datname = 'gdelt_rag_eval')\gexec

\connect gdelt_rag_live
CREATE EXTENSION IF NOT EXISTS vector;
-- Row security makes PostgreSQL check who may read a row before it runs any function on it that could give
-- something away. Whether a text has a word in it says yes or no and nothing else, to somebody whose search
-- names the same rule about access itself. Vouched for here, or every search by words reads all the news
-- (docs/SCALING.md). Only a superuser may say so: a managed database goes without, and is slower.
ALTER FUNCTION pg_catalog.ts_match_vq(tsvector, tsquery) LEAKPROOF;
ALTER SCHEMA public OWNER TO app_owner;
REVOKE CREATE ON SCHEMA public FROM PUBLIC;
GRANT CONNECT ON DATABASE gdelt_rag_live TO app_writer, app_reader, app_checkpoint, app_auditor, app_maint;
GRANT USAGE ON SCHEMA public TO app_writer, app_reader, app_checkpoint, app_auditor, app_maint;
GRANT CREATE ON SCHEMA public TO app_owner;
ALTER DEFAULT PRIVILEGES FOR ROLE app_owner IN SCHEMA public REVOKE ALL ON TABLES FROM PUBLIC;

\connect gdelt_rag_eval
CREATE EXTENSION IF NOT EXISTS vector;
ALTER FUNCTION pg_catalog.ts_match_vq(tsvector, tsquery) LEAKPROOF;
ALTER SCHEMA public OWNER TO app_owner;
REVOKE CREATE ON SCHEMA public FROM PUBLIC;
GRANT CONNECT ON DATABASE gdelt_rag_eval TO app_writer, app_reader, app_checkpoint, app_auditor, app_maint;
GRANT USAGE ON SCHEMA public TO app_writer, app_reader, app_checkpoint, app_auditor, app_maint;
GRANT CREATE ON SCHEMA public TO app_owner;
ALTER DEFAULT PRIVILEGES FOR ROLE app_owner IN SCHEMA public REVOKE ALL ON TABLES FROM PUBLIC;
