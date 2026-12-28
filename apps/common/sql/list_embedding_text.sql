SELECT
	problem_paragraph_mapping."id" AS "source_id",
	paragraph.document_id AS document_id,
	paragraph."id" AS paragraph_id,
	problem.knowledge_id AS knowledge_id,
	0 AS source_type,
	problem."content" AS "text",
	paragraph.is_active AS is_active,
	paragraph.chunks AS chunks,
	NULL::text AS paragraph_content,
	NULL::text AS title,
	256 AS child_length
FROM
	problem problem
	LEFT JOIN problem_paragraph_mapping problem_paragraph_mapping ON problem_paragraph_mapping.problem_id=problem."id"
	LEFT JOIN paragraph paragraph ON paragraph."id" = problem_paragraph_mapping.paragraph_id
 ${problem}

UNION
SELECT
	paragraph."id" AS "source_id",
	paragraph.document_id AS document_id,
	paragraph."id" AS paragraph_id,
	paragraph.knowledge_id AS knowledge_id,
	1 AS source_type,
	concat_ws(
		E'\n',
		paragraph.title,
		paragraph."content",
		(
			SELECT string_agg(concat_ws(E'\n', asset.caption, asset.ocr_text, asset.description), E'\n' ORDER BY asset.position)
			FROM paragraph_asset asset
			WHERE asset.paragraph_id = paragraph."id" AND asset.sync_state = 'active'
		)
	) AS "text",
	paragraph.is_active AS is_active,
	paragraph.chunks AS chunks,
	paragraph.content AS paragraph_content,
	paragraph.title AS title,
	COALESCE(
		(SELECT (document.doc_strategy #>> '{split,child_length}')::integer
		 FROM document WHERE document.id = paragraph.document_id),
		256
	) AS child_length
FROM
	paragraph paragraph

 ${paragraph}
