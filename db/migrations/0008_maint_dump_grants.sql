-- Grant SELECT across all schema tables & sequences so `app_maint` can run full `pg_dump` backups (§P7.4).
-- Executed by gdelt_intel.db.migrate as app_owner.

GRANT SELECT ON ALL TABLES IN SCHEMA public TO app_maint;
GRANT SELECT ON ALL SEQUENCES IN SCHEMA public TO app_maint;
