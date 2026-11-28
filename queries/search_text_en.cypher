// search_text_en: candidate reports for an English quotation, against the
// English translation where the store has one (mostly Sahih al-Bukhari).
// params: $q, $limit
MATCH (h:Hadith)
SEARCH h IN (FULLTEXT INDEX text_en FOR $q LIMIT $limit)
SCORE AS score
RETURN h.id AS id, h.label AS label, h.text_en AS text_en, score;
