// hop_evidence: for each hop of one report, what supports it.
//   evidence    attested   the biographical dictionaries list the student
//                          among the teacher's students (or vice versa)
//               recurrent  the hop recurs in chains of 2+ collections
//               recorded   it appears in the indexed chains only
//   chronology  can they have met, judged on recorded death/birth years?
// params: $id
MATCH (t)-[r:TRANSMITTED]->(s)
WHERE r.hadith = $id
OPTIONAL MATCH (t)-[a:TAUGHT]->(s)
RETURN r.route AS route, r.pos AS pos, t.id AS teacher, coalesce(t.name_en, t.name) AS teacher_name,
       s.id AS student, coalesce(s.name_en, s.name) AS student_name,
       a.evidence AS evidence, a.chronology AS chronology, a.gap_years AS gap_years,
       a.versions AS hop_versions, a.collections AS hop_collections, r.reconstructed AS reconstructed,
       r.kind AS kind, r.inherited AS inherited, a.reconstructed_only AS reconstructed_only
ORDER BY route, pos;
