// pivot_narrators: narrators through whom every version of the report passes
// (the madar, the axis of the report's transmission). Describing a pivot is
// structural; it is not a historical claim about where the report began.
// params: $family
MATCH (f:Family {id: $family})<-[:VERSION_OF]-(v:Hadith)
WITH f, count(v) AS total
MATCH (f)<-[:VERSION_OF]-(h:Hadith)-[rt:ROOT]->(root)
WITH total, h, rt.route AS k, root
MATCH p = (root) (()-[r:TRANSMITTED WHERE r.hadith = h.id AND r.route = k]->())+ (:Compiler)
UNWIND nodes(p) AS n
WITH total, n, h WHERE n:Narrator
WITH total, n, count(DISTINCT h) AS versions
RETURN n.id AS id, n.name_en AS name, n.generation AS generation, versions, total,
       versions = total AS pivot
ORDER BY generation, versions DESC;
