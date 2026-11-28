// chain_surgery: remove one narrator and recount. Which versions of the
// report still have at least one complete recorded route from its first
// transmitter to its compiler, and how many of their routes survive?
// Each route is followed by its own id, so a surviving route is one that was
// actually recorded, never a splice of two.
// A structural experiment on the recorded chains only: it says which
// evidence depends on whom, not whether anything is authentic.
// params: $family, $remove (narrator id)
MATCH (f:Family {id: $family})<-[:VERSION_OF]-(h:Hadith)
OPTIONAL MATCH (h)-[rt:ROOT]->(root)
WITH h, rt.route AS k, root
OPTIONAL MATCH p = (root WHERE root.id <> $remove)
                   (()-[r:TRANSMITTED WHERE r.hadith = h.id AND r.route = k]->(m WHERE m:Compiler OR m.id <> $remove))+
                   (:Compiler)
WITH h, k, count(p) > 0 AS alive
WITH h, sum(CASE WHEN alive THEN 1 ELSE 0 END) AS surviving_routes
RETURN h.id AS id, h.label AS label, h.routes AS routes, surviving_routes,
       surviving_routes > 0 AS survives
ORDER BY h.collection, h.seq;
