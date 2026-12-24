"""資料(名前、分類、場所、概要)の読み書きと入力チェック。画面には依存しない。"""
import json

import store

KEYS = ("name", "category", "location", "summary")
REQUIRED = {"name": "資料名", "location": "場所"}


def _path():
    return store.DATA_FILE.with_name("files.json")


def load():
    if not _path().exists():
        return []
    files = json.loads(_path().read_text(encoding="utf-8-sig"))
    if not isinstance(files, list):
        raise ValueError("files.json は配列にしてください")
    seen = set()
    for file in files:
        if (not isinstance(file, dict) or type(file.get("id")) is not int
                or any(not isinstance(file.get(key), str) for key in KEYS)):
            raise ValueError(f"files.json に項目が足りないか、形式が不正な資料があります: {file}")
        if file["id"] in seen:
            raise ValueError(f"files.json の id {file['id']} が重複しています")
        seen.add(file["id"])
    return files


def _clean(key, value):
    if not isinstance(value, str):
        raise ValueError("資料の項目は文字列にしてください")
    value = value.strip()
    # エクスプローラーの「パスのコピー」で付く引用符を外す
    if key == "location" and len(value) >= 2 and value[0] == value[-1] == '"':
        value = value[1:-1].strip()
    if key in REQUIRED and not value:
        raise ValueError(f"{REQUIRED[key]}を入力してください")
    return value


def _check_keys(values):
    if not isinstance(values, dict) or not values or set(values) - set(KEYS):
        raise ValueError("変更できない項目が含まれています")


def add(values):
    _check_keys(values)
    files = load()
    file = {"id": max((f["id"] for f in files), default=0) + 1}
    for key in KEYS:
        file[key] = _clean(key, values.get(key, ""))
    files.append(file)
    store.save_json(_path(), files)
    return file


def update(file_id, changes):
    _check_keys(changes)
    files = load()
    file = _find(files, file_id)
    for key, value in changes.items():
        file[key] = _clean(key, value)
    store.save_json(_path(), files)
    return file


def delete(file_id):
    files = load()
    files.remove(_find(files, file_id))
    store.save_json(_path(), files)
    return {"deleted": [file_id]}


def _find(files, file_id):
    file = next((f for f in files if f["id"] == file_id), None)
    if file is None:
        raise KeyError(file_id)
    return file
