// trace_routes: every recorded route of one report, root first.
// The isnad as the tradition reads it: who heard from whom, ending at the
// compiler. A report with a tahwil (several routes in one isnad) returns one
// path per route. Each route starts at its own ROOT {route} and has its id
// on every hop (shared trunk included); the path follows that single id, so
// two routes can never be spliced into a path that was not recorded.
// params: $id  report id, e.g. "SB-HD0001" (Sahih al-Bukhari 1)
MATCH (h:Hadith {id: $id})-[rt:ROOT]->(root)
WITH rt.route AS k, root
MATCH p = (root) (()-[r:TRANSMITTED WHERE r.hadith = $id AND r.route = k]->())+ (c:Compiler)
RETURN k AS route,
       [n IN nodes(p) | n.id] AS ids,
       [n IN nodes(p) | coalesce(n.name_en, n.name)] AS names
ORDER BY route;
