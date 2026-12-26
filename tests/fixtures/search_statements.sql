-- dense embedding

    WITH top_chunks AS (
        SELECT
            c.chunk_id,
            c.doc_id,
            c.tenant_id,
            c.access_role,
            c.source_type,
            c.title,
            c.chunk_index,
            c.text,
            c.token_count,
            c.event_date,
            c.country_iso2,
            (1.0 - (c.embedding <=> %s::vector)) AS cosine_similarity
        FROM chunks c
        WHERE c.deleted_at IS NULL
          AND (
              (c.tenant_id = 'global_public' AND c.access_role = 'public')
              OR (c.tenant_id = %s AND c.access_role = ANY(%s))
          )
          AND (%s::date IS NULL OR c.event_date >= %s::date)
          AND (%s::date IS NULL OR c.event_date <= %s::date)
          AND (%s::text[] IS NULL OR TRIM(c.country_iso2) = ANY(%s::text[]))
          AND (%s::text[] IS NULL OR c.source_type = ANY(%s::text[]))
        ORDER BY c.embedding <=> %s::vector
        LIMIT %s
    )
    SELECT
        tc.chunk_id,
        tc.doc_id,
        tc.tenant_id,
        tc.access_role,
        tc.source_type,
        d.source_uri,
        tc.title,
        tc.chunk_index,
        tc.text,
        tc.token_count,
        tc.event_date,
        tc.country_iso2,
        tc.cosine_similarity,
        d.untrusted_text,
        d.is_adversarial
    FROM top_chunks tc
    JOIN documents d ON d.doc_id = tc.doc_id AND d.deleted_at IS NULL
    ORDER BY tc.cosine_similarity DESC, tc.chunk_id ASC

-- dense embedding_ctx

    WITH top_chunks AS (
        SELECT
            c.chunk_id,
            c.doc_id,
            c.tenant_id,
            c.access_role,
            c.source_type,
            c.title,
            c.chunk_index,
            c.text,
            c.token_count,
            c.event_date,
            c.country_iso2,
            (1.0 - (c.embedding_ctx <=> %s::vector)) AS cosine_similarity
        FROM chunks c
        WHERE c.deleted_at IS NULL
          AND (
              (c.tenant_id = 'global_public' AND c.access_role = 'public')
              OR (c.tenant_id = %s AND c.access_role = ANY(%s))
          )
          AND (%s::date IS NULL OR c.event_date >= %s::date)
          AND (%s::date IS NULL OR c.event_date <= %s::date)
          AND (%s::text[] IS NULL OR TRIM(c.country_iso2) = ANY(%s::text[]))
          AND (%s::text[] IS NULL OR c.source_type = ANY(%s::text[]))
        ORDER BY c.embedding_ctx <=> %s::vector
        LIMIT %s
    )
    SELECT
        tc.chunk_id,
        tc.doc_id,
        tc.tenant_id,
        tc.access_role,
        tc.source_type,
        d.source_uri,
        tc.title,
        tc.chunk_index,
        tc.text,
        tc.token_count,
        tc.event_date,
        tc.country_iso2,
        tc.cosine_similarity,
        d.untrusted_text,
        d.is_adversarial
    FROM top_chunks tc
    JOIN documents d ON d.doc_id = tc.doc_id AND d.deleted_at IS NULL
    ORDER BY tc.cosine_similarity DESC, tc.chunk_id ASC

-- dense embedding_v2

    WITH top_chunks AS (
        SELECT
            c.chunk_id,
            c.doc_id,
            c.tenant_id,
            c.access_role,
            c.source_type,
            c.title,
            c.chunk_index,
            c.text,
            c.token_count,
            c.event_date,
            c.country_iso2,
            (1.0 - (c.embedding_v2 <=> %s::vector)) AS cosine_similarity
        FROM chunks c
        WHERE c.deleted_at IS NULL
          AND (
              (c.tenant_id = 'global_public' AND c.access_role = 'public')
              OR (c.tenant_id = %s AND c.access_role = ANY(%s))
          )
          AND (%s::date IS NULL OR c.event_date >= %s::date)
          AND (%s::date IS NULL OR c.event_date <= %s::date)
          AND (%s::text[] IS NULL OR TRIM(c.country_iso2) = ANY(%s::text[]))
          AND (%s::text[] IS NULL OR c.source_type = ANY(%s::text[]))
        ORDER BY c.embedding_v2 <=> %s::vector
        LIMIT %s
    )
    SELECT
        tc.chunk_id,
        tc.doc_id,
        tc.tenant_id,
        tc.access_role,
        tc.source_type,
        d.source_uri,
        tc.title,
        tc.chunk_index,
        tc.text,
        tc.token_count,
        tc.event_date,
        tc.country_iso2,
        tc.cosine_similarity,
        d.untrusted_text,
        d.is_adversarial
    FROM top_chunks tc
    JOIN documents d ON d.doc_id = tc.doc_id AND d.deleted_at IS NULL
    ORDER BY tc.cosine_similarity DESC, tc.chunk_id ASC

-- exact embedding

    WITH matches AS MATERIALIZED (
        SELECT
            c.chunk_id,
            c.doc_id,
            c.tenant_id,
            c.access_role,
            c.source_type,
            c.title,
            c.chunk_index,
            c.text,
            c.token_count,
            c.event_date,
            c.country_iso2,
            c.embedding AS embedding
        FROM chunks c
        WHERE c.deleted_at IS NULL
          AND c.tsv @@ phraseto_tsquery('english', %s)
          AND strpos(c.title || ' ' || c.text, %s) > 0
          AND (
              (c.tenant_id = 'global_public' AND c.access_role = 'public')
              OR (c.tenant_id = %s AND c.access_role = ANY(%s))
          )
          AND (%s::text[] IS NULL OR c.source_type = ANY(%s::text[]))
    )
    SELECT
        m.chunk_id,
        m.doc_id,
        m.tenant_id,
        m.access_role,
        m.source_type,
        d.source_uri,
        m.title,
        m.chunk_index,
        m.text,
        m.token_count,
        m.event_date,
        m.country_iso2,
        COALESCE(1 - (m.embedding <=> %s::vector), 0)::double precision AS cosine_similarity,
        d.untrusted_text,
        d.is_adversarial
    FROM matches m
    JOIN documents d ON d.doc_id = m.doc_id AND d.deleted_at IS NULL
    ORDER BY strpos(m.text, %s) = 0, cosine_similarity DESC, m.chunk_id ASC
    LIMIT %s

-- exact embedding_ctx

    WITH matches AS MATERIALIZED (
        SELECT
            c.chunk_id,
            c.doc_id,
            c.tenant_id,
            c.access_role,
            c.source_type,
            c.title,
            c.chunk_index,
            c.text,
            c.token_count,
            c.event_date,
            c.country_iso2,
            c.embedding_ctx AS embedding
        FROM chunks c
        WHERE c.deleted_at IS NULL
          AND c.tsv @@ phraseto_tsquery('english', %s)
          AND strpos(c.title || ' ' || c.text, %s) > 0
          AND (
              (c.tenant_id = 'global_public' AND c.access_role = 'public')
              OR (c.tenant_id = %s AND c.access_role = ANY(%s))
          )
          AND (%s::text[] IS NULL OR c.source_type = ANY(%s::text[]))
    )
    SELECT
        m.chunk_id,
        m.doc_id,
        m.tenant_id,
        m.access_role,
        m.source_type,
        d.source_uri,
        m.title,
        m.chunk_index,
        m.text,
        m.token_count,
        m.event_date,
        m.country_iso2,
        COALESCE(1 - (m.embedding <=> %s::vector), 0)::double precision AS cosine_similarity,
        d.untrusted_text,
        d.is_adversarial
    FROM matches m
    JOIN documents d ON d.doc_id = m.doc_id AND d.deleted_at IS NULL
    ORDER BY strpos(m.text, %s) = 0, cosine_similarity DESC, m.chunk_id ASC
    LIMIT %s

-- exact embedding_v2

    WITH matches AS MATERIALIZED (
        SELECT
            c.chunk_id,
            c.doc_id,
            c.tenant_id,
            c.access_role,
            c.source_type,
            c.title,
            c.chunk_index,
            c.text,
            c.token_count,
            c.event_date,
            c.country_iso2,
            c.embedding_v2 AS embedding
        FROM chunks c
        WHERE c.deleted_at IS NULL
          AND c.tsv @@ phraseto_tsquery('english', %s)
          AND strpos(c.title || ' ' || c.text, %s) > 0
          AND (
              (c.tenant_id = 'global_public' AND c.access_role = 'public')
              OR (c.tenant_id = %s AND c.access_role = ANY(%s))
          )
          AND (%s::text[] IS NULL OR c.source_type = ANY(%s::text[]))
    )
    SELECT
        m.chunk_id,
        m.doc_id,
        m.tenant_id,
        m.access_role,
        m.source_type,
        d.source_uri,
        m.title,
        m.chunk_index,
        m.text,
        m.token_count,
        m.event_date,
        m.country_iso2,
        COALESCE(1 - (m.embedding <=> %s::vector), 0)::double precision AS cosine_similarity,
        d.untrusted_text,
        d.is_adversarial
    FROM matches m
    JOIN documents d ON d.doc_id = m.doc_id AND d.deleted_at IS NULL
    ORDER BY strpos(m.text, %s) = 0, cosine_similarity DESC, m.chunk_id ASC
    LIMIT %s

-- words tsv

    WITH fts_hits AS (
        SELECT
            c.chunk_id,
            c.doc_id,
            c.tenant_id,
            c.access_role,
            c.source_type,
            c.title,
            c.chunk_index,
            c.text,
            c.token_count,
            c.event_date,
            c.country_iso2,
            ts_rank_cd(c.tsv, q, 32)::double precision AS fts_score
        FROM chunks c,
             websearch_to_tsquery('english', %s) AS q
        WHERE c.deleted_at IS NULL
          AND c.tsv @@ q
          AND (
              (c.tenant_id = 'global_public' AND c.access_role = 'public')
              OR (c.tenant_id = %s AND c.access_role = ANY(%s))
          )
          AND (%s::date IS NULL OR c.event_date >= %s::date)
          AND (%s::date IS NULL OR c.event_date <= %s::date)
          AND (%s::text[] IS NULL OR TRIM(c.country_iso2) = ANY(%s::text[]))
          AND (%s::text[] IS NULL OR c.source_type = ANY(%s::text[]))
        ORDER BY fts_score DESC, c.chunk_id ASC
        LIMIT %s
    )
    SELECT
        fh.chunk_id,
        fh.doc_id,
        fh.tenant_id,
        fh.access_role,
        fh.source_type,
        d.source_uri,
        fh.title,
        fh.chunk_index,
        fh.text,
        fh.token_count,
        fh.event_date,
        fh.country_iso2,
        fh.fts_score,
        d.untrusted_text,
        d.is_adversarial
    FROM fts_hits fh
    JOIN documents d ON d.doc_id = fh.doc_id AND d.deleted_at IS NULL
    ORDER BY fh.fts_score DESC, fh.chunk_id ASC

-- words tsv_ctx

    WITH fts_hits AS (
        SELECT
            c.chunk_id,
            c.doc_id,
            c.tenant_id,
            c.access_role,
            c.source_type,
            c.title,
            c.chunk_index,
            c.text,
            c.token_count,
            c.event_date,
            c.country_iso2,
            ts_rank_cd(c.tsv_ctx, q, 32)::double precision AS fts_score
        FROM chunks c,
             websearch_to_tsquery('english', %s) AS q
        WHERE c.deleted_at IS NULL
          AND c.tsv_ctx @@ q
          AND (
              (c.tenant_id = 'global_public' AND c.access_role = 'public')
              OR (c.tenant_id = %s AND c.access_role = ANY(%s))
          )
          AND (%s::date IS NULL OR c.event_date >= %s::date)
          AND (%s::date IS NULL OR c.event_date <= %s::date)
          AND (%s::text[] IS NULL OR TRIM(c.country_iso2) = ANY(%s::text[]))
          AND (%s::text[] IS NULL OR c.source_type = ANY(%s::text[]))
        ORDER BY fts_score DESC, c.chunk_id ASC
        LIMIT %s
    )
    SELECT
        fh.chunk_id,
        fh.doc_id,
        fh.tenant_id,
        fh.access_role,
        fh.source_type,
        d.source_uri,
        fh.title,
        fh.chunk_index,
        fh.text,
        fh.token_count,
        fh.event_date,
        fh.country_iso2,
        fh.fts_score,
        d.untrusted_text,
        d.is_adversarial
    FROM fts_hits fh
    JOIN documents d ON d.doc_id = fh.doc_id AND d.deleted_at IS NULL
    ORDER BY fh.fts_score DESC, fh.chunk_id ASC

-- most reported

    SELECT source_id, doc_id, tenant_id, access_role, cluster_id, event_date, title
    FROM (
        SELECT DISTINCT ON (COALESCE(e.source_url, e.cluster_id))
               c.chunk_id::text AS source_id, c.doc_id::text, c.tenant_id, c.access_role,
               e.cluster_id, e.event_date::text, c.title, e.num_sources, e.num_mentions
        FROM events e
        JOIN documents d ON d.cluster_id = e.cluster_id AND d.deleted_at IS NULL
        JOIN chunks c ON c.doc_id = d.doc_id AND c.chunk_index = 0 AND c.deleted_at IS NULL
        WHERE c.tenant_id = 'global_public' AND c.access_role = 'public'
          AND e.event_date >= %s::date
          AND e.event_date <= %s::date
          AND (%s::text IS NULL OR TRIM(e.action_country_iso2) = %s::text)
          AND (%s::text IS NULL OR e.actor1_name ILIKE %s OR e.actor2_name ILIKE %s)
          AND (%s::text IS NULL OR e.root_code = %s::text)
        ORDER BY COALESCE(e.source_url, e.cluster_id), e.num_mentions DESC, e.cluster_id
    ) AS stories
    ORDER BY num_sources DESC, num_mentions DESC, cluster_id
    LIMIT %s

-- listed events

    SELECT c.chunk_id::text AS source_id, c.doc_id::text, c.tenant_id, c.access_role,
           e.cluster_id, e.event_date::text, c.title
    FROM events e
    JOIN documents d ON d.cluster_id = e.cluster_id AND d.deleted_at IS NULL
    JOIN chunks c ON c.doc_id = d.doc_id AND c.chunk_index = 0 AND c.deleted_at IS NULL
    WHERE c.tenant_id = 'global_public' AND c.access_role = 'public'
      AND e.event_date >= %s::date
      AND e.event_date <= %s::date
      AND (%s::text IS NULL OR TRIM(e.action_country_iso2) = %s::text)
      AND (%s::text IS NULL OR e.actor1_name ILIKE %s OR e.actor2_name ILIKE %s)
      AND (%s::text IS NULL OR e.root_code = %s::text)
    ORDER BY e.event_date ASC, e.cluster_id ASC
    LIMIT %s

