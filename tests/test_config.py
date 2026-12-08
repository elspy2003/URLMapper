"""配置持久化测试。"""

import json
import tempfile
import unittest
from pathlib import Path

from urlmapper.config import AppEntry, Store
from urlmapper.rules import Rule


class StoreTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.path = Path(self._tmp.name) / "config.json"

    def tearDown(self):
        self._tmp.cleanup()

    def test_roundtrip(self):
        store = Store(self.path)
        app = store.add_app(r"C:\tools\demo.exe")
        app.rules.append(Rule(from_addr="cas-bridge.xethub.hf.co", to_addr="cas-bridge_2.xethub.hf.co"))
        app.args = "--threads 8"
        app.mitm = True
        app.use_upstream = True
        app.upstream = "127.0.0.1:7897"
        store.save()

        reloaded = Store(self.path)
        self.assertEqual(len(reloaded.apps), 1)
        entry = reloaded.apps[0]
        self.assertEqual(entry.name, "demo.exe")
        self.assertEqual(entry.args, "--threads 8")
        self.assertTrue(entry.mitm)
        self.assertTrue(entry.use_upstream)
        self.assertEqual(entry.upstream, "127.0.0.1:7897")
        self.assertEqual(len(entry.rules), 1)
        self.assertEqual(entry.rules[0].to_addr, "cas-bridge_2.xethub.hf.co")

    def test_ports_unique(self):
        store = Store(self.path)
        first = store.add_app(r"C:\a.exe")
        second = store.add_app(r"C:\b.exe")
        self.assertNotEqual(first.port, second.port)
        self.assertGreater(first.port, 1024)

    def test_remove(self):
        store = Store(self.path)
        app = store.add_app(r"C:\a.exe")
        store.remove_app(app.id)
        self.assertEqual(store.apps, [])
        self.assertEqual(Store(self.path).apps, [])

    def test_unknown_fields_ignored(self):
        self.path.write_text(
            json.dumps({"apps": [{"id": "x", "path": "C:/z.exe", "name": "z.exe", "future": 1}]}),
            encoding="utf-8",
        )
        store = Store(self.path)
        self.assertEqual(len(store.apps), 1)
        self.assertEqual(store.apps[0].path, "C:/z.exe")

    def test_app_from_dict_defaults(self):
        entry = AppEntry.from_dict({"path": "C:/x.exe"})
        self.assertTrue(entry.id)
        self.assertEqual(entry.name, "x.exe")
        self.assertEqual(entry.rules, [])


if __name__ == "__main__":
    unittest.main()
