import pytest
from merritt_poc.exchange import Exchange


@pytest.fixture
def x():
    exchange = Exchange()
    yield exchange
    exchange.stop()
