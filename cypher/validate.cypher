// Check story edges. Schema edges and typing links have a separate role.
MATCH (s)-[r]->(t)
WHERE type(r) <> 'INSTANCE_OF' AND NOT (s:Resource AND t:Resource)
OPTIONAL MATCH (p:Resource:Property {label: type(r)})
OPTIONAL MATCH (p)-[:domain]->(d:Class)
OPTIONAL MATCH (p)-[:range]->(v:Class)
WITH s, r, t, d, v,
     d IS NOT NULL AND EXISTS {
       MATCH (s)-[:INSTANCE_OF]->(c:Class)-[:subClassOf*0..]->(d)
       WHERE c.label IN labels(s)
     } AS domainOK,
     v IS NOT NULL AND EXISTS {
       MATCH (t)-[:INSTANCE_OF]->(c:Class)-[:subClassOf*0..]->(v)
       WHERE c.label IN labels(t)
     } AS rangeOK
WHERE NOT domainOK OR NOT rangeOK
RETURN s.name AS source, type(r) AS relation, t.name AS target,
       d.label AS expectedDomain, v.label AS expectedRange, domainOK, rangeOK
ORDER BY source, relation, target;
