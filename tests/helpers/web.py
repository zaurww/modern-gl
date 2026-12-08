"""The company of the browser's tests (tests/test_web*.py): the golden example of conftest
in a folder, «Alfa MMC» in the file Alfa.gl."""

import pytest

from modern_gl.application.ledger import Ledger
from modern_gl.infrastructure.db import connect
from tests.conftest import build_demo


@pytest.fixture
def web_folder(tmp_path):
    data = tmp_path / "data"
    data.mkdir()
    conn = connect(data / "Alfa.gl")
    build_demo(Ledger(conn), "Alfa MMC")
    conn.close()
    return data
