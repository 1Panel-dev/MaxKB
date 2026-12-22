WITH vector_top AS (
	SELECT paragraph_id,
	       source_id,
	       source_type,
	       meta,
	       (embedding::vector(%s) <=> %s) AS distance
	FROM embedding ${embedding_query}
	AND embedding IS NOT NULL
	AND EXISTS (SELECT 1 FROM paragraph
	            WHERE paragraph.id = embedding.paragraph_id AND paragraph.local_state <> 'deleted')
	ORDER BY (embedding::vector(%s) <=> %s)
	LIMIT LEAST(%s * 10, 500)
)
SELECT
    paragraph_id,
	source_id,
	source_type,
	meta,
	comprehensive_score,
	comprehensive_score as similarity
FROM
	(
	SELECT DISTINCT ON
		(vc.paragraph_id) vc.paragraph_id,
		vc.source_id,
		vc.source_type,
		vc.meta,
		(1 - vc.distance) AS comprehensive_score
	FROM
		vector_top vc
	ORDER BY
		vc.paragraph_id,
		comprehensive_score DESC
	) sub
WHERE comprehensive_score>%s
ORDER BY comprehensive_score DESC
LIMIT %s
