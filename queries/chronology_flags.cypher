// chronology_flags: teacher -> student links that the recorded dates cannot
// support. impossible: the student was born after the teacher died;
// implausible: the student died more than a century after the teacher.
// These point at a gap in the chain (inqita), a dating error in the sources,
// or a mis-identified narrator, and deserve a human look.
// params: $limit
MATCH (t:Narrator)-[a:TAUGHT]->(s:Narrator)
WHERE a.chronology IN ['impossible', 'implausible']
RETURN t.id AS teacher, t.name_en AS teacher_name, t.death_year AS teacher_died,
       s.id AS student, s.name_en AS student_name, s.birth_year AS student_born,
       s.death_year AS student_died, a.chronology AS chronology, a.gap_years AS gap_years,
       a.versions AS versions, a.evidence AS evidence
ORDER BY versions DESC
LIMIT $limit;
