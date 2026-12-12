import os

import pytest

from analysis.common import WAREHOUSE, connect


@pytest.fixture(scope="session")
def wh():
    if not WAREHOUSE.exists():
        if os.environ.get("REQUIRE_DATA"):
            pytest.fail("warehouse missing: run `make data`")
        pytest.skip("warehouse missing: run `make data`")
    con = connect()
    yield con
    con.close()
