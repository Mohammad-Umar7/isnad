// transmission_breadth: how many distinct narrators carry the report at each
// generation, over every route of every version in the family, and how many
// of the versions pass through that generation at all.
// Classical terms describe exactly this shape: a report is gharib where a
// single narrator carries it at some stage, aziz where never fewer than two
// do. Only generations that every version passes through can be such a
// stage. Breadth describes scarcity of transmission, not weakness: Sahih
// al-Bukhari opens with a gharib report.
// params: $family
MATCH (f:Family {id: $family})<-[:VERSION_OF]-(v:Hadith)
WITH f, count(v) AS total
MATCH (f)<-[:VERSION_OF]-(h:Hadith)-[rt:ROOT]->(root)
WITH total, h, rt.route AS k, root
MATCH p = (root) (()-[r:TRANSMITTED WHERE r.hadith = h.id AND r.route = k]->())+ (:Compiler)
UNWIND nodes(p) AS n
WITH total, h, n WHERE n:Narrator
WITH total, n.generation AS generation, collect(DISTINCT n) AS people, count(DISTINCT h) AS versions
RETURN generation, size(people) AS breadth, versions, total, versions = total AS covers_all,
       [x IN people | x.name_en] AS narrators, [x IN people | x.id] AS ids
ORDER BY generation;
