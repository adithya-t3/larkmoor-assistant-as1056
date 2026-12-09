-- Company documents: parse the ten PDFs and cut them into chunks for the AI Search index.
-- ai_parse_document reads text and scanned pages alike (document 08 is a scan).
-- Chunking rule (round 5, Q3): one chunk per section within a page; each table is a chunk of
-- its own, kept whole. Every chunk starts with "document title, page N, section" so an answer
-- can cite where it came from. Page headers, footers and page numbers are left out.
-- ${documents_path} and ${reference_path} come from the pipeline configuration.

CREATE OR REFRESH MATERIALIZED VIEW ref_documents (
  CONSTRAINT title_present EXPECT (document_title IS NOT NULL) ON VIOLATION FAIL UPDATE
)
COMMENT 'The ten company documents: PDF file name and the title used when citing them, e.g. "02 Trade promotion policy". Titles match source_document in the other ref_ tables.'
AS SELECT document_file, document_title
FROM read_files('${reference_path}/ref_documents.csv', format => 'csv', header => true,
  schema => 'document_file STRING, document_title STRING');

-- ai_parse_document sometimes fails a page with a service-side error ("image decoding server is
-- not configured", 9 Dec), and a retry minutes later succeeds. So a PDF whose parse returns an
-- error is parsed again, up to three attempts, and the update fails only if all three fail.
-- A materialized view, so every run re-parses all ten and a bad parse is never kept: a streaming
-- table tried on 9 Dec stored three failed parses when the pipeline's own retry completed, and
-- would never have re-read those files.
CREATE OR REFRESH MATERIALIZED VIEW doc_parsed (
  CONSTRAINT parsed_without_error EXPECT (parse_error IS NULL) ON VIOLATION FAIL UPDATE
)
COMMENT 'One row per company PDF, parsed by ai_parse_document (version 2.0), with up to three attempts. The parse output is a VARIANT holding elements tagged with type and page.'
AS
WITH attempt1 AS (
  SELECT path, content, ai_parse_document(content, map('version', '2.0')) AS p1
  FROM read_files('${documents_path}', format => 'binaryFile', pathGlobFilter => '*.pdf')
),
attempt2 AS (
  SELECT path, content,
    CASE WHEN p1:error_status::string IS NULL THEN p1
         ELSE ai_parse_document(content, map('version', '2.0')) END AS p2
  FROM attempt1
),
attempt3 AS (
  SELECT path,
    CASE WHEN p2:error_status::string IS NULL THEN p2
         ELSE ai_parse_document(content, map('version', '2.0')) END AS parsed
  FROM attempt2
)
SELECT
  regexp_extract(path, '([^/]+)$', 1) AS document_file,
  parsed,
  parsed:error_status::string AS parse_error
FROM attempt3;

CREATE OR REFRESH MATERIALIZED VIEW doc_elements (
  CONSTRAINT document_is_known EXPECT (document_title IS NOT NULL) ON VIOLATION FAIL UPDATE
)
COMMENT 'One row per parsed element of a company document, in reading order. page is 1-based, as printed. element_type is title, section_header, text, table, footnote, page_header, page_footer or page_number.'
AS SELECT
  p.document_file,
  d.document_title,
  e.pos AS element_no,
  e.value:type::string AS element_type,
  e.value:bbox[0]:page_id::int + 1 AS page,
  e.value:content::string AS content
FROM doc_parsed p
LEFT JOIN ref_documents d USING (document_file),
LATERAL variant_explode(p.parsed:document:elements) AS e;

CREATE OR REFRESH MATERIALIZED VIEW doc_chunks (
  CONSTRAINT chunk_has_text EXPECT (length(chunk_text) > 0) ON VIOLATION FAIL UPDATE,
  CONSTRAINT chunk_cites_page EXPECT (source_page IS NOT NULL) ON VIOLATION FAIL UPDATE
)
COMMENT 'Searchable chunks of the company documents, the source of the AI Search index doc_chunks_index. One chunk per section within a page, and one per table. chunk_text starts with "document title, page N, section".'
TBLPROPERTIES ('delta.enableChangeDataFeed' = 'true')
AS
WITH body AS (
  SELECT *,
    -- A new section starts at every title or section header.
    count_if(element_type IN ('title', 'section_header'))
      OVER (PARTITION BY document_file ORDER BY element_no) AS section_no
  FROM doc_elements
  WHERE element_type NOT IN ('page_header', 'page_footer', 'page_number')
    AND trim(content) <> ''
),
labelled AS (
  SELECT *,
    first_value(CASE WHEN element_type IN ('title', 'section_header') THEN content END, true)
      OVER (PARTITION BY document_file, section_no ORDER BY element_no) AS section,
    -- Tables get their own chunk; everything else in the section shares one.
    CASE WHEN element_type = 'table' THEN element_no END AS table_element_no
  FROM body
),
grouped AS (
  SELECT
    document_file, document_title, page, section_no, section, table_element_no,
    array_join(
      transform(
        array_sort(collect_list(struct(element_no, content))
          FILTER (WHERE element_type NOT IN ('title', 'section_header'))),
        x -> x.content),
      '\n\n') AS body_text
  FROM labelled
  GROUP BY document_file, document_title, page, section_no, section, table_element_no
)
SELECT
  concat_ws('-', document_file, 'p' || page, 's' || section_no, 't' || coalesce(table_element_no, 0)) AS chunk_id,
  document_title AS source_document,
  page AS source_page,
  coalesce(section, document_title) AS section,
  table_element_no IS NOT NULL AS is_table,
  concat(document_title, ', page ', page, ', ', coalesce(section, 'introduction'), '\n\n', body_text) AS chunk_text
FROM grouped
WHERE body_text <> '';


-- Guard for the search index: every one of the ten documents must have chunks. CI syncs the index
-- only after a successful pipeline run, so a run that lost a document can't reach the index.
CREATE OR REFRESH MATERIALIZED VIEW check_documents_chunked (
  CONSTRAINT every_document_has_chunks EXPECT (chunks > 0) ON VIOLATION FAIL UPDATE
)
COMMENT 'Data check, not for questions: the number of search chunks per company document, which must be above zero for all ten.'
AS SELECT d.document_title, count(c.chunk_id) AS chunks
FROM ref_documents d
LEFT JOIN doc_chunks c ON c.source_document = d.document_title
GROUP BY d.document_title;
