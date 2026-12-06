MATCH (a:Student)-[:MEMBER_OF]->(h:House)<-[:MEMBER_OF]-(b:Student)
WHERE a.id < b.id
MERGE (a)-[r:HOUSEMATE_OF]->(b)
ON CREATE SET r.inferred = true;
