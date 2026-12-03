"""New symbols must get a price right away, even while the stream is silent (market closed)."""
import asyncio

from app.providers.base import Quote
from app.quote_hub import QuoteHub


class SilentStream:
    name = "fake"

    def __init__(self):
        self.seeded: list[list[str]] = []

    async def quotes(self, symbols):
        self.seeded.append(list(symbols))
        return {s: Quote(symbol=s, ltp=100.0, prev_close=99.0, volume=0, exchange_ts=None) for s in symbols}

    async def ticks(self, symbols):
        while True:            # no ticks at all, like after market hours
            await asyncio.sleep(3600)
            yield {}


def test_late_subscriber_is_seeded_without_ticks():
    async def run():
        prov = SilentStream()
        hub = QuoteHub(lambda: prov)
        hub.subscribe(["RELIANCE"])
        task = asyncio.create_task(hub.run())
        await asyncio.sleep(0.2)
        hub.subscribe(["RELIANCE", "TCS", "INFY"])
        await asyncio.sleep(0.3)
        task.cancel()
        return hub, prov
    hub, prov = asyncio.run(run())
    assert {"TCS", "INFY"} <= set(hub.latest)
    assert len(prov.seeded) == 2
