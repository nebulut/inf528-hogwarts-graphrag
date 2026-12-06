"""Build the LPG, load RDFS, and check the materialized KG in an empty database."""
import json
from pathlib import Path

from rdflib import Graph, Literal, Namespace, RDF, RDFS
from rdflib_neo4j import HANDLE_VOCAB_URI_STRATEGY, Neo4jStore, Neo4jStoreConfig

ROOT = Path(__file__).resolve().parents[1]
TTL = ROOT / "data" / "ontology.ttl"
HP = Namespace("https://example.org/hp#")
CLASSES = ("Character", "House", "Student")
PROPERTIES = {
    "MEMBER_OF": ("Student", "House"),
    "FRIEND_OF": ("Character", "Character"),
    "SIBLING_OF": ("Character", "Character"),
    "HOUSEMATE_OF": ("Student", "Student"),
}


def ontology():
    graph = Graph()
    graph.bind("hp", HP)
    for name in CLASSES:
        graph.add((HP[name], RDF.type, RDFS.Class))
        graph.add((HP[name], RDFS.label, Literal(name)))
    graph.add((HP.Student, RDFS.subClassOf, HP.Character))
    for name, (domain, target) in PROPERTIES.items():
        graph.add((HP[name], RDF.type, RDF.Property))
        graph.add((HP[name], RDFS.label, Literal(name)))
        graph.add((HP[name], RDFS.domain, HP[domain]))
        graph.add((HP[name], RDFS.range, HP[target]))
    return graph


class DatabaseSessions:
    """Pin rdflib-neo4j 1.1's default session to the same DB as the LPG."""
    def __init__(self, driver, database):
        self.driver = driver
        self.database = database

    def session(self, **options):
        return self.driver.session(
            database=self.database,
            bookmark_manager=self.driver.execute_query_bookmark_manager,
            **options,
        )


def load_ontology(sessions):
    # IGNORE keeps local predicate names, e.g. rdfs:domain becomes :domain.
    # RDF subjects keep their full URI in Resource.uri.
    config = Neo4jStoreConfig(handle_vocab_uri_strategy=HANDLE_VOCAB_URI_STRATEGY.IGNORE)
    store = Neo4jStore(config=config, neo4j_driver=sessions)
    try:
        Graph(store=store).parse(TTL, format="turtle")
    except Exception:
        store.close(commit_pending_transaction=False)
        raise
    store.close(commit_pending_transaction=True)


def cypher(name):
    text = (ROOT / "cypher" / f"{name}.cypher").read_text(encoding="utf-8")
    return text.strip().removesuffix(";")


def harry_housemates(session):
    # Check the same direct lookup at both stages. Either direction counts.
    rows = session.run("""
        MATCH (h:Student {name:'Harry Potter'})-[:HOUSEMATE_OF]-(s:Student)
        RETURN s.name AS name ORDER BY name
    """)
    return [row["name"] for row in rows]


def validate(tx):
    rows = tx.run(cypher("validate")).data()
    if rows:
        raise ValueError(f"Domain/range violations: {rows}")
    return rows


def build(driver, uri=None, user=None, password=None, database="neo4j"):
    """Use a dedicated database. Only the authenticated driver is used."""
    if set(Graph().parse(TTL, format="turtle")) != set(ontology()):
        raise ValueError("The Turtle file differs from the ontology defined in build.py.")

    # Repeat the same fixed relationship test from the assignment at both stages.
    tests = json.loads((ROOT / "data" / "tests.json").read_text(encoding="utf-8"))
    cho_query = next(test["query"] for test in tests if test["id"] == "Q2")
    sessions = DatabaseSessions(driver, database)
    with sessions.session() as session, session.begin_transaction() as tx:
        if tx.run("MATCH (n) RETURN 1 LIMIT 1").peek() is not None:
            raise ValueError("Build refused. Choose a dedicated empty Neo4j database.")
        created = tx.run(cypher("lpg")).consume().counters
        stats = {"lpg_nodes": created.nodes_created,
                 "explicit_edges": created.relationships_created,
                 "harry_before": harry_housemates(tx),
                 "cho_before": tx.run(cho_query).data()}
        distinct_ids = tx.run("MATCH (n) RETURN count(DISTINCT n.id)").single()[0]
        if distinct_ids != stats["lpg_nodes"] or stats["harry_before"]:
            raise ValueError("Check the LPG IDs and remove any precomputed housemates.")
        tx.commit()

    # The importer uses its own transactions. A failure may leave a partial
    # build. Inspect it and select a fresh database. No data is deleted here.
    load_ontology(sessions)
    with sessions.session() as session, session.begin_transaction() as tx:
        stats["ontology_nodes"] = tx.run("MATCH (n:Resource) RETURN count(n)").single()[0]
        stats["ontology_edges"] = tx.run(
            "MATCH (:Resource)-[r]->(:Resource) RETURN count(r)"
        ).single()[0]
        if (stats["ontology_nodes"], stats["ontology_edges"]) != (7, 9):
            raise ValueError("Incomplete RDF import. Check the Resource nodes and edges.")

        def created_edges(file):
            return tx.run(cypher(file)).consume().counters.relationships_created

        stats["instance_links"] = created_edges("instances")
        untyped = tx.run("""
            MATCH (n) WHERE NOT n:Resource
            OPTIONAL MATCH (n)-[r:INSTANCE_OF]->(:Class)
            WITH n, count(r) AS links WHERE links <> 1
            RETURN n.name AS name
        """).data()
        if untyped:
            raise ValueError(f"Expected exactly one class per data node: {untyped}")

        stats["violations_before"] = validate(tx)
        stats["inferred_edges"] = created_edges("infer")
        stats["second_run_created"] = created_edges("infer")
        stats["violations_after"] = validate(tx)
        stats["harry_after"] = harry_housemates(tx)
        stats["cho_after"] = tx.run(cho_query).data()
        if stats["inferred_edges"] < 3 or stats["second_run_created"]:
            raise ValueError(f"Unexpected inference counts: {stats}")
        tx.commit()

    # Negative control. Reverse a membership inside a disposable transaction.
    with sessions.session() as session, session.begin_transaction() as tx:
        tx.run("""
            MATCH (s:Student {id:'cho'})-[:MEMBER_OF]->(h:House)
            CREATE (h)-[:MEMBER_OF]->(s)
        """).consume()
        probe = tx.run(cypher("validate")).data()
        tx.rollback()
        if len(probe) != 1 or probe[0]["domainOK"] or probe[0]["rangeOK"]:
            raise ValueError(f"Validator missed the reversed membership: {probe}")
        stats["rolled_back_probe"] = probe
    return stats


if __name__ == "__main__":
    # Running this file directly only regenerates the local Turtle document.
    ontology().serialize(destination=TTL, format="turtle")
