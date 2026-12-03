"""マウントしたボリュームのファイルの置き場を探す読み取りツール。

索引（DB）だけを見る。マウントは触らないし、ファイルの中身も開かない
（ネットワーク越しの転送は遅く、数GBのファイルがある）。
答えられるのは「どこにあるか」まで。
"""

from core import config as app_config
from core import file_index
from core.archive_tools.registry import Tool, register

SKILL = "file_index"

DESC = (
    "共有ストレージ（設定したマウント済みボリューム）のファイル・フォルダの"
    "置き場を名前で探す。"
    "「○○の素材どこ？」「△△ってアップされてる？」に使う。"
    "中身は見ていないので、答えるのは場所（パスとURL）まで。"
    "ファイルの中身・画像に何が写っているかは分からないと断る。"
    "索引は1日1回の作り直しなので、結果に付く索引の古さを必ず答えに添える。"
    "0件は「索引に無い」であって「存在しない」ではない。"
    "索引に入れていないフォルダ（個人用フォルダなど）があるので、"
    "見つからないときはその旨も添える。"
    "語は空白区切りで全部含むものを探す（絞り込みは語を足す）。"
    "ひらがな・カタカナ・ローマ字・英語（リザルト↔result）は自動で読み替えるので、"
    "言い換えて引き直す必要はない。"
    "空振りしたときは、別の呼び方・年・関係者の名前など違う語で引き直す。")


def _config():
    try:
        return app_config.load()
    except Exception:
        # 設定が読めないこと自体はここで扱う問題ではない（起動時に検査済み）。
        # ツールは「設定が無い」として断るだけにする
        return {}


def _find(ctx, args):
    query = str(args.get("query") or "").strip()
    if not query:
        return {"ok": False, "error": "探す語が空"}
    cfg = file_index.config(_config())
    if not cfg["enabled"]:
        return {"ok": False, "error": "ファイル索引が無効（全体設定）"}
    return file_index.find(ctx.db_path, query,
                           volumes=cfg["volumes"],
                           limit=min(int(args.get("limit") or 20), 50))


register(Tool(
    name="find_file", label="ファイルの置き場検索", description=DESC,
    input_schema={"type": "object", "required": ["query"], "properties": {
        "query": {"type": "string",
                  "description": "探す語（空白区切りで全部含むもの。例『提案書 2026』）"},
        "limit": {"type": "integer", "description": "最大件数（既定20・上限50）"}}},
    kind="read", handler=_find, skill=SKILL))
