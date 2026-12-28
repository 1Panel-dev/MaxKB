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
		("paragraph_id") ( similarity ),* ,similarity AS comprehensive_score
	FROM
		( SELECT *,
		         -- 以命中关键词的比例为主，出现次数为辅，得分在 0 到 1 之间
		         0.9 * (SELECT count(*) FROM unnest(%s::text[]::tsquery[]) AS word WHERE search_vector @@ word) / %s
		           + 0.1 * ts_rank_cd(search_vector, %s::tsquery, 32) AS similarity
		  FROM embedding ${keywords_query}
		AND EXISTS (SELECT 1 FROM paragraph
		            WHERE paragraph.id = embedding.paragraph_id AND paragraph.local_state <> 'deleted')
		AND search_vector @@ %s::tsquery) TEMP
	ORDER BY
		paragraph_id,
		similarity DESC
	) DISTINCT_TEMP
WHERE comprehensive_score>%s
ORDER BY comprehensive_score DESC, paragraph_id
LIMIT %s
