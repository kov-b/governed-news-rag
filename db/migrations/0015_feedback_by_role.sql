-- A question can say as much as a document. So feedback follows the same rule as documents: one's own company, and
-- only from the roles that one may read. Until now every employee could list the questions of all colleagues.

DROP POLICY IF EXISTS feedback_reader_tenant ON feedback;
CREATE POLICY feedback_reader_tenant ON feedback
    FOR SELECT TO app_reader
    USING (
        tenant_id = NULLIF(current_setting('app.tenant_id', true), '')
        AND role = ANY(
            string_to_array(
                COALESCE(NULLIF(current_setting('app.allowed_roles', true), ''), ''),
                ','
            )
        )
    );
