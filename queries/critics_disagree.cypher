// critics_disagree: narrators whom Ibn Hajar (Taqrib) and al-Dhahabi
// (al-Kashif) place two or more ranks apart. Grades are always shown with
// their critic and work: a rank is someone's judgement, not a fact.
// params: $limit
MATCH (c1:Critic {id: 'ibn_hajar'})<-[g1:GRADED]-(n:Narrator)-[g2:GRADED]->(c2:Critic {id: 'dhahabi'})
WHERE g1.rank IS NOT NULL AND g2.rank IS NOT NULL AND abs(g1.rank - g2.rank) >= 2
RETURN n.id AS id, n.name_en AS name, n.versions AS versions,
       g1.raw AS ibn_hajar, g1.rank AS ibn_hajar_rank, g2.raw AS dhahabi, g2.rank AS dhahabi_rank
ORDER BY versions DESC
LIMIT $limit;
