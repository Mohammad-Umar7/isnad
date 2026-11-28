// family_versions: the parallel versions of one report across the six books.
// A family is a connected set of reports whose matn (wording) overlaps
// strongly; see pipeline/families.py.
// params: $family  e.g. "F-SB-HD0001"
MATCH (f:Family {id: $family})<-[:VERSION_OF]-(h:Hadith)-[:IN_COLLECTION]->(c:Collection)
RETURN h.id AS id, h.label AS label, c.code AS collection, c.ord AS ord, h.routes AS routes,
       h.reconstructed AS reconstructed, h.number AS number
ORDER BY ord, h.seq;
