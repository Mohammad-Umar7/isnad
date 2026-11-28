// narrator_profile: one narrator with every grade (and who gave it), the
// places the dictionaries record, and the size of their transmission.
// params: $id
MATCH (n:Narrator {id: $id})
OPTIONAL MATCH (n)-[g:GRADED]->(c:Critic)
WITH n, collect({critic: c.name, work: c.work, grade: g.raw, rank: g.rank, label: g.label}) AS grades
OPTIONAL MATCH (n)-[pl:LIVED_IN|DIED_IN|TRAVELLED_TO]->(city:City)
WITH n, grades, collect({rel: type(pl), city: city.name, lat: city.lat, lon: city.lon}) AS places
OPTIONAL MATCH (n)<-[ti:TAUGHT]-(teacher:Narrator)
WITH n, grades, places, count(teacher) AS teachers
OPTIONAL MATCH (n)-[ts:TAUGHT]->(student:Narrator)
RETURN n {.*} AS narrator, grades, places, teachers, count(student) AS students;
