"""Run a private Neo4j instance in the current Google Colab runtime."""
import hashlib
import os
from pathlib import Path
import secrets
import shutil
import socket
import subprocess
import tarfile
from tempfile import TemporaryDirectory
import time
from urllib.request import urlopen

from neo4j import GraphDatabase
from neo4j.exceptions import ServiceUnavailable

_NAME = "neo4j-community-5.26.0"
_URL = f"https://dist.neo4j.org/{_NAME}-unix.tar.gz"
_SHA256 = "ad8ac3398606145502b8f489530bbd39333707ae4668156af16b6086b5b037d7"
_HOME = Path("/content/.inf528-neo4j") / _NAME
_PORT = 17687
_URI = f"bolt://127.0.0.1:{_PORT}"


def _java_env():
    for version in (21, 17):
        for home in Path("/usr/lib/jvm").glob(f"java-{version}-openjdk-*"):
            if (home / "bin/java").exists():
                return {**os.environ, "JAVA_HOME": str(home)}
    raise RuntimeError("Run !apt-get -qq update && apt-get -qq install openjdk-17-jre-headless, then retry.")


def _install(env):
    # Prepare everything in a temporary directory so failed downloads can be retried.
    with TemporaryDirectory(dir=_HOME.parent) as folder:
        archive = Path(folder) / "server.tar.gz"
        with urlopen(_URL, timeout=120) as response, archive.open("wb") as out:
            shutil.copyfileobj(response, out)
        with archive.open("rb") as stream:
            digest = hashlib.file_digest(stream, "sha256").hexdigest()
        if digest != _SHA256:
            raise ValueError("The Neo4j download failed its SHA-256 check.")
        with tarfile.open(archive) as tar:
            tar.extractall(folder, filter="data")
        home = Path(folder) / _NAME
        conf = home / "conf/neo4j.conf"
        original = conf.read_text().replace("server.http.enabled=true", "server.http.enabled=false")
        conf.write_text(original + f"""
server.default_listen_address=127.0.0.1
server.bolt.listen_address=127.0.0.1:{_PORT}
server.bolt.advertised_address=127.0.0.1:{_PORT}
server.memory.heap.initial_size=256m
server.memory.heap.max_size=512m
server.memory.pagecache.size=96m
dbms.usage_report.enabled=false
""")
        secret = secrets.token_hex(24)
        result = subprocess.run(
            [home / "bin/neo4j-admin", "dbms", "set-initial-password", secret],
            env=env, capture_output=True,
        )
        if result.returncode:
            raise RuntimeError("Could not initialize the local Neo4j account.")
        password_file = home / ".password"
        password_file.touch(mode=0o600)
        password_file.write_text(secret)
        home.rename(_HOME)


def start():
    """Return (uri, user, password). Assign the result so Colab never displays it."""
    if not _HOME.parent.parent.is_dir():
        raise RuntimeError("Local setup requires a Colab runtime with a /content directory.")
    env = _java_env()
    _HOME.parent.mkdir(mode=0o700, exist_ok=True)
    if not _HOME.exists():
        _install(env)
    credentials = (_URI, "neo4j", (_HOME / ".password").read_text())
    command = _HOME / "bin/neo4j"
    status = subprocess.run([command, "status"], env=env, capture_output=True)
    if status.returncode:
        with socket.socket() as check:
            if check.connect_ex(("127.0.0.1", _PORT)) == 0:
                raise RuntimeError("Another process occupies the local Bolt port.")
        subprocess.run([command, "start"], env=env, check=True)
    with GraphDatabase.driver(_URI, auth=credentials[1:], connection_timeout=2) as db:
        for _ in range(90):
            try:
                db.verify_connectivity()
                return credentials
            except ServiceUnavailable:
                time.sleep(1)
    raise RuntimeError(f"Neo4j did not start. Check {_HOME / 'logs/neo4j.log'}.")
