---extract_issns

EXPORT DATA OPTIONS(
 uri='gs://userdb_carolina_pradier/oa_ojs_sample_ref_filter_issns_*.parquet',
 format='PARQUET',
 overwrite=true) AS
SELECT ojs_ids.id AS work_id,s.issn, s.country_code
FROM `multiobs.userdb_carolina_pradier.ojs_oa_sample_ids_ref_filter` AS ojs_ids
LEFT JOIN `multiobs.publicdb_openalex_2026_01_rm.works` AS w
  ON ojs_ids.id = w.id
LEFT JOIN `multiobs.publicdb_openalex_2026_01_rm.sources` AS s
  ON w.primary_source_id = s.id

 ---get field

EXPORT DATA OPTIONS(
 uri='gs://userdb_carolina_pradier/oa_ojs_sample_ref_filter_fields_*.parquet',
 format='PARQUET',
 overwrite=true) AS
 SELECT ojs_ids.id AS work_id, f.field
FROM `multiobs.userdb_carolina_pradier.ojs_oa_sample_ids_ref_filter` AS ojs_ids
LEFT JOIN `multiobs.userdb_carolina_pradier.openalex_main_field` AS f
  ON ojs_ids.id = f.id



EXPORT DATA OPTIONS(
 uri='gs://userdb_carolina_pradier/ojs_fields_*.parquet',
 format='PARQUET',
 overwrite=true) AS
 SELECT ojs_ids.openalex_id AS work_id, f.field
FROM `multiobs.userdb_carolina_pradier.oa_ojs_ids` AS ojs_ids
LEFT JOIN `multiobs.userdb_carolina_pradier.openalex_main_field` AS f
  ON ojs_ids.openalex_id = f.id


 ---get country 

EXPORT DATA OPTIONS(
 uri='gs://userdb_carolina_pradier/oa_ojs_sample_ref_filter_country_frac_*.parquet',
 format='PARQUET',
 overwrite=true) AS
with country_counts AS (
SELECT work_id, country, count(distinct author_id) as n_authors
FROM (
  SELECT w.id as work_id, 
         i.country, 
         wa.author_id,
         ---correct for multiple appearances of same author in same work
         ROW_NUMBER() OVER (PARTITION BY w.id, wa.author_id ORDER BY wa.author_id) as rn
  FROM `multiobs.publicdb_openalex_2026_01_rm.works` as w
  inner join `multiobs.userdb_carolina_pradier.ojs_oa_sample_ids_ref_filter` as ojs on w.id = ojs.id
  LEFT JOIN `multiobs.publicdb_openalex_2026_01_rm.works_authorships_affiliations` as wa on w.id = wa.work_id
  LEFT JOIN `multiobs.publicdb_openalex_2026_01_rm.institutions` AS i ON wa.institution_id = i.id
  WHERE i.country is not null and wa.author_id IS NOT NULL
) 
WHERE rn = 1
GROUP BY work_id, country
), 
total_country_counts AS (
 SELECT work_id, sum(n_authors) as total_authors
 FROM country_counts
 GROUP BY work_id
)
SELECT cc.work_id, cc.country, 
cc.n_authors/tcc.total_authors  as frac_contrib
FROM country_counts cc
LEFT JOIN total_country_counts tcc ON cc.work_id = tcc.work_id



 ---get journal country for all openalex works that meet our criteria (for comparison with ojs sample)

EXPORT DATA OPTIONS(
 uri='gs://userdb_carolina_pradier/oa_ref_filter_country_issns_*.parquet',
 format='PARQUET',
 overwrite=true) AS
SELECT w.id AS work_id,s.issn, s.country_code
FROM `multiobs.publicdb_openalex_2026_01_rm.works` AS w
LEFT JOIN `multiobs.publicdb_openalex_2026_01_rm.sources` AS s
  ON w.primary_source_id = s.id
left join `multiobs.publicdb_openalex_2026_01_rm.works_inverted_abstracts` AS wa
    ON w.id = wa.id
WHERE
    w.type = 'article'
    AND w.title IS NOT NULL
    AND wa.abstract_inverted_index IS NOT NULL
    AND SAFE_CAST(w.publication_year AS INT64) >= 2000
    AND SAFE_CAST(w.publication_year AS INT64) <= 2024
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


 ---get field composition for all openalex works that meet our criteria (for comparison with ojs sample)

EXPORT DATA OPTIONS(
 uri='gs://userdb_carolina_pradier/oa_ref_filter_field_comp_*.parquet',
 format='PARQUET',
 overwrite=true) AS
SELECT count(distinct w.id) AS work_id, f.field, w.publication_year
FROM `multiobs.publicdb_openalex_2026_01_rm.works` AS w
left join `multiobs.publicdb_openalex_2026_01_rm.works_inverted_abstracts` AS wa
    ON w.id = wa.id
LEFT JOIN `multiobs.userdb_carolina_pradier.openalex_main_field` AS f
  ON w.id = f.id
WHERE
    w.type = 'article'
    AND w.title IS NOT NULL
    AND wa.abstract_inverted_index IS NOT NULL
    AND SAFE_CAST(w.publication_year AS INT64) >= 2000
    AND SAFE_CAST(w.publication_year AS INT64) <= 2024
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
group by f.field, w.publication_year


 ---get language composition for all openalex works that meet our criteria (for comparison with ojs sample)

EXPORT DATA OPTIONS(
 uri='gs://userdb_carolina_pradier/oa_ref_filter_lang_comp_*.parquet',
 format='PARQUET',
 overwrite=true) AS
SELECT count(distinct w.id) AS work_id, w.language, w.publication_year
FROM `multiobs.publicdb_openalex_2026_01_rm.works` AS w
left join `multiobs.publicdb_openalex_2026_01_rm.works_inverted_abstracts` AS wa
    ON w.id = wa.id
WHERE
    w.type = 'article'
    AND w.title IS NOT NULL
    AND wa.abstract_inverted_index IS NOT NULL
    AND SAFE_CAST(w.publication_year AS INT64) >= 2000
    AND SAFE_CAST(w.publication_year AS INT64) <= 2024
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
group by w.language, w.publication_year