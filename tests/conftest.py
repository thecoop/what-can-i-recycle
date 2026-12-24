import pytest

from recycling.app import create_app
from recycling.cache import address_cache, collection_cache, failure_cache, postcode_cache


@pytest.fixture(autouse=True)
def clear_caches():
    for c in (address_cache, collection_cache, failure_cache, postcode_cache):
        c.clear()


@pytest.fixture
def client():
    app = create_app()
    app.config["TESTING"] = True
    return app.test_client()
