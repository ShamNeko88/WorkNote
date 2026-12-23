"""実行: python -m unittest discover tests"""
import csv
import io
import json
import sys
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import store


class StoreTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.file = Path(tmp.name) / "data" / "tasks.json"
        patcher = mock.patch.object(store, "DATA_FILE", self.file)
        patcher.start()
        self.addCleanup(patcher.stop)

    def write(self, *tasks):
        base = {"title": "t", "due": None, "status": "未着手", "memo": "",
                "created": "2026-01-01", "completed": None}
        self.file.parent.mkdir(exist_ok=True)
        self.file.write_text(json.dumps([{**base, **t} for t in tasks]), encoding="utf-8")

    def rows(self):
        return {r["id"]: r for r in store.view()}

    # 読み込み
    def test_old_file_without_new_keys(self):
        self.write({"id": 1, "due": "2026-01-05"})
        task = store.load()[0]
        self.assertIsNone(task["start"])
        self.assertIsNone(task["parent"])
        self.assertIsNone(task["estimate"])
        self.assertIsNone(task["actual"])

    def test_load_rejects_broken_data(self):
        cases = {
            "存在しません": [{"id": 1, "parent": 9}],
            "親にできません": [{"id": 1, "parent": 2}, {"id": 2, "parent": 1}],
            "より後": [{"id": 1, "start": "2026-01-06", "due": "2026-01-05"}],
            "重複": [{"id": 1}, {"id": 1}],
            "予定工数": [{"id": 1, "estimate": "3"}],
            "実績工数": [{"id": 1, "actual": -1}],
            "YYYY-MM-DD": [{"id": 1, "start": "2026/01/06"}],
        }
        for message, tasks in cases.items():
            with self.subTest(message):
                self.write(*tasks)
                with self.assertRaisesRegex(ValueError, message):
                    store.load()

    # 追加と変更
    def test_add(self):
        a = store.add("a", "2026-01-05", " m ", "2026-01-05")
        b = store.add("b", parent=a["id"])
        self.assertEqual((a["start"], a["due"], a["memo"]), ("2026-01-05", "2026-01-05", "m"))
        self.assertEqual(b["parent"], a["id"])

    def test_invalid_change_is_not_saved(self):
        a = store.add("a", "2026-01-05")["id"]
        b = store.add("b", parent=a)["id"]
        c = store.add("c", parent=b)["id"]
        before = self.file.read_bytes()
        for changes in ({"parent": a}, {"parent": b}, {"parent": c}, {"parent": 99}, {"parent": "2"},
                        {"parent": True}, {"start": "2026-01-06"}, {"start": "x"}, {"title": " "},
                        {"memo": None}, {"estimate": -1}, {"actual": "1"}, {"actual": True},
                        {"actual": float("nan")}, {"estimate": float("inf")}, {"status": "x"}, {"id": 5}, {}):
            with self.subTest(changes), self.assertRaises(ValueError):
                store.update(a, changes)
        with self.assertRaises(ValueError):
            store.add("d", "2026-01-05", start="2026-01-06")
        self.assertEqual(self.file.read_bytes(), before)

    def test_update(self):
        a = store.add("a")["id"]
        b = store.add("b")["id"]
        task = store.update(b, {"title": " 新 ", "memo": "x", "start": "2026-01-01", "parent": a})
        self.assertEqual((task["title"], task["memo"], task["start"], task["parent"]),
                         ("新", "x", "2026-01-01", a))
        self.assertIsNone(store.update(b, {"parent": None, "start": ""})["parent"])
        self.assertIsNotNone(store.update(b, {"status": "完了"})["completed"])
        self.assertIsNone(store.update(b, {"status": "進行中"})["completed"])
        with self.assertRaises(KeyError):
            store.update(99, {"title": "x"})

    def test_delete_removes_descendants(self):
        a = store.add("a")["id"]
        b = store.add("b", parent=a)["id"]
        c = store.add("c", parent=b)["id"]
        d = store.add("d")["id"]
        self.assertEqual(sorted(store.delete(a)["deleted"]), [a, b, c])
        self.assertEqual([t["id"] for t in store.load()], [d])
        with self.assertRaises(KeyError):
            store.delete(a)

    # 計算値
    def test_parent_span_and_progress(self):
        self.write(
            {"id": 1, "start": "2020-01-01", "due": "2020-01-02", "status": "完了"},  # 自分の日付と状態は使わない
            {"id": 2, "parent": 1},
            {"id": 3, "parent": 2, "start": "2026-01-10", "due": "2026-01-20", "status": "完了"},
            {"id": 4, "parent": 2, "due": "2026-01-05"},   # 期限だけ
            {"id": 5, "parent": 1, "start": "2026-02-01"},  # 開始日だけ
            {"id": 6, "parent": 1},
        )
        rows = self.rows()
        self.assertEqual((rows[2]["from"], rows[2]["to"], rows[2]["progress"]),
                         ("2026-01-05", "2026-01-20", 50))
        self.assertEqual((rows[1]["from"], rows[1]["to"]), ("2026-01-05", "2026-02-01"))
        self.assertEqual((rows[1]["leaves_done"], rows[1]["leaves"], rows[1]["progress"]), (1, 4, 25))
        self.assertEqual((rows[4]["from"], rows[4]["to"]), (None, "2026-01-05"))

    def test_parent_without_dates(self):
        self.write({"id": 1}, {"id": 2, "parent": 1})
        self.assertEqual((self.rows()[1]["from"], self.rows()[1]["to"]), (None, None))

    def test_view_order_and_level(self):
        self.write({"id": 1}, {"id": 2, "due": "2026-01-02"}, {"id": 3, "parent": 2},
                   {"id": 4, "parent": 2, "due": "2026-01-01"})
        self.assertEqual([(r["id"], r["level"]) for r in store.view()], [(2, 1), (4, 2), (3, 2), (1, 1)])

    def test_computed_values_are_not_saved(self):
        a = store.add("a")["id"]
        store.add("b", "2026-01-05", parent=a)
        store.view()
        store.update(a, {"memo": "x"})
        self.assertEqual(set(json.loads(self.file.read_text(encoding="utf-8"))[0]),
                         {*store.KEYS, "start", "parent", "estimate", "actual"})

    def test_effort(self):
        a = store.add("a", estimate=99)["id"]
        b = store.add("b", parent=a, estimate=0.1)["id"]
        c = store.add("c", parent=a, estimate=0.2)["id"]
        d = store.add("d", parent=a)["id"]
        self.assertEqual(store.update(b, {"actual": 1.005 + 0.1})["actual"], round(1.105, 2))
        store.update(b, {"actual": 1.1})
        store.update(d, {"actual": 5})
        rows = self.rows()
        # 親自身の99は数えない。差は両方入っている b だけ
        self.assertEqual([rows[a][k] for k in ("est", "act", "diff")], [0.3, 6.1, 1.0])
        self.assertEqual([rows[c][k] for k in ("est", "act", "diff")], [0.2, None, None])
        self.assertIsNone(store.update(b, {"actual": None})["actual"])
        self.assertEqual(store.update(b, {"actual": 0})["actual"], 0)
        store.add("e", parent=c)
        self.assertEqual([self.rows()[c][k] for k in ("est", "act", "diff")], [None, None, None])

    # CSV
    def test_csv(self):
        a = store.add('親"1",x', memo="1行目\n2行目")["id"]
        store.add("=1+1", "2026-01-05", "- 箇条書き", "2026-01-01", a)
        store.update(2, {"estimate": 3, "actual": 1.5})
        data = store.to_csv()
        self.assertTrue(data.startswith(b"\xef\xbb\xbf"))
        rows = list(csv.reader(io.StringIO(data.decode("utf-8-sig"), newline="")))
        self.assertEqual(rows[0], list(store.CSV_HEADER))
        self.assertEqual(rows[1][:9], ["1", "", "1", '親"1",x', "2026-01-01", "2026-01-05",
                                       "未着手", "0", "1行目\n2行目"])
        self.assertEqual(rows[1][-3:], ["3", "1.5", "-1.5"])
        self.assertEqual((rows[2][1], rows[2][2], rows[2][3], rows[2][8]),
                         ("1", "2", "'=1+1", "'- 箇条書き"))

    def test_日ごとのバックアップ(self):
        folder = self.file.parent / "backup"

        def on(day):
            fake = mock.Mock(wraps=date)
            fake.today.return_value = day
            return mock.patch.object(store, "date", fake)

        first = date(2026, 1, 1)
        with on(first):
            store.add("a")
            self.assertFalse(folder.exists())  # 元のファイルがないうちは作らない
            store.add("b")
            store.add("c")
        # その日の最初に残した内容を、後の保存で上書きしない
        saved = json.loads((folder / "tasks-2026-01-01.json").read_text(encoding="utf-8"))
        self.assertEqual([t["title"] for t in saved], ["a"])

        (folder / "メモ.json").write_text("x", encoding="utf-8")
        for i in range(1, 31):
            with on(first + timedelta(days=i)):
                store.update(1, {"memo": str(i)})
        names = sorted(f.name for f in folder.glob("tasks-*.json"))
        self.assertEqual((len(names), names[0], names[-1]),
                         (30, "tasks-2026-01-02.json", "tasks-2026-01-31.json"))
        self.assertTrue((folder / "メモ.json").exists())


if __name__ == "__main__":
    unittest.main()
