#!/usr/bin/env python3
"""Выгрузка результатов тренировок GrillKit для сайта с базой.

Читает базу GrillKit (SQLite) и собирает файл, который загружается на сайте
кнопкой «Импорт». Берутся только вопросы из банка real-interviews (id с ri-).

Запуск (в WSL, из папки grillkit):
    python3 grillkit_progress.py
    python3 grillkit_progress.py data/db/grillkit.db /mnt/d/grillkit-progress.json

Нужен только стандартный Python 3, ничего ставить не надо.
"""
import json
import os
import shutil
import sqlite3
import sys
import tempfile
from datetime import datetime, timezone

DB = sys.argv[1] if len(sys.argv) > 1 else "data/db/grillkit.db"
OUT = sys.argv[2] if len(sys.argv) > 2 else "grillkit-progress.json"
PREFIX = "ri-"


def open_copy(path):
    # Копия, чтобы не мешать работающему GrillKit и захватить свежие записи из -wal
    tmp = tempfile.mkdtemp()
    dst = os.path.join(tmp, "gk.db")
    shutil.copy(path, dst)
    for ext in ("-wal", "-shm"):
        if os.path.exists(path + ext):
            shutil.copy(path + ext, dst + ext)
    return sqlite3.connect(dst), tmp


def iso(v):
    # SQLite хранит дату строкой без часового пояса — это UTC
    if not v:
        return None
    try:
        d = datetime.fromisoformat(str(v).replace("Z", "+00:00"))
    except ValueError:
        return str(v)
    if d.tzinfo is None:
        d = d.replace(tzinfo=timezone.utc)
    return d.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def main():
    if not os.path.exists(DB):
        sys.exit(f"Не найдена база GrillKit: {DB}\nЗапусти из папки grillkit или укажи путь первым аргументом.")
    con, tmp = open_copy(DB)
    rows = con.execute(
        'SELECT theory_section_id, question_id, round, question_text, answer_text, score, feedback, created_at '
        'FROM answers WHERE question_id LIKE ? ORDER BY theory_section_id, "order", round',
        (PREFIX + "%",),
    ).fetchall()
    con.close()
    shutil.rmtree(tmp, ignore_errors=True)

    attempts = {}
    for sec, qid, rnd, q, a, score, fb, created in rows:
        created = iso(created)
        key = (sec, qid)
        att = attempts.setdefault(key, {"k": str(sec), "d": created, "r": []})
        att["r"].append({"q": q or "", "a": a or "", "s": score, "f": fb or ""})
        if created and (not att["d"] or created < att["d"]):
            att["d"] = created

    items = {}
    for (sec, qid), att in attempts.items():
        rounds = [r for r in att["r"] if r["s"] is not None]
        if not rounds or att["r"][0]["s"] is None:  # основной вопрос ещё не оценён
            continue
        att["r"] = rounds
        att["k"] = f"{sec}@{att['d']}"  # уникально даже после переустановки GrillKit
        att["avg"] = round(sum(r["s"] for r in rounds) / len(rounds), 2)
        items.setdefault(qid[len(PREFIX):], []).append(att)

    data = {
        "source": "grillkit",
        "version": 1,
        "exported": datetime.now(timezone.utc).isoformat(),
        "items": items,
    }
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False)
    total = sum(len(v) for v in items.values())
    print(f"Готово: {OUT} — {len(items)} вопросов, {total} попыток")


if __name__ == "__main__":
    main()
