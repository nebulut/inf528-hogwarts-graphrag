# Hogwarts knowledge graph and GraphRAG chatbot

INF 528 · Assignment 4 · Harry Potter Universe  
Nahit Eren Bulut · Eşref Eren Bulut · Kylian Gousselot

[Private GitHub repository](https://github.com/nebulut/inf528-hogwarts-graphrag)

## Run the demo in Google Colab

1. Download [Hogwarts.ipynb](Hogwarts.ipynb). In Google Colab choose **File → Upload notebook**, then **Runtime → Run all**. Use a fresh CPU runtime with Python 3.12+ and Java 17 or 21.
2. The notebook includes all inputs. It downloads Neo4j Community 5.26.0, checks the archive, and starts a private database inside the temporary runtime. No Aura account, GitHub token or LLM API key is needed. Allow a few minutes for the initial download and setup.
3. Check the before/after result, validation and five chatbot exchanges. For the presentation rerun `demo("Q1")` and `demo("Q2")`, or play [the 48-second recording](docs/demo.mp4). Q2 starts at 0:23.

**Replay** runs the saved Cypher against Neo4j and displays a saved ChatGPT response only if the rows and evidence label match. **New question** uses the last cell. Enable `ask_live`, ask a question, copy the displayed prompt into ChatGPT, and paste the reviewed Cypher as one line. Send the second prompt with the rows, check the answer, and paste it back. This is a manual LLM interface. Review every query and use only the disposable graph.

If setup fails, disconnect and delete the temporary runtime and run again. No project code erases an existing graph. The notebook includes saved output from a local IPython run with Neo4j.

## What to check

- The LPG has 19 data nodes and 28 explicit relationships. The Turtle import via rdflib-neo4j adds 7 schema nodes and 9 schema edges. There are 19 INSTANCE_OF links.
- The rule adds 33 HOUSEMATE_OF links. Its second run adds zero. The final graph has 26 nodes and 89 relationships.
- Domain/range violations are empty before and after inference. A deliberately reversed membership fails both checks and is rolled back.
- Q2 changes from no direct match to Ravenclaw with inferred = true. The reverse-only lookup misses the pair. The other four answers use explicit edges.

## Files

- [Report](docs/Report.pdf) and [LaTeX source](docs/Report.tex), [slides with speaker notes](docs/Hogwarts.pptx), [five-page reading](docs/reading.pdf).
  Compile the standalone Report.tex twice with pdfLaTeX (also supported on Overleaf). No other files are needed.
- `data/` contains the reading, source-tagged lists, Turtle, prompts, complete test exchanges and build audit.
- `src/` contains the Colab server setup, RDFLib ontology builder/importer and manual chat/replay functions. Run `python -m src.build` to regenerate the Turtle.
- `cypher/` contains the LPG, typing, validation and inference queries. [export.cypher](cypher/export.cypher) is a standalone snapshot of the entire KG. Use it **instead of** the staged build, on a separate empty database with cypher-shell. The notebook demonstrates the actual ontology import.
- `tests/` checks a built graph against the source lists and exercises both chatbot modes.

## Optional local run

Use a dedicated empty Neo4j 5.26 database named `neo4j` and Python 3.12+. From the project root install `python -m pip install -r requirements.txt`. In a Python session run:

```python
from getpass import getpass
from neo4j import GraphDatabase
from src.build import build
from src.chat import TESTS, replay
with GraphDatabase.driver("bolt://localhost:7687", auth=("neo4j", getpass())) as driver:
    print(build(driver))  # Skip this line if export.cypher has already been loaded.
    for qid in TESTS:
        print(replay(driver, qid))
```

Run `python -m unittest discover -s tests` to check an existing build. The tests use localhost by default and prompt for the password. Optional environment variables are NEO4J_URI, NEO4J_USER and NEO4J_PASSWORD. Keep credentials out of files.

The Colab notebook bundles a copy of its inputs so it works independently. If you change the source files, also update the unpacking cell before distributing the notebook.
