// transmission_breadth: how many distinct narrators carry the report at each
// generation, over every route of every version in the family.
// Classical terms describe exactly this shape: a report is gharib where a
// single narrator carries it at some stage, aziz where never fewer than two
// do. Breadth describes scarcity of transmission, not weakness: Sahih
// al-Bukhari opens with a gharib report.
// params: $family
MATCH (f:Family {id: $family})<-[:VERSION_OF]-(h:Hadith)-[:ROOT]->(root)
MATCH p = (root) (()-[r:TRANSMITTED WHERE r.hadith = h.id]->())+ (:Compiler)
UNWIND nodes(p) AS n
WITH DISTINCT n WHERE n:Narrator
RETURN n.generation AS generation, count(n) AS breadth,
       collect(n.name_en) AS narrators, collect(n.id) AS ids
ORDER BY generation;
