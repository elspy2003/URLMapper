"""配置持久化测试。"""

import json
import tempfile
import unittest
from pathlib import Path

from urlmapper.config import AppEntry, Store, export_apps_config, import_apps_config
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

    def test_export_import_all_apps_config(self):
        source = [
            AppEntry(
                id="src1",
                name="strata-desktop.exe",
                path=r"D:\Strata\strata-desktop.exe",
                args="--threads 8",
                port=8899,
                mitm=True,
                use_upstream=True,
                upstream="127.0.0.1:7897",
                rules=[
                    Rule(
                        from_addr="https://github.com/",
                        to_addr="https://gh-proxy.org/https://github.com/",
                        enabled=True,
                        send_target_host=True,
                    ),
                    Rule(from_addr="https://huggingface.co", to_addr="https://hf-mirror.com", enabled=False),
                ],
            ),
            AppEntry(
                id="src2",
                name="msedge.exe",
                path=r"C:\Edge\msedge.exe",
                port=8900,
                rules=[Rule(from_addr="https://github.com", to_addr="https://gh-proxy.org/https://github.com")],
            ),
        ]
        exported = export_apps_config(source)
        self.assertEqual(exported["format"], "urlmapper-config")
        self.assertEqual(len(exported["apps"]), 2)
        self.assertNotIn("theme", exported)
        self.assertNotIn("window", exported)
        self.assertEqual(exported["apps"][1]["name"], "msedge.exe")
        self.assertEqual(exported["apps"][0]["port"], 8899)
        self.assertIn("id", exported["apps"][0])

        loaded = import_apps_config(json.loads(json.dumps(exported)))
        self.assertEqual([a.id for a in loaded], ["src1", "src2"])
        self.assertEqual([a.path for a in loaded], [r"D:\Strata\strata-desktop.exe", r"C:\Edge\msedge.exe"])
        self.assertEqual(loaded[0].args, "--threads 8")
        self.assertTrue(loaded[0].mitm)
        self.assertTrue(loaded[0].use_upstream)
        self.assertEqual(loaded[0].upstream, "127.0.0.1:7897")
        self.assertEqual([r.to_addr for r in loaded[0].rules], [r.to_addr for r in source[0].rules])
        self.assertFalse(loaded[0].rules[1].enabled)
        self.assertTrue(loaded[0].rules[0].send_target_host)
        self.assertEqual(loaded[1].port, 8900)
        self.assertEqual(len(loaded[1].rules), 1)

    def test_import_invalid_config_raises(self):
        cases = [
            {"app": {"path": r"C:\a.exe", "rules": []}},  # 旧版单应用格式
            {"apps": []},
            {"apps": [{"path": r"C:\a.exe", "port": 8899, "rules": [{"from": "", "to": "b.test"}]}]},
            {"apps": [{"path": r"C:\a.exe", "port": 8899}, {"path": r"C:\a.exe", "port": 8900}]},
            {"apps": [{"path": r"C:\a.exe", "port": 8899}, {"path": r"C:\b.exe", "port": 8899}]},
        ]
        for data in cases:
            with self.assertRaises(ValueError):
                import_apps_config(data)

    def test_load_repairs_duplicate_ids_and_ports(self):
        self.path.write_text(
            json.dumps(
                {
                    "version": 1,
                    "apps": [
                        {"id": "dup", "name": "strata-desktop.exe", "path": r"D:\Strata\strata-desktop.exe", "port": 8899},
                        {"id": "dup", "name": "msedge.exe", "path": r"C:\Edge\msedge.exe", "port": 8899},
                    ],
                }
            ),
            encoding="utf-8",
        )
        store = Store(self.path)
        self.assertEqual(len(store.apps), 2)
        self.assertNotEqual(store.apps[0].id, store.apps[1].id)
        self.assertNotEqual(store.apps[0].port, store.apps[1].port)
        self.assertEqual(store.apps[1].path, r"C:\Edge\msedge.exe")
        self.assertIs(store.find(store.apps[1].id), store.apps[1])
        # 修复结果已写回配置文件
        reloaded = Store(self.path)
        self.assertNotEqual(reloaded.apps[0].id, reloaded.apps[1].id)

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
