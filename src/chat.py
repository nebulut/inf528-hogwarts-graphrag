"""Two manual LLM turns, plus deterministic replay of five reviewed exchanges."""
import json
import re
from pathlib import Path
from neo4j import READ_ACCESS

DATA = Path(__file__).resolve().parents[1] / "data"
TESTS = {t["id"]: t for t in json.loads((DATA / "tests.json").read_text())}
PROMPTS = json.loads((DATA / "prompts.json").read_text())


def retrieve(driver, query):
    """For reviewed classroom MATCH queries on the disposable local graph only."""
    if not query.lstrip().upper().startswith("MATCH "):
        raise ValueError("Expected a single MATCH query.")
    if re.search(r"\b(CALL|LOAD|CREATE|DELETE|MERGE|SET|REMOVE|USE|FOREACH|DROP)\b|;|//|/\*", query, re.I):
        raise ValueError("Only simple read queries are allowed.")
    with driver.session(database="neo4j", default_access_mode=READ_ACCESS) as session:
        with session.begin_transaction(timeout=8) as tx:
            if tx.run("EXPLAIN " + query).consume().query_type != "r":
                raise ValueError("Neo4j did not classify this as a read query.")
            result = tx.run(query)
            if "inferred" not in result.keys():
                raise ValueError("Return the evidence flag as inferred.")
            rows = [r.data() for r in result.fetch(101)]
            if len(rows) > 100:
                raise ValueError("Too many rows. Narrow the question.")
            tx.rollback()
    if any(type(r["inferred"]) is not bool for r in rows):
        raise ValueError("Invalid provenance flag.")
    return rows


def provenance(rows):
    if not rows:
        return "No evidence."
    return "Inferred." if any(r["inferred"] for r in rows) else "Explicit."


def replay(driver, qid):
    case = TESTS[qid]
    rows = retrieve(driver, case["query"])
    if rows != case["rows"] or not case["answer"].startswith(provenance(rows)):
        raise ValueError(f"{qid}: evidence changed. Generate a new answer.")
    return dict(case, rows=rows)


def direction_probe(driver):
    wrong = ("MATCH (:Student {id: 'luna'})-[r:HOUSEMATE_OF]->"
             "(:Student {id: 'cho'}) RETURN r.inferred AS inferred")
    missed = retrieve(driver, wrong)
    fixed = replay(driver, "Q2")["rows"]
    if missed or not fixed:
        raise ValueError("Unexpected pair direction.")
    return {"wrong_query": wrong, "wrong_rows": missed, "corrected_rows": fixed}


def manual(driver, question):
    """Paste the two prompts into a chat interface. Review both LLM outputs."""
    print(PROMPTS["cypher"].format(question=question))
    query = input("Review the query, then paste as one line without fences: ").strip().removesuffix(";")
    rows = retrieve(driver, query)
    print(PROMPTS["answer"].format(question=question, query=query, rows=json.dumps(rows)))
    answer = input("Check the facts against the rows and paste the answer: ").strip()
    if not answer.startswith(provenance(rows)):
        raise ValueError("The answer must begin with " + provenance(rows))
    return {"question": question, "query": query, "rows": rows, "answer": answer}
