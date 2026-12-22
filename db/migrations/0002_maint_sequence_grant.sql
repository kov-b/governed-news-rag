-- Grant SELECT on sequences to app_maint so pg_dump snapshots work cleanly.
GRANT SELECT ON ALL SEQUENCES IN SCHEMA public TO app_maint;
