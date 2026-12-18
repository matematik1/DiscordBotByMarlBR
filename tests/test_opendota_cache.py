"""Тести кешу OpenDota: одна мережева відповідь на добу, запасний варіант при збої."""
import os
import tempfile
import unittest
from unittest import mock

from utils import opendota_cache as oc


class CachedTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        p = mock.patch.object(oc, "OPENDOTA_CACHE_FILE", os.path.join(self.dir.name, "c.json"))
        p.start()
        self.addCleanup(p.stop)
        self.addCleanup(self.dir.cleanup)

    async def test_second_call_uses_cache(self):
        fetch = mock.AsyncMock(return_value={"a": 1})
        self.assertEqual(await oc.cached("k", fetch), {"a": 1})
        self.assertEqual(await oc.cached("k", fetch), {"a": 1})
        fetch.assert_awaited_once()

    async def test_expired_entry_is_refreshed(self):
        fetch = mock.AsyncMock(side_effect=[{"v": 1}, {"v": 2}])
        await oc.cached("k", fetch, ttl=0)
        self.assertEqual(await oc.cached("k", fetch, ttl=0), {"v": 2})

    async def test_stale_data_served_when_network_fails(self):
        await oc.cached("k", mock.AsyncMock(return_value={"v": 1}), ttl=0)
        broken = mock.AsyncMock(side_effect=OSError("down"))
        self.assertEqual(await oc.cached("k", broken, ttl=0), {"v": 1})

    async def test_error_without_cache_propagates_and_none_not_cached(self):
        with self.assertRaises(OSError):
            await oc.cached("x", mock.AsyncMock(side_effect=OSError("down")))
        none_fetch = mock.AsyncMock(return_value=None)
        self.assertIsNone(await oc.cached("y", none_fetch))
        self.assertIsNone(await oc.cached("y", none_fetch))
        self.assertEqual(none_fetch.await_count, 2)


if __name__ == "__main__":
    unittest.main()
