"""タスクの読み書きと入力チェック。画面には依存しない。"""
import json
import os
import shutil
from datetime import date
from pathlib import Path

DATA_FILE = Path(__file__).resolve().parent / "data" / "tasks.json"
STATUSES = ("未着手", "進行中", "完了")
KEYS = ("id", "title", "due", "status", "memo", "created", "completed")


def load():
    if not DATA_FILE.exists():
        return []
    # utf-8-sig: メモ帳などでBOM付き保存されても読めるようにする
    tasks = json.loads(DATA_FILE.read_text(encoding="utf-8-sig"))
    if not isinstance(tasks, list):
        raise ValueError("tasks.json は配列にしてください")
    for task in tasks:
        _check_stored(task)
    return tasks


def _check_stored(task):
    """手やAIで直接編集したファイルの誤りを、壊れた表示になる前に知らせる。"""
    if not isinstance(task, dict) or any(key not in task for key in KEYS):
        raise ValueError(f"tasks.json に項目が足りないタスクがあります: {task}")
    if not isinstance(task["id"], int) or task["status"] not in STATUSES:
        raise ValueError(f"tasks.json の id か status が不正です: {task}")


def _save(tasks):
    DATA_FILE.parent.mkdir(exist_ok=True)
    if DATA_FILE.exists():
        shutil.copyfile(DATA_FILE, DATA_FILE.with_suffix(".json.bak"))
    # 一時ファイルに書いてから置き換え、書き込み途中の破損を防ぐ
    tmp = DATA_FILE.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(tasks, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, DATA_FILE)


def _title(value):
    if not isinstance(value, str) or not value.strip():
        raise ValueError("タスク名を入力してください")
    return value.strip()


def _due(value):
    if value in (None, ""):
        return None
    if not isinstance(value, str) or date.fromisoformat(value).isoformat() != value:
        raise ValueError("期限は YYYY-MM-DD で指定してください")
    return value


def add(title, due=None, memo=""):
    if not isinstance(memo, str):
        raise ValueError("メモは文字列にしてください")
    tasks = load()
    task = {
        "id": max((t["id"] for t in tasks), default=0) + 1,
        "title": _title(title),
        "due": _due(due),
        "status": STATUSES[0],
        "memo": memo.strip(),
        "created": date.today().isoformat(),
        "completed": None,
    }
    tasks.append(task)
    _save(tasks)
    return task


def update(task_id, changes):
    """期限と状態を変更する。完了日は状態に合わせて自動で設定する。"""
    if not isinstance(changes, dict) or not changes or set(changes) - {"due", "status"}:
        raise ValueError("変更できるのは due と status だけです")
    tasks = load()
    task = next((t for t in tasks if t["id"] == task_id), None)
    if task is None:
        raise KeyError(task_id)
    if "due" in changes:
        task["due"] = _due(changes["due"])
    if "status" in changes:
        status = changes["status"]
        if status not in STATUSES:
            raise ValueError("状態が不正です")
        if status != task["status"]:
            task["completed"] = date.today().isoformat() if status == "完了" else None
        task["status"] = status
    _save(tasks)
    return task
