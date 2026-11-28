// chain_surgery: remove one narrator and recount. Which versions of the
// report still have at least one complete route from its first transmitter
// to its compiler, and how many routes survive in each?
// A structural experiment on the recorded chains only: it says which
// evidence depends on whom, not whether anything is authentic.
// params: $family, $remove (narrator id)
MATCH (f:Family {id: $family})<-[:VERSION_OF]-(h:Hadith)-[:ROOT]->(root)
OPTIONAL MATCH p = (root WHERE root.id <> $remove)
                   (()-[r:TRANSMITTED WHERE r.hadith = h.id]->(m WHERE m:Compiler OR m.id <> $remove))+
                   (:Compiler)
WITH h, count(p) AS surviving_routes
RETURN h.id AS id, h.label AS label, h.routes AS routes, surviving_routes,
       surviving_routes > 0 AS survives
ORDER BY h.collection, h.seq;
