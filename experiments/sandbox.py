import os
import subprocess
import sys
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic, sleep

import httpx

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
PORTS = {"postgres": 5432, "mongo": 27017, "neo4j": 7687}


LOAD_PROJECT = "pantry-load-test"


def compose(*args, project=LOAD_PROJECT):
    return subprocess.check_output(
        ["docker", "compose", "-p", project, "-f", str(HERE / "compose.yaml"), *args],
        text=True, cwd=HERE,
    ).strip()


def clean(project=LOAD_PROJECT):
    compose("down", "--volumes", project=project)


def settings(db, folder, project=LOAD_PROJECT):
    if db == "sqlite":
        return dict(SQLITE_PATH=str(folder / "load.sqlite3"))
    compose("up", "--wait", "--wait-timeout", "160", db, project=project)
    address = compose("port", db, str(PORTS[db]), project=project)
    if not address.startswith("127.0.0.1:"):
        raise RuntimeError(address)
    if db == "postgres":
        return dict(DATABASE_URL=f"postgresql://postgres:pantry_load_only@{address}/pantry_load_test")
    if db == "mongo":
        return dict(MONGO_URI=f"mongodb://{address}/?directConnection=true&replicaSet=rs0",
                    MONGO_DATABASE="pantry_load_test")
    return dict(NEO4J_URI=f"bolt://{address}", NEO4J_USERNAME="neo4j",
                NEO4J_PASSWORD="pantry_load_only", NEO4J_DATABASE="neo4j")


@contextmanager
def temporary_folder():
    directory = TemporaryDirectory(prefix="pantry-load-")
    try:
        yield Path(directory.name)
    finally:
        for attempt in range(11):
            try:
                directory.cleanup()
                break
            except PermissionError:
                if attempt == 10:
                    raise
                sleep(.5)


@contextmanager
def api(db, *, isolated=False):
    with temporary_folder() as folder:
        project = "pantry-contract-" + os.urandom(8).hex() if isolated else LOAD_PROJECT
        if db != "sqlite" and not isolated:
            clean()
        try:
            env = dict(os.environ, PANTRY_STORAGE=db, SECRET_KEY=os.urandom(32).hex(),
                       PYTHONPATH=os.pathsep.join(map(str, [ROOT, ROOT / "backend"])),
                       **settings(db, folder, project))
            port = folder / "port"
            proc = subprocess.Popen([sys.executable, HERE / "server.py", port],
                                    cwd=ROOT / "backend", env=env)
            try:
                deadline = monotonic() + 90
                while monotonic() < deadline:
                    if proc.poll() is not None:
                        raise RuntimeError(f"{db}: server exited {proc.returncode}")
                    if port.exists() and port.read_text():
                        url = "http://127.0.0.1:" + port.read_text()
                        try:
                            ready = httpx.get(url, trust_env=False).is_success
                        except httpx.HTTPError:
                            ready = False
                        if ready:
                            yield url
                            return
                    sleep(.2)
                raise TimeoutError(f"{db}: API startup")
            finally:
                proc.terminate()
                proc.wait()
        finally:
            if db != "sqlite":
                clean(project)
