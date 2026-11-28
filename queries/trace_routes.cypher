// trace_routes: every recorded route of one report, root first.
// The isnad as the tradition reads it: who heard from whom, ending at the
// compiler. A report with a tahwil (several routes in one isnad) returns one
// path per route.
// params: $id  report id, e.g. "SB-HD0001" (Sahih al-Bukhari 1)
MATCH (h:Hadith {id: $id})-[:ROOT]->(root)
MATCH p = (root) (()-[r:TRANSMITTED WHERE r.hadith = $id]->())+ (c:Compiler)
RETURN [n IN nodes(p) | n.id] AS ids,
       [n IN nodes(p) | coalesce(n.name_en, n.name)] AS names,
       [rel IN relationships(p) | rel.route][0] AS route
ORDER BY route;
