SELECT
	id,
	paragraph_id,
	-- 与 blend_search.sql 的文本加分一致
	CASE WHEN search_vector @@ %s::tsquery THEN 0.2 * (
	    0.9 * (SELECT count(*) FROM unnest(%s::text[]::tsquery[]) AS word WHERE search_vector @@ word) / %s
	      + 0.1 * ts_rank_cd(search_vector, %s::tsquery, 32)
	) ELSE 0 END AS text_rank
FROM embedding ${embedding_query}
