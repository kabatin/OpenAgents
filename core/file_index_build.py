#!/usr/bin/env python3
"""マウントしたボリュームのファイル索引を作り直す（1日1回・cron 想定）。

    ./venv/bin/python -m core.file_index_build            # 設定した全ボリューム
    ./venv/bin/python -m core.file_index_build --dry-run  # 数えるだけで保存しない
    ./venv/bin/python -m core.file_index_build --volume 共有   # 1つだけ

中身は読まない。パス・サイズ・更新日だけを state/archive.db に入れる
（ネットワーク越しのマウントは転送が遅く、巨大ファイルを開くと事故る）。

マウントが外れているときは0件になるので、**前回の索引を残して**終わる。
消してしまうと、エージェントが「そんなファイルは無い」と嘘を答えることになる。
代わりに、答えには索引の古さが必ず添えられる（core/file_index.py の age_note）。

終了コード: 0=全部作り直せた / 1=1つ以上を作り直せなかった（マウント切れ等）
"""

import argparse
import os
import sys
import time

from core import config as app_config
from core import db
from core import file_index
from core import paths
from core import reminders

DB_PATH = paths.DB_PATH


def build_one(db_path, volume, *, dry_run=False, log=print):
    """1ボリューム分を歩いて保存する。Returns: True なら作り直せた。"""
    name, mount = volume["name"], volume["path"]
    stamp = reminders.fmt(reminders.now_jst())
    if not os.path.isdir(mount):
        log(f"{stamp} [{name}] マウントが見当たらない: {mount}（索引はそのまま）")
        return False

    errors = []
    started = time.time()
    rows = list(file_index.crawl(mount, exclude=volume["exclude"],
                                 on_error=errors.append))
    elapsed = time.time() - started
    folders = sum(1 for r in rows if r["is_dir"])
    total = sum(r["size"] for r in rows)
    log(f"{stamp} [{name}] 歩いた {len(rows)}件（フォルダ {folders}）"
        f" {total / 1024 ** 3:.0f}GB / {elapsed:.0f}秒"
        f" / 読めなかった {len(errors)}件")
    for e in errors[:5]:
        log(f"  skip: {e}")

    if dry_run:
        return True
    saved = file_index.save(db_path, name, rows)
    if saved == 0:
        log(f"[{name}] 0件だったので前回の索引を残した（マウント切れの可能性）")
        return False
    log(f"[{name}] 索引を作り直した: {saved}件")
    return True


def main(argv=None):
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n")[0])
    ap.add_argument("--dry-run", action="store_true", help="数えるだけで保存しない")
    ap.add_argument("--volume", default=None,
                    help="このボリュームだけを作り直す（既定は全部）")
    ap.add_argument("--db", default=DB_PATH, help="archive.db の場所")
    args = ap.parse_args(argv)

    cfg = file_index.config(app_config.load())
    volumes = cfg["volumes"]
    if not volumes:
        print("ファイル索引のボリュームが設定されていない"
              "（config.json の file_index.volumes / 管理画面の全体設定）")
        return 1
    if args.volume:
        volumes = [v for v in volumes if v["name"] == args.volume]
        if not volumes:
            print(f"そのボリュームは設定に無い: {args.volume}")
            return 1
    if not cfg["enabled"]:
        # 索引作りは止めない（先に索引を作っておいて後から公開できる）。
        # ただしエージェントからは引けないので、黙って作らない事故を防ぐ
        print("注意: file_index.enabled が OFF（索引は作るが、"
              "エージェントは引けない）")

    if not args.dry_run:
        db.init_db(args.db)
    ok = [build_one(args.db, v, dry_run=args.dry_run) for v in volumes]
    return 0 if all(ok) else 1


if __name__ == "__main__":
    sys.exit(main())
