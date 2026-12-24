"""実行: python -m unittest discover tests"""
import json
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import files
import store


class FilesTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name) / "data"
        patcher = mock.patch.object(store, "DATA_FILE", self.dir / "tasks.json")
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_add_update_delete(self):
        self.assertEqual(files.load(), [])
        files.add({"name": " a ", "location": "https://example.com/"})
        files.add({"name": "b", "location": "x", "category": "c", "summary": "s"})
        self.assertEqual(files.load()[0], {"id": 1, "name": "a", "category": "",
                                           "location": "https://example.com/", "summary": ""})
        files.update(1, {"location": ' "C:\\a b.txt" '})
        self.assertEqual(files.load()[0]["location"], "C:\\a b.txt")
        files.delete(1)
        self.assertEqual([f["id"] for f in files.load()], [2])
        with self.assertRaises(KeyError):
            files.delete(1)

    def test_rejects_bad_input(self):
        files.add({"name": "a", "location": "x"})
        for changes in ({}, {"id": 2}, {"name": ""}, {"location": '""'}, {"summary": None}):
            with self.subTest(changes), self.assertRaises(ValueError):
                files.update(1, changes)
        with self.assertRaisesRegex(ValueError, "場所"):
            files.add({"name": "a"})
        self.assertEqual(len(files.load()), 1)

    def test_load_rejects_broken_data(self):
        good = {"id": 1, "name": "a", "category": "", "location": "x", "summary": ""}
        self.dir.mkdir()
        for data in ({}, [{"id": 1}], [{**good, "summary": None}], [good, good]):
            with self.subTest(data):
                (self.dir / "files.json").write_text(json.dumps(data), encoding="utf-8")
                with self.assertRaisesRegex(ValueError, "files.json"):
                    files.load()

    def test_backup_is_separate_from_tasks(self):
        store.add("t")
        store.add("t2")
        files.add({"name": "a", "location": "x"})
        files.update(1, {"name": "b"})
        today = date.today().isoformat()
        self.assertEqual(sorted(p.name for p in (self.dir / "backup").iterdir()),
                         [f"files-{today}.json", f"tasks-{today}.json"])
        self.assertTrue((self.dir / "files.json.bak").exists())
        self.assertEqual(len(store.load()), 2)


if __name__ == "__main__":
    unittest.main()
