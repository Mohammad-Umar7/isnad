// corpus_dependence: across all 34,457 reports, which ones lose every
// recorded route if this narrator is removed? The corpus-wide version of
// chain surgery: how much of the indexed record rests on one person alone.
// A report depends solely on X when X sits on all of its routes, which the
// THROUGH relationship records; one hop out from X answers it.
// params: $remove
MATCH (x:Narrator {id: $remove})<-[t:THROUGH]-(h:Hadith)
WITH x, count(h) AS touched,
     sum(CASE WHEN t.on_all_routes THEN 1 ELSE 0 END) AS sole_dependence,
     collect(CASE WHEN t.on_all_routes THEN h.id END) AS sole
RETURN x.name_en AS narrator, touched, sole_dependence,
       touched - sole_dependence AS survive_by_other_routes, sole[0..25] AS examples;
