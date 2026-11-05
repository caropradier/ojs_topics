---two samples: with and without reference filters

EXPORT DATA OPTIONS(
 uri='gs://userdb_carolina_pradier/openalex_ojs_sample_reference_filter_*.parquet',
 format='PARQUET',
 overwrite=true) AS
WITH random_work_ids AS (
  SELECT w.id, w.title, w.publication_year
  FROM `multiobs.publicdb_openalex_2026_01_rm.works` AS w
  left join `multiobs.publicdb_openalex_2026_01_rm.works_inverted_abstracts` AS wa
    ON w.id = wa.id
  WHERE
    w.type = 'article'
    AND w.title IS NOT NULL
    AND wa.abstract_inverted_index IS NOT NULL
    AND SAFE_CAST(w.publication_year AS INT64) >= 2000
    AND w.primary_source_id IS NOT NULL
    ---remove articles in ojs
    AND w.id NOT IN (
      SELECT openalex_id
      FROM `multiobs.userdb_carolina_pradier.oa_ojs_ids`
        )
    ---has references filter (for decent quality)
    AND w.id IN (
      SELECT work_id
      FROM `multiobs.publicdb_openalex_2026_01_rm.works_referenced_works`
        )
    AND MOD(ABS(FARM_FINGERPRINT(CONCAT(w.id, 'myseed2024'))), 100) < 50
  LIMIT 30000000 ----higher number because the abstract filter will reduce the final count
),
primary_topic AS (
  SELECT
    wt.work_id,
    wt.topic_id,
    wt.score,
    t.display_name,
    t.domain,
    ROW_NUMBER() OVER (PARTITION BY wt.work_id ORDER BY wt.score DESC) AS rn
  FROM `multiobs.publicdb_openalex_2026_01_rm.works_topics` wt
  JOIN `multiobs.publicdb_openalex_2026_01_rm.topics` t
    ON wt.topic_id = t.id
  WHERE wt.work_id IN (SELECT id FROM random_work_ids)
),
legible_abstract AS (
  SELECT
    rw.id,
    (
      SELECT STRING_AGG(word, ' ' ORDER BY position)
      FROM (
        SELECT
          REGEXP_EXTRACT(kv, r'"([^"]+)":\[[^\]]+\]') AS word,
          position
        FROM UNNEST(REGEXP_EXTRACT_ALL(wa.abstract_inverted_index, r'"[^"]+":\[[^\]]+\]')) AS kv
        WITH OFFSET AS position
      )
    ) AS abstract
  FROM random_work_ids AS rw
  LEFT JOIN `multiobs.publicdb_openalex_2026_01_rm.works_inverted_abstracts` AS wa
    ON rw.id = wa.id
  WHERE wa.abstract_inverted_index IS NOT NULL
)
SELECT 
  rw.id, 
  rw.title, 
  la.abstract, 
  pt.domain, 
  rw.publication_year
FROM random_work_ids AS rw
LEFT JOIN primary_topic pt
  ON rw.id = pt.work_id AND pt.rn = 1
LEFT JOIN legible_abstract AS la
  ON rw.id = la.id
WHERE la.abstract IS NOT NULL


EXPORT DATA OPTIONS(
 uri='gs://userdb_carolina_pradier/openalex_ojs_sample_no_reference_filter_*.parquet',
 format='PARQUET',
 overwrite=true) AS
WITH random_work_ids AS (
  SELECT w.id, w.title, w.publication_year
  FROM `multiobs.publicdb_openalex_2026_01_rm.works` AS w
  left join `multiobs.publicdb_openalex_2026_01_rm.works_inverted_abstracts` AS wa
    ON w.id = wa.id
  WHERE
    w.type = 'article'
    AND w.title IS NOT NULL
    AND wa.abstract_inverted_index IS NOT NULL
    AND SAFE_CAST(w.publication_year AS INT64) >= 2000
    AND w.primary_source_id IS NOT NULL
    ---remove articles in ojs
    AND w.id NOT IN (
      SELECT openalex_id
      FROM `multiobs.userdb_carolina_pradier.oa_ojs_ids`
        )
    AND MOD(ABS(FARM_FINGERPRINT(CONCAT(w.id, 'myseed2024'))), 100) < 50
  LIMIT 30000000 ----higher number because the abstract filter will reduce the final count
),
primary_topic AS (
  SELECT
    wt.work_id,
    wt.topic_id,
    wt.score,
    t.display_name,
    t.domain,
    ROW_NUMBER() OVER (PARTITION BY wt.work_id ORDER BY wt.score DESC) AS rn
  FROM `multiobs.publicdb_openalex_2026_01_rm.works_topics` wt
  JOIN `multiobs.publicdb_openalex_2026_01_rm.topics` t
    ON wt.topic_id = t.id
  WHERE wt.work_id IN (SELECT id FROM random_work_ids)
),
legible_abstract AS (
  SELECT
    rw.id,
    (
      SELECT STRING_AGG(word, ' ' ORDER BY position)
      FROM (
        SELECT
          REGEXP_EXTRACT(kv, r'"([^"]+)":\[[^\]]+\]') AS word,
          position
        FROM UNNEST(REGEXP_EXTRACT_ALL(wa.abstract_inverted_index, r'"[^"]+":\[[^\]]+\]')) AS kv
        WITH OFFSET AS position
      )
    ) AS abstract
  FROM random_work_ids AS rw
  LEFT JOIN `multiobs.publicdb_openalex_2026_01_rm.works_inverted_abstracts` AS wa
    ON rw.id = wa.id
  WHERE wa.abstract_inverted_index IS NOT NULL
)
SELECT 
  rw.id, 
  rw.title, 
  la.abstract, 
  pt.domain, 
  rw.publication_year
FROM random_work_ids AS rw
LEFT JOIN primary_topic pt
  ON rw.id = pt.work_id AND pt.rn = 1
LEFT JOIN legible_abstract AS la
  ON rw.id = la.id
WHERE la.abstract IS NOT NULL

---terminal
-- gcloud init
--gsutil -m cp -rn gs://userdb_carolina_pradier/ ~/Downloads/   
--gsutil -m rm 'gs://userdb_carolina_pradier/*.parquet'