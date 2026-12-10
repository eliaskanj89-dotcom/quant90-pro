import pytest

from quant90.storage.db import get_engine, init_db, session_factory


@pytest.fixture()
def session(tmp_path):
    engine = get_engine(f"sqlite:///{tmp_path/'t.sqlite'}")
    init_db(engine)
    with session_factory(engine)() as s:
        yield s
