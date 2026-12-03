#!/usr/bin/env python3
"""マウントしたボリューム（共有ストレージ・NAS・外付けドライブ）の索引。

「あの素材どこ？」に、ファイル・フォルダの**置き場**で答えるための索引。
運用者が `file_index.volumes` に書いたボリュームだけを扱う（既定は空＝何もしない）。

**中身は読まない。** 持つのはパス・サイズ・更新日だけで、回答のときに
マウントを触らない。理由は2つ:
  - ネットワーク越しのマウントは転送が遅く、会話の待ち時間に入れられない
  - 数GBの動画のような巨大ファイルがあり、開くと事故る

索引は1日1回 `python -m core.file_index_build` が作り直す。マウントは
ログアウトや再起動で消えるので、**0件で返ったら前回の索引を残す**
（消すと「ファイルが無い」と嘘を答えることになる）。
答えには必ず索引の古さを添える（`age_note`）。

単体テスト: python -m unittest core.test_file_index -v
"""

import ntpath
import os
import posixpath
import sqlite3
from datetime import datetime
from urllib.parse import quote

from core import db
from core import kana
from core import reminders

STALE_HOURS = 48          # これより古い索引は「古い」と断って答える
SEARCH_LIMIT = 20
BIG_BYTES = 100 * 1024 ** 2   # これを超えたら大きさを添えて注意する


# ------------------------------------------------------------------ 設定

def config(cfg=None):
    """config.json の file_index 設定（{"enabled", "volumes"}）。

    volumes は人が手で書くリストなので、1件壊れていても残りは使えるように
    壊れた行は黙って飛ばす（設定ミスでBOTが起動しなくなるのを避ける）。
    """
    src = (cfg or {}).get("file_index")
    if not isinstance(src, dict):
        src = {}
    return {"enabled": bool(src.get("enabled")),
            "volumes": _volumes(src.get("volumes"))}


def _volumes(raw):
    """[{name, path, url_prefix, exclude}] に正規化する。"""
    if not isinstance(raw, list):
        return []
    out, seen = [], set()
    for item in raw:
        if not isinstance(item, dict):
            continue
        name = str(item.get("name") or "").strip()
        path = str(item.get("path") or "").strip()
        # 名前は答えに出す見出し、パスは歩く先。どちらも無いと扱えない。
        # 名前が重複すると索引が混ざる（PKが (volume, path)）ので先着のみ
        if not name or not path or name in seen:
            continue
        seen.add(name)
        exclude = item.get("exclude")
        exclude = exclude if isinstance(exclude, list) else []
        out.append({
            "name": name, "path": path,
            "url_prefix": str(item.get("url_prefix") or "").strip(),
            "exclude": tuple(str(x).strip() for x in exclude if str(x).strip()),
        })
    return out


def volume_urls(volumes):
    """render に渡す {ボリューム名: リンクの先頭}（空文字はリンク無し）。"""
    return {v["name"]: v["url_prefix"] for v in volumes or ()
            if v.get("url_prefix")}


def _mtime(epoch):
    return reminders.fmt(datetime.fromtimestamp(epoch))


# ------------------------------------------------------------------ 索引を作る

def rel_path(mount, full, sep=os.sep):
    """マウント相対のパス。区切りは常に "/"（表示とDBに OS 差を混ぜない）。

    sep で OS の流儀を選ぶ（既定は実行中のOS。Windows なら ntpath、
    それ以外は posixpath ＝どちらも os.path と同じもの）。Windows の挙動を
    macOS/Linux からもテストできるように、os.path ではなくこちらで選ぶ。

    別ドライブ同士だと relpath は ValueError を投げる（Windows）。
    マウントの外を指していたときと合わせて None を返し、その1件だけを飛ばす。
    """
    mod = ntpath if sep == "\\" else posixpath
    try:
        rel = mod.relpath(full, mount)
    except ValueError:
        return None
    if rel == ".." or rel.startswith(".." + sep):   # マウントの外
        return None
    return rel.replace(sep, "/")


def crawl(mount, *, exclude=(), on_error=None):
    """mount の下を順番に歩いて {path,name,is_dir,size,mtime} を返す。

    os.walk を1本で回す（並列にするとネットワーク越しのマウントで
    「開けるファイル数の上限」に当たる。実測で数十フォルダが
    Too many open files で落ちた）。中身は開かない。
    読めないフォルダは on_error に渡して飛ばす＝途中で止めない。
    """
    mount = os.path.normpath(mount)
    exclude = set(exclude or ())
    report = on_error if on_error is not None else (lambda _e: None)

    def entry(full, name, is_dir):
        rel = rel_path(mount, full)
        if rel is None:
            return None
        try:
            st = os.stat(full)
        except OSError as e:
            report(e)
            return None
        return {"path": rel, "name": name, "is_dir": is_dir,
                "size": 0 if is_dir else st.st_size,
                "mtime": _mtime(st.st_mtime)}

    for dirpath, dirnames, filenames in os.walk(mount, onerror=report):
        dirnames[:] = sorted(d for d in dirnames
                             if d not in exclude and not d.startswith("."))
        for name in dirnames:
            row = entry(os.path.join(dirpath, name), name, True)
            if row is not None:
                yield row
        for name in sorted(filenames):
            if name.startswith("."):
                continue
            row = entry(os.path.join(dirpath, name), name, False)
            if row is not None:
                yield row


def save(db_path, volume, rows, now=None):
    """1ボリュームの索引を作り直す。

    0件なら前回の索引を残して 0 を返す（マウント切れ）。ボリュームごとに
    独立して入れ替えるので、1つが外れていても他のボリュームは生きている。
    """
    rows = list(rows)
    if not rows:
        return 0
    stamp = reminders.fmt(now or reminders.now_jst())
    with db.connect(db_path) as conn:
        conn.execute("DELETE FROM indexed_files WHERE volume=?", (volume,))
        conn.executemany(
            "INSERT OR REPLACE INTO indexed_files"
            " (volume, path, name, is_dir, size, mtime, indexed_at)"
            " VALUES (?,?,?,?,?,?,?)",
            [(volume, r["path"], r["name"], 1 if r["is_dir"] else 0,
              int(r["size"] or 0), r["mtime"], stamp) for r in rows])
    return len(rows)


# ------------------------------------------------------------------ 索引を引く

def tokens(query):
    return [t for t in (query or "").replace("　", " ").split() if t]


def _names_clause(volumes):
    """設定にあるボリュームだけを見る条件（外したボリュームの残骸を出さない）。"""
    names = [v["name"] if isinstance(v, dict) else str(v)
             for v in (volumes or ())]
    if not names:
        return "", []
    return (" AND volume IN (" + ",".join("?" * len(names)) + ")", names)


def indexed_at(conn, volumes=None):
    """索引の古さに使う日時。**いちばん古いボリューム**を名乗る。

    新しい方を名乗ると、古い索引の分まで「最新」に見えてしまう
    （答えに添える古さは、常に悪い方に倒す）。
    """
    where, args = _names_clause(volumes)
    row = conn.execute(
        f"SELECT min(indexed_at) FROM indexed_files WHERE 1=1{where}",
        args).fetchone()
    return row[0] if row else None


def glossary_pairs(conn):
    """人が単語帳で教えた言い換え（誤表記→正表記）。両向きに使う。"""
    out = {}
    try:
        rows = conn.execute("SELECT wrong, correct FROM glossary").fetchall()
    except sqlite3.Error:
        return out
    for wrong, correct in rows:
        if wrong and correct:
            out.setdefault(wrong, []).append(correct)
            out.setdefault(correct, []).append(wrong)
    return out


def search(conn, query, *, limit=SEARCH_LIMIT, volumes=None):
    """全部の語を含むパスを返す。場所を聞かれることが多いのでフォルダを先に。

    語はそのまま引かず、ひらがな・カタカナ・ローマ字・英語に広げてから引く
    （ファイル名はアルファベットが多いのに、聞くのは日本語）。
    """
    toks = tokens(query)
    if not toks:
        return []
    extra = glossary_pairs(conn)
    forms = [kana.variants(t, extra=extra) for t in toks]
    where, name_hit, args, name_args = [], [], [], []
    for group in forms:
        likes = [f"%{v.lower()}%" for v in group]
        where.append("(" + " OR ".join(["lower(path) LIKE ?"] * len(likes)) + ")")
        name_hit.append("(" + " OR ".join(["lower(name) LIKE ?"] * len(likes)) + ")")
        args += likes
        name_args += likes
    vol_where, vol_args = _names_clause(volumes)
    rows = conn.execute(
        f"SELECT volume, path, name, is_dir, size, mtime FROM indexed_files"
        f" WHERE {' AND '.join(where)}{vol_where}"
        f" ORDER BY ({' + '.join(name_hit)}) DESC, is_dir DESC, mtime DESC, path"
        f" LIMIT ?", args + vol_args + name_args + [limit]).fetchall()
    return [{"volume": r[0], "path": r[1], "name": r[2], "is_dir": bool(r[3]),
             "size": r[4], "mtime": r[5]} for r in rows]


# ------------------------------------------------------------------ 人に見せる

def url_of(row, url_prefix):
    """フォルダを開くURL。ファイルは置き場（親フォルダ）を指す。

    url_prefix が無いボリューム（外付けドライブ等）では空を返す＝場所だけ答える。
    """
    if not url_prefix:
        return ""
    path = row["path"] if row["is_dir"] else os.path.dirname(row["path"])
    return url_prefix + quote("/" + path)


def size_text(n):
    if n >= 1024 ** 3:
        return f"{n / 1024 ** 3:.1f}GB"
    if n >= 1024 ** 2:
        return f"{n / 1024 ** 2:.0f}MB"
    return f"{max(n, 0) // 1024}KB"


def age_hours(stamp, now):
    if not stamp:
        return None
    try:
        return (now - reminders.parse_dt(stamp)).total_seconds() / 3600
    except (ValueError, TypeError):
        return None


def age_note(stamp, now):
    """索引の古さ。無ければ「索引が無い」と言わせる（無い≠ファイルが無い）。"""
    hours = age_hours(stamp, now)
    if hours is None:
        return ("ファイルの索引がまだ作られていないか、前回の作成に失敗している。"
                "「ファイルが無い」とは答えず、索引が無いことを伝える")
    if hours >= STALE_HOURS:
        note = f"索引が古い（{int(hours / 24)}日前）ので、その後の変更は入っていない"
    elif hours >= 1:
        note = f"索引は{int(hours)}時間前のもの"
    else:
        note = f"索引は{int(hours * 60)}分前のもの"
    return note + "。中身は見ていないので、場所だけ答える"


def render(rows, query, stamp, now=None, urls=None):
    """ツールの戻り値に載せる本文。どのボリュームの話かを必ず書く。"""
    now = now or reminders.now_jst()
    urls = urls or {}
    note = age_note(stamp, now)
    if not rows:
        head = (f"「{query}」はファイルの索引に見つかりません" if stamp
                else f"ファイルの索引を「{query}」で引けません")
        return f"{head}\n-- {note}"
    lines = [f"「{query}」に当たるファイル・フォルダ（{len(rows)}件）"]
    for r in rows:
        mark = "[フォルダ]" if r["is_dir"] else "[ファイル]"
        extra = "" if r["is_dir"] else "  " + size_text(r["size"])
        if not r["is_dir"] and r["size"] >= BIG_BYTES:
            extra += "（大きいので共有はリンクで）"
        lines.append(f"{mark} {r.get('volume') or '?'}: {r['path']}{extra}")
        url = url_of(r, urls.get(r.get("volume")))
        if url:
            lines.append(f"   {url}")
    return "\n".join(lines) + f"\n-- {note}"


def find(db_path, query, *, volumes=None, limit=SEARCH_LIMIT, now=None):
    """ツールから呼ぶ入口。索引（DB）だけを見る＝マウントは触らない。"""
    volumes = list(volumes or ())
    if not volumes:
        return {"ok": False,
                "error": "ファイル索引のボリュームが設定されていない"
                         "（全体設定の file_index.volumes）"}
    with db.connect(db_path) as conn:
        try:
            rows = search(conn, query, limit=limit, volumes=volumes)
            stamp = indexed_at(conn, volumes)
        except sqlite3.Error:
            # 索引を1度も作っていないDB（テーブルが無い）でも落ちない。
            # 「索引が無い」は「ファイルが無い」ではないので ok:true で返す
            rows, stamp = [], None
    return {"ok": True, "hits": len(rows),
            "message": render(rows, query, stamp, now, volume_urls(volumes))}
