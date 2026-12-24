"""タスクの読み書きと入力チェック。画面には依存しない。"""
import csv
import io
import json
import math
import os
import shutil
from datetime import date
from pathlib import Path

DATA_FILE = Path(__file__).resolve().parent / "data" / "tasks.json"
BACKUP_DAYS = 30
STATUSES = ("未着手", "進行中", "完了")
KEYS = ("id", "title", "due", "status", "memo", "created", "completed")
CSV_HEADER = ("id", "親id", "階層", "タスク名", "開始日", "期限", "状態", "進捗(%)",
              "メモ", "作成日", "完了日", "予定(人日)", "実績(人日)", "差(人日)")


def load():
    if not DATA_FILE.exists():
        return []
    # utf-8-sig: メモ帳などでBOM付き保存されても読めるようにする
    tasks = json.loads(DATA_FILE.read_text(encoding="utf-8-sig"))
    if not isinstance(tasks, list):
        raise ValueError("tasks.json は配列にしてください")
    for task in tasks:
        _check_stored(task)
        # 項目がない古いデータは null として扱う
        for key in ("start", "parent", "estimate", "actual"):
            task.setdefault(key, None)
    _check_relations(tasks)
    return tasks


def _check_stored(task):
    """直接編集したファイルの誤りを、壊れた表示になる前に知らせる。"""
    if not isinstance(task, dict) or any(key not in task for key in KEYS):
        raise ValueError(f"tasks.json に項目が足りないタスクがあります: {task}")
    if not isinstance(task["id"], int) or task["status"] not in STATUSES:
        raise ValueError(f"tasks.json の id か status が不正です: {task}")


def _check_relations(tasks):
    """日付、工数、親子関係を確かめる。読み込み時と保存前の両方で使う。"""
    parents = {}
    for task in tasks:
        if task["id"] in parents:
            raise ValueError(f"id {task['id']} が重複しています")
        parents[task["id"]] = task["parent"]
    for task in tasks:
        name = f"「{task['title']}」(id {task['id']})"
        start, due = _date(task["start"], f"{name}の開始日"), _date(task["due"], f"{name}の期限")
        if start and due and start > due:
            raise ValueError(f"{name}の開始日が期限より後です")
        _effort(task["estimate"], f"{name}の予定工数")
        _effort(task["actual"], f"{name}の実績工数")
        seen = {task["id"]}
        parent = task["parent"]
        while parent is not None:
            if type(parent) is not int or parent not in parents:
                raise ValueError(f"{name}の親(id {parent})が存在しません")
            if parent in seen:
                raise ValueError(f"{name}は自分や子孫を親にできません")
            seen.add(parent)
            parent = parents[parent]


def _save(tasks):
    save_json(DATA_FILE, tasks)


def save_json(path, items):
    """バックアップを取ってから保存する。資料(files.py)でも使う。"""
    path.parent.mkdir(exist_ok=True)
    if path.exists():
        shutil.copyfile(path, path.with_suffix(".json.bak"))
        _backup_daily(path)
    # 一時ファイルに書いてから置き換え、書き込み途中の破損を防ぐ
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(items, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, path)


def _backup_daily(path):
    """その日の最初の保存前の内容を残す。古いものは BACKUP_DAYS 個を超えた分だけ消す。"""
    folder = path.parent / "backup"
    backup = folder / f"{path.stem}-{date.today().isoformat()}.json"
    if backup.exists():
        return
    folder.mkdir(exist_ok=True)
    shutil.copyfile(path, backup)
    # 名前が日付のものだけを対象にし、手で置いたファイルは消さない
    for old in sorted(folder.glob(f"{path.stem}-????-??-??.json"))[:-BACKUP_DAYS]:
        old.unlink()


def _title(value):
    if not isinstance(value, str) or not value.strip():
        raise ValueError("タスク名を入力してください")
    return value.strip()


def _memo(value):
    if not isinstance(value, str):
        raise ValueError("メモは文字列にしてください")
    return value.strip()


def _date(value, label):
    if value in (None, ""):
        return None
    try:
        if date.fromisoformat(value).isoformat() == value:
            return value
    except (TypeError, ValueError):
        pass
    raise ValueError(f"{label}は YYYY-MM-DD で指定してください")


def _effort(value, label):
    """工数(人日)。小数第2位までに丸める。"""
    if value in (None, ""):
        return None
    if type(value) not in (int, float) or not math.isfinite(value) or not 0 <= value <= 99999:
        raise ValueError(f"{label}は0以上99999以下の数字で指定してください")
    value = round(value, 2)
    return int(value) if value == int(value) else value


def add(title, due=None, memo="", start=None, parent=None, estimate=None):
    tasks = load()
    task = {
        "id": max((t["id"] for t in tasks), default=0) + 1,
        "title": _title(title),
        "start": _date(start, "開始日"),
        "due": _date(due, "期限"),
        "status": STATUSES[0],
        "memo": _memo(memo),
        "parent": parent,
        "estimate": _effort(estimate, "予定工数"),
        "actual": None,
        "created": date.today().isoformat(),
        "completed": None,
    }
    tasks.append(task)
    _check_relations(tasks)
    _save(tasks)
    return task


def update(task_id, changes):
    """タスクを変更する。完了日は状態に合わせて自動で設定する。"""
    editable = {"title", "memo", "start", "due", "status", "parent", "estimate", "actual"}
    if not isinstance(changes, dict) or not changes or set(changes) - editable:
        raise ValueError("変更できない項目が含まれています")
    tasks = load()
    task = _find(tasks, task_id)
    if "title" in changes:
        task["title"] = _title(changes["title"])
    if "memo" in changes:
        task["memo"] = _memo(changes["memo"])
    if "start" in changes:
        task["start"] = _date(changes["start"], "開始日")
    if "due" in changes:
        task["due"] = _date(changes["due"], "期限")
    if "estimate" in changes:
        task["estimate"] = _effort(changes["estimate"], "予定工数")
    if "actual" in changes:
        task["actual"] = _effort(changes["actual"], "実績工数")
    if "parent" in changes:
        task["parent"] = changes["parent"]
    if "status" in changes:
        status = changes["status"]
        if status not in STATUSES:
            raise ValueError("状態が不正です")
        if status != task["status"]:
            task["completed"] = date.today().isoformat() if status == "完了" else None
        task["status"] = status
    _check_relations(tasks)
    _save(tasks)
    return task


def delete(task_id):
    """タスクを子孫ごと削除し、削除した id を返す。"""
    tasks = load()
    _find(tasks, task_id)
    children = _children(tasks)
    removed = [task_id]
    for i in removed:  # 走査しながら子孫を足していく
        removed.extend(child["id"] for child in children.get(i, []))
    _save([t for t in tasks if t["id"] not in removed])
    return {"deleted": removed}


def _find(tasks, task_id):
    task = next((t for t in tasks if t["id"] == task_id), None)
    if task is None:
        raise KeyError(task_id)
    return task


def _children(tasks):
    children = {}
    for task in tasks:
        children.setdefault(task["parent"], []).append(task)
    return children


def view():
    """表示用の一覧。親子順に並べて計算値を付ける。計算値は保存しない。

    level: 階層(最上位が1)
    from / to: 期間。親は子から計算し、末端は自分の開始日と期限
    leaves / leaves_done: 末端タスクの総数と完了数(末端は自分だけを数える)
    progress: 進捗(%)。端数は切り捨て
    est / act / diff: 予定工数、実績工数、差(実績 - 予定)。親は末端の合計。
        差は、予定と実績が両方あるタスクだけで計算する
    """
    children = _children(load())

    def visit(task, level):
        groups = [visit(child, level + 1) for child in children.get(task["id"], [])]
        row = {**task, "level": level}
        if groups:
            subs = [group[0] for group in groups]
            # 片方の日付しかない子は、その1日だけの期間とみなす
            row["from"] = min((d for s in subs if (d := s["from"] or s["to"])), default=None)
            row["to"] = max((d for s in subs if (d := s["to"] or s["from"])), default=None)
            row["leaves"] = sum(s["leaves"] for s in subs)
            row["leaves_done"] = sum(s["leaves_done"] for s in subs)
            for key in ("est", "act", "diff"):
                row[key] = _sum(s[key] for s in subs)
        else:
            row["from"], row["to"] = task["start"], task["due"]
            row["leaves"], row["leaves_done"] = 1, int(task["status"] == "完了")
            est, act = task["estimate"], task["actual"]
            row["est"], row["act"] = est, act
            row["diff"] = None if est is None or act is None else round(act - est, 2)
        row["progress"] = row["leaves_done"] * 100 // row["leaves"]
        return [row] + _flatten(groups)

    return _flatten([visit(task, 1) for task in children.get(None, [])])


def _sum(values):
    """未入力を除いた合計。すべて未入力なら None。"""
    values = [v for v in values if v is not None]
    return round(sum(values), 2) if values else None


def _flatten(groups):
    """同じ階層を期限順(期限なしは末尾)に並べ、子孫ごと1列につなげる。"""
    groups.sort(key=lambda g: (g[0]["to"] or "9999-99-99", g[0]["id"]))
    return [row for group in groups for row in group]


def to_csv():
    """全タスクのCSV。Excelで開けるようBOM付きUTF-8にする。"""
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(CSV_HEADER)
    for r in view():
        writer.writerow([_cell(v) for v in (
            r["id"], r["parent"], r["level"], r["title"], r["from"], r["to"], r["status"],
            r["progress"], r["memo"], r["created"], r["completed"],
            r["est"], r["act"], r["diff"])])
    return out.getvalue().encode("utf-8-sig")


def _cell(value):
    # Excelが数式として実行しないようにする
    if isinstance(value, str) and value.startswith(("=", "+", "-", "@", "\t", "\r")):
        return "'" + value
    return value
