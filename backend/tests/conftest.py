import pytest

from vyapari.db.database import Database
from vyapari.db.seed import seed
from vyapari.sql.executor import SafeSqlExecutor


@pytest.fixture()
def db(tmp_path):
    database = Database(tmp_path / "test.db")
    database.initialise()
    seed(database)
    return database


@pytest.fixture()
def executor(db):
    return SafeSqlExecutor(db, max_rows=5, timeout_ms=1000)
