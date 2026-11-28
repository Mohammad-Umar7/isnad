// weakest_link: the lowest-ranked narrator on each route, on Ibn Hajar's
// twelve ranks (Taqrib al-Tahdhib; 1 = Companion ... 12 = forger).
// "A chain is as strong as its weakest link" is a signal, not a ruling:
// classical critics also weigh continuity, corroboration and hidden defects.
// params: $id
MATCH (h:Hadith {id: $id})-[rt:ROOT]->(root)
WITH rt.route AS k, root
MATCH p = (root) (()-[r:TRANSMITTED WHERE r.hadith = $id AND r.route = k]->())+ (:Compiler)
WITH k AS route,
     [n IN nodes(p) WHERE n:Narrator AND n.rank_ibn_hajar IS NOT NULL] AS ranked,
     size([n IN nodes(p) WHERE n:Narrator AND n.rank_ibn_hajar IS NULL]) AS ungraded
UNWIND ranked AS n
WITH route, ungraded, n ORDER BY n.rank_ibn_hajar DESC
WITH route, ungraded, collect(n)[0] AS weakest
RETURN route, weakest.id AS id, weakest.name_en AS name, weakest.rank_ibn_hajar AS rank,
       weakest.label_ibn_hajar AS label, weakest.grade_ibn_hajar AS grade_ar, ungraded
ORDER BY route;
