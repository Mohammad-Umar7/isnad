// search_matn_ar: candidate reports for an Arabic quotation (folded text:
// no diacritics, unified letter forms). The verification gate scores the
// candidates word by word afterwards.
// params: $q, $limit
MATCH (h:Hadith)
SEARCH h IN (FULLTEXT INDEX matn_ar FOR $q LIMIT $limit)
SCORE AS score
RETURN h.id AS id, h.label AS label, h.matn_fold AS matn_fold, score;
