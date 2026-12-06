MATCH (n), (c:Resource:Class)
WHERE (n:Student OR n:House) AND c.label IN labels(n)
CREATE (n)-[:INSTANCE_OF]->(c);
