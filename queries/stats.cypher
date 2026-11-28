// stats: what is in the store.
MATCH (h:Hadith) WITH count(h) AS reports
MATCH (n:Narrator) WITH reports, count(n) AS narrators
MATCH (f:Family) WITH reports, narrators, count(f) AS families
MATCH ()-[t:TRANSMITTED]->() WITH reports, narrators, families, count(t) AS hops
MATCH ()-[a:TAUGHT]->()
RETURN reports, narrators, families, hops, count(a) AS links,
       sum(CASE WHEN a.evidence = 'attested' THEN 1 ELSE 0 END) AS attested_links;
