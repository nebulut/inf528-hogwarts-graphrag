"""Integration checks against the completed, dedicated Hogwarts database."""
import csv
import os
import unittest
from contextlib import redirect_stdout
from getpass import getpass
from io import StringIO
from itertools import combinations
from unittest.mock import patch

from neo4j import GraphDatabase
from src import build, chat


def source_rows(name):
    with (chat.DATA / name).open(encoding="utf-8") as f:
        return list(csv.reader(f, delimiter="\t"))[1:]


class GraphTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.driver = GraphDatabase.driver(
            os.getenv("NEO4J_URI", "bolt://localhost:7687"),
            auth=(os.getenv("NEO4J_USER", "neo4j"), os.getenv("NEO4J_PASSWORD") or getpass()),
        )
        cls.addClassCleanup(cls.driver.close)

    def read(self, query):
        result = self.driver.execute_query(query, database_="neo4j", routing_="r")
        return [r.values() for r in result.records]

    def test_lpg(self):
        nodes = self.read("MATCH (n) WHERE NOT n:Resource RETURN n.id, labels(n)[0], n.name")
        self.assertCountEqual(nodes, source_rows("entities.tsv"))
        edges = self.read("MATCH (a)-[r]->(b) WHERE r.inferred=false "
                          "RETURN a.name, type(r), b.name, r.source")
        self.assertCountEqual(edges, source_rows("relationships.tsv"))

    def test_rule(self):
        members = {}
        for student, kind, house, _ in source_rows("relationships.tsv"):
            if kind == "MEMBER_OF":
                members.setdefault(house, []).append(student.split()[0].lower())
        expected = [list(p) for group in members.values() for p in combinations(sorted(group), 2)]
        pairs = self.read("MATCH (a)-[r:HOUSEMATE_OF]->(b) WHERE r.inferred RETURN a.id,b.id")
        self.assertCountEqual(pairs, expected)
        self.assertEqual(self.read("MATCH ()-[r]->() RETURN count(r)"), [[89]])
        self.assertEqual(self.read(build.cypher("validate")), [])

    def test_chat(self):
        for qid, item in chat.TESTS.items():
            with self.subTest(qid=qid):
                self.assertEqual(chat.replay(self.driver, qid), item)
                replies = [" ".join(item["query"].splitlines()), item["answer"]]
                with patch("builtins.input", side_effect=replies), redirect_stdout(StringIO()):
                    exchange = chat.manual(self.driver, item["question"])
                self.assertEqual(exchange["rows"], item["rows"])
        self.assertEqual(chat.direction_probe(self.driver)["wrong_rows"], [])
