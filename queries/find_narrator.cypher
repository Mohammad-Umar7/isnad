// find_narrator: look a narrator up by English or Arabic name.
// params: $q (search terms), $limit
MATCH (n:Narrator)
SEARCH n IN (FULLTEXT INDEX narrator_names FOR $q LIMIT $limit)
SCORE AS score
RETURN n.id AS id, n.name_en AS name, n.popular_name AS name_ar, n.generation AS generation,
       n.death_year AS died, n.versions AS versions, score
ORDER BY score DESC, versions DESC;
