// scholars_differ: reports of the four Sunan where two named graders disagree,
// one calling it sound (sahih / hasan) and the other weak or fabricated:
// al-Albani, Zubair Ali Za'i and the Darussalam edition, each as printed on
// sunnah.com or islamicurdubooks.com. ISNAD grades nothing itself.
// params: $collection (SD, JT, SN, IM, or null for all), $limit
MATCH (h:Hadith)-[g1:GRADED]->(c1:Critic), (h)-[g2:GRADED]->(c2:Critic)
WHERE c1.grades = 'reports' AND c2.grades = 'reports'
  AND g1.class IN ['sahih', 'hasan'] AND g2.class IN ['daif', 'mawdu']
  AND ($collection IS NULL OR h.collection = $collection)
RETURN h.id AS id, h.label AS label, h.collection AS collection,
       c1.name AS says_sound, g1.grade AS sound_grade,
       c2.name AS says_weak, g2.grade AS weak_grade, g2.detail AS weak_reason
ORDER BY h.collection, h.seq
LIMIT $limit;
