#!/usr/bin/env python3
"""マウントしたボリュームのファイル索引のテスト。

実行: ./venv/bin/python -m unittest core.test_file_index -v
"""

import os
import tempfile
import unittest
from datetime import datetime
from unittest import mock

from core import db
from core import file_index
from core import file_index_build
from core.archive_tools import launch, registry
from core.archive_tools.context import ToolContext

NOW = datetime(2026, 12, 3, 21, 0)
VOL = "shared"


def _tree(root, paths):
    """paths の各要素を作る。末尾が / ならディレクトリ。"""
    for p in paths:
        full = os.path.join(root, *p.split("/"))
        if p.endswith("/"):
            os.makedirs(full, exist_ok=True)
            continue
        os.makedirs(os.path.dirname(full), exist_ok=True)
        with open(full, "w", encoding="utf-8") as f:
            f.write("x")


class ConfigTest(unittest.TestCase):
    """設定は人が手で書く。1件壊れていても残りは使えること。"""

    def test_missing_section_is_off_with_no_volumes(self):
        cfg = file_index.config({})
        self.assertEqual((cfg["enabled"], cfg["volumes"]), (False, []))

    def test_volume_is_normalized(self):
        cfg = file_index.config({"file_index": {
            "enabled": True,
            "volumes": [{"name": " 共有 ", "path": "/Volumes/shared",
                         "url_prefix": "https://example.test/files?dir=",
                         "exclude": ["個人用", ""]}]}})
        self.assertTrue(cfg["enabled"])
        self.assertEqual(cfg["volumes"], [{
            "name": "共有", "path": "/Volumes/shared",
            "url_prefix": "https://example.test/files?dir=",
            "exclude": ("個人用",)}])

    def test_url_prefix_and_exclude_are_optional(self):
        vol = file_index.config({"file_index": {
            "volumes": [{"name": "外付け", "path": "/Volumes/usb"}]}})["volumes"][0]
        self.assertEqual((vol["url_prefix"], vol["exclude"]), ("", ()))

    def test_broken_entries_are_skipped_not_fatal(self):
        """名前もパスも無い行・dict ではない行で落ちない（手書き設定の事故）。"""
        cfg = file_index.config({"file_index": {"volumes": [
            {"name": "ok", "path": "/Volumes/ok"},
            {"name": "", "path": "/Volumes/noname"},
            {"name": "nopath"},
            "文字列",
            None,
        ]}})
        self.assertEqual([v["name"] for v in cfg["volumes"]], ["ok"])

    def test_volumes_not_a_list_is_empty(self):
        self.assertEqual(
            file_index.config({"file_index": {"volumes": "x"}})["volumes"], [])

    def test_duplicate_names_keep_the_first(self):
        """同じ名前が2つあると索引が混ざる（PKが (volume, path) なので）。"""
        cfg = file_index.config({"file_index": {"volumes": [
            {"name": "共有", "path": "/Volumes/a"},
            {"name": "共有", "path": "/Volumes/b"}]}})
        self.assertEqual([v["path"] for v in cfg["volumes"]], ["/Volumes/a"])


class RelPathTest(unittest.TestCase):
    """保存するパスは常に "/" 区切り（Windows の表示に \\ を混ぜない）。"""

    def test_windows_separator_is_normalized(self):
        self.assertEqual(
            file_index.rel_path(r"D:\share", r"D:\share\design\logo.ai",
                                sep="\\"),
            "design/logo.ai")

    def test_posix_separator(self):
        self.assertEqual(
            file_index.rel_path("/Volumes/shared",
                                "/Volumes/shared/design/logo.ai", sep="/"),
            "design/logo.ai")

    def test_path_outside_the_mount_is_refused(self):
        self.assertIsNone(file_index.rel_path("/Volumes/shared", "/etc/passwd",
                                              sep="/"))

    def test_another_drive_is_refused_instead_of_raising(self):
        """別ドライブだと relpath は ValueError を投げる（Windows）。"""
        self.assertIsNone(
            file_index.rel_path(r"D:\share", r"E:\other\logo.ai", sep="\\"))


class CrawlTest(unittest.TestCase):

    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        _tree(self.dir.name, [
            "営業資料/2026_提案書/表紙.jpg",
            "design/uniform/空フォルダ/",
            "個人用/担当者A/memo.txt",
            ".hidden/secret.txt",
        ])

    def rows(self, **kw):
        return list(file_index.crawl(self.dir.name, **kw))

    def test_paths_are_relative_to_the_mount(self):
        paths = {r["path"] for r in self.rows()}
        self.assertIn("営業資料/2026_提案書/表紙.jpg", paths)
        self.assertNotIn(self.dir.name, " ".join(paths))

    def test_folders_are_indexed_too(self):
        """「どこにある？」の答えはたいてい場所（フォルダ）なので、空でも入れる。"""
        dirs = {r["path"] for r in self.rows() if r["is_dir"]}
        self.assertIn("design/uniform/空フォルダ", dirs)

    def test_contents_are_never_read(self):
        """索引はパス・サイズ・更新日だけ。中身を持たない（巨大ファイル対策）。"""
        for r in self.rows():
            self.assertEqual(set(r), {"path", "name", "is_dir", "size", "mtime"})

    def test_excluded_folders_are_skipped(self):
        joined = " ".join(r["path"] for r in self.rows(exclude=("個人用",)))
        self.assertNotIn("個人用", joined)
        self.assertNotIn("担当者A", joined)

    def test_exclusion_is_off_by_default(self):
        self.assertIn("個人用", " ".join(r["path"] for r in self.rows()))

    def test_dotfiles_are_skipped(self):
        joined = " ".join(r["path"] for r in self.rows())
        self.assertNotIn(".hidden", joined)

    @unittest.skipIf(os.name == "nt",
                     "Windows は chmod 0 でも一覧できるので読めない状態を作れない")
    def test_unreadable_folder_does_not_stop_the_crawl(self):
        """マウントは途中で切れる。1つ読めなくても残りは索引する。"""
        bad = os.path.join(self.dir.name, "営業資料", "壊れ")
        os.makedirs(bad)
        os.chmod(bad, 0o000)
        self.addCleanup(os.chmod, bad, 0o755)
        errors = []
        rows = self.rows(on_error=errors.append)
        self.assertEqual(len(errors), 1)
        self.assertTrue(any("表紙.jpg" in r["path"] for r in rows))

    def test_unreadable_entry_does_not_stop_the_crawl(self):
        """上と同じ歯止めを、OSの権限に頼らずどのOSでも確かめる。"""
        real_stat = os.stat

        def flaky(path, *a, **kw):
            if str(path).endswith("表紙.jpg"):
                raise PermissionError(13, "denied")
            return real_stat(path, *a, **kw)

        errors = []
        with mock.patch("os.stat", flaky):
            rows = self.rows(on_error=errors.append)
        self.assertEqual(len(errors), 1)
        self.assertFalse(any("表紙.jpg" in r["path"] for r in rows))
        self.assertTrue(any("memo.txt" in r["path"] for r in rows))


class SaveTest(unittest.TestCase):

    def setUp(self):
        fd, self.db = tempfile.mkstemp(suffix=".db")
        os.close(fd)
        self.addCleanup(os.unlink, self.db)
        db.init_db(self.db)

    def rows(self, *paths):
        return [{"path": p, "name": p.split("/")[-1], "is_dir": False,
                 "size": 1, "mtime": "2026-12-01T10:00"} for p in paths]

    def paths(self, volume=None):
        with db.connect(self.db) as conn:
            if volume is None:
                return [r[0] for r in conn.execute(
                    "SELECT path FROM indexed_files ORDER BY path")]
            return [r[0] for r in conn.execute(
                "SELECT path FROM indexed_files WHERE volume=? ORDER BY path",
                (volume,))]

    def test_replaces_that_volumes_index(self):
        file_index.save(self.db, VOL, self.rows("a/x.png"), NOW)
        file_index.save(self.db, VOL, self.rows("a/y.png"), NOW)
        self.assertEqual(self.paths(), ["a/y.png"])

    def test_other_volumes_are_left_alone(self):
        """ボリュームは別々に作り直す（1つが外れていても他は生きる）。"""
        file_index.save(self.db, VOL, self.rows("a/x.png"), NOW)
        file_index.save(self.db, "usb", self.rows("b/y.png"), NOW)
        file_index.save(self.db, VOL, self.rows("a/z.png"), NOW)
        self.assertEqual(self.paths("usb"), ["b/y.png"])
        self.assertEqual(self.paths(VOL), ["a/z.png"])

    def test_same_path_in_two_volumes_is_kept_apart(self):
        file_index.save(self.db, VOL, self.rows("共通/資料.pdf"), NOW)
        file_index.save(self.db, "usb", self.rows("共通/資料.pdf"), NOW)
        self.assertEqual(len(self.paths()), 2)

    def test_empty_crawl_keeps_the_last_index(self):
        """マウントが外れると0件で返る。前回の索引を消してはいけない。"""
        file_index.save(self.db, VOL, self.rows("a/x.png"), NOW)
        self.assertEqual(file_index.save(self.db, VOL, [], NOW), 0)
        self.assertEqual(self.paths(), ["a/x.png"])


class SearchTest(unittest.TestCase):

    def setUp(self):
        fd, self.db = tempfile.mkstemp(suffix=".db")
        os.close(fd)
        self.addCleanup(os.unlink, self.db)
        db.init_db(self.db)
        rows = [
            ("営業資料/008_提案書", True, 0),
            ("営業資料/008_提案書/2026提案書", True, 0),
            ("営業資料/008_提案書/2026提案書/cover.jpg", False, 2048),
            ("design/uniform/pattern.ai", False, 500),
            ("media/動画/keynote.mp4", False, 15 * 1024**3),
        ]
        file_index.save(self.db, VOL, [
            {"path": p, "name": p.split("/")[-1], "is_dir": d, "size": s,
             "mtime": "2026-12-01T10:00"} for p, d, s in rows], NOW)

    def find(self, q, **kw):
        with db.connect(self.db) as conn:
            return file_index.search(conn, q, **kw)

    def test_all_words_must_appear(self):
        self.assertTrue(self.find("提案書 cover"))
        self.assertEqual(self.find("提案書 存在しない語"), [])

    def test_word_order_does_not_matter(self):
        self.assertEqual([r["path"] for r in self.find("cover 提案書")],
                         [r["path"] for r in self.find("提案書 cover")])

    def test_case_is_ignored(self):
        self.assertTrue(self.find("COVER"))

    def test_folders_come_before_files(self):
        """「提案書どこ？」に、1枚の画像ではなく置き場を先に見せる。"""
        self.assertTrue(self.find("提案書")[0]["is_dir"])

    def test_the_volume_comes_back_with_the_row(self):
        """どのボリュームの話かを答えに書けないと、探しに行けない。"""
        self.assertEqual(self.find("cover")[0]["volume"], VOL)

    def test_limit_is_respected(self):
        self.assertEqual(len(self.find("営業", limit=2)), 2)

    def test_empty_query_finds_nothing(self):
        self.assertEqual(self.find("   "), [])

    def test_only_configured_volumes_are_searched(self):
        """設定から外したボリュームの古い索引は出さない。"""
        file_index.save(self.db, "usb", [
            {"path": "old/cover.jpg", "name": "cover.jpg", "is_dir": False,
             "size": 1, "mtime": "2026-01-01T10:00"}], NOW)
        hits = [r["path"] for r in self.find("cover", volumes=[VOL])]
        self.assertNotIn("old/cover.jpg", hits)
        self.assertIn("営業資料/008_提案書/2026提案書/cover.jpg", hits)


class VariantSearchTest(unittest.TestCase):
    """ファイル名はアルファベットが多いのに、聞くのは日本語。
    字面どおりに引くと「リザルト」が 2026_RESULT.psd に当たらない。"""

    def setUp(self):
        fd, self.db = tempfile.mkstemp(suffix=".db")
        os.close(fd)
        self.addCleanup(os.unlink, self.db)
        db.init_db(self.db)
        file_index.save(self.db, VOL, [
            {"path": p, "name": p.split("/")[-1], "is_dir": d, "size": 1,
             "mtime": "2026-12-01T10:00"} for p, d in [
                ("design/press/2026_RESULT.psd", False),
                ("dev/Sakura", True),
                ("design/ユニフォーム/2026", True),
                ("design/商品A", True)]], NOW)

    def find(self, q, **kw):
        with db.connect(self.db) as conn:
            return [r["path"] for r in file_index.search(conn, q, **kw)]

    def test_katakana_finds_the_english_name(self):
        self.assertIn("design/press/2026_RESULT.psd", self.find("リザルト"))

    def test_hiragana_finds_the_romaji_name(self):
        self.assertIn("dev/Sakura", self.find("さくら"))

    def test_english_finds_the_katakana_name(self):
        self.assertIn("design/ユニフォーム/2026", self.find("uniform"))

    def test_every_word_still_has_to_match(self):
        self.assertEqual(self.find("リザルト さくら"), [])

    def test_words_can_mix_scripts(self):
        self.assertIn("design/press/2026_RESULT.psd", self.find("リザルト 2026"))

    def test_glossary_spellings_are_used(self):
        """人が単語帳で教えた言い換えも引く。"""
        with db.connect(self.db) as conn:
            conn.execute("INSERT INTO glossary (wrong, correct) VALUES (?,?)",
                         ("ショウヒンA", "商品A"))
        self.assertIn("design/商品A", self.find("ショウヒンA"))

    def test_a_word_that_means_nothing_else_is_unchanged(self):
        self.assertEqual(self.find("存在しない語"), [])


class RenderTest(unittest.TestCase):

    ROWS = [{"volume": "共有", "path": "営業資料/2026_提案書", "is_dir": True,
             "size": 0, "mtime": "2026-12-01T10:00"},
            {"volume": "共有", "path": "media/動画/keynote.mp4", "is_dir": False,
             "size": 15 * 1024**3, "mtime": "2026-11-02T09:00"}]
    URLS = {"共有": "https://example.test/files?dir="}

    def render(self, rows=None, indexed_at="2026-12-03T04:00", urls=None):
        return file_index.render(rows if rows is not None else self.ROWS,
                                 "提案書", indexed_at, NOW,
                                 urls=self.URLS if urls is None else urls)

    def test_shows_the_path(self):
        out = self.render()
        self.assertIn("営業資料/2026_提案書", out)

    def test_shows_which_volume(self):
        """ボリュームが複数あるので、どこを見ればいいかを書く。"""
        self.assertIn("共有", self.render())

    def test_links_use_the_prefix_and_encode_japanese(self):
        out = self.render()
        self.assertIn("https://example.test/files?dir=", out)
        self.assertIn("%E5%96%B6%E6%A5%AD", out)   # 「営業」がURLエンコード済み

    def test_without_a_prefix_the_path_is_the_answer(self):
        """リンクの作れないボリューム（外付けドライブ等）では場所だけ答える。"""
        out = self.render(urls={})
        self.assertIn("営業資料/2026_提案書", out)
        self.assertNotIn("http", out)

    def test_big_files_are_flagged_with_their_size(self):
        self.assertIn("15.0GB", self.render())

    def test_index_age_is_always_stated(self):
        self.assertIn("17時間前", self.render())

    def test_stale_index_says_so(self):
        self.assertIn("古い", self.render(indexed_at="2026-11-20T04:00"))

    def test_no_index_is_not_reported_as_no_file(self):
        """索引が無いのを「ファイルが無い」と答えると嘘になる。"""
        out = file_index.render([], "提案書", None, NOW, urls=self.URLS)
        self.assertIn("索引", out)
        self.assertNotIn("見つかりません", out)

    def test_no_hit_says_not_found(self):
        self.assertIn("見つかりません", self.render(rows=[]))

    def test_the_answer_never_claims_the_contents_were_read(self):
        self.assertIn("中身は見ていない", self.render())


class FindTest(unittest.TestCase):
    """ツールの入口。索引（DB）だけを見て、マウントには触らない。"""

    def setUp(self):
        fd, self.db = tempfile.mkstemp(suffix=".db")
        os.close(fd)
        self.addCleanup(os.unlink, self.db)
        db.init_db(self.db)
        self.volumes = [{"name": "共有", "path": "/Volumes/shared",
                         "url_prefix": "https://example.test/files?dir=",
                         "exclude": ()}]
        file_index.save(self.db, "共有", [
            {"path": "営業資料/2026_提案書/cover.jpg", "name": "cover.jpg",
             "is_dir": False, "size": 2048, "mtime": "2026-12-01T10:00"}], NOW)

    def find(self, q, **kw):
        return file_index.find(self.db, q, volumes=self.volumes, now=NOW, **kw)

    def test_hit(self):
        got = self.find("提案書")
        self.assertEqual((got["ok"], got["hits"]), (True, 1))
        self.assertIn("営業資料/2026_提案書/cover.jpg", got["message"])

    def test_miss_is_not_an_error(self):
        got = self.find("存在しない語")
        self.assertEqual((got["ok"], got["hits"]), (True, 0))
        self.assertIn("見つかりません", got["message"])

    def test_no_volumes_configured_says_so(self):
        got = file_index.find(self.db, "提案書", volumes=[], now=NOW)
        self.assertFalse(got["ok"])

    def test_a_missing_table_does_not_raise(self):
        """索引をまだ1度も作っていないDBでも、落ちずに「索引が無い」と答える。"""
        fd, empty = tempfile.mkstemp(suffix=".db")
        os.close(fd)
        self.addCleanup(os.unlink, empty)
        got = file_index.find(empty, "提案書", volumes=self.volumes, now=NOW)
        self.assertTrue(got["ok"])
        self.assertIn("索引", got["message"])


class BuildTest(unittest.TestCase):
    """索引を作り直すCLI（core/file_index_build.py）。"""

    def setUp(self):
        fd, self.db = tempfile.mkstemp(suffix=".db")
        os.close(fd)
        self.addCleanup(os.unlink, self.db)
        db.init_db(self.db)
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        _tree(self.dir.name, ["営業資料/2026_提案書/表紙.jpg", "個人用/メモ.txt"])
        self.logs = []

    def volume(self, path=None, exclude=()):
        return {"name": VOL, "path": path or self.dir.name,
                "url_prefix": "", "exclude": tuple(exclude)}

    def build(self, volume=None, **kw):
        return file_index_build.build_one(
            self.db, volume or self.volume(), log=self.logs.append, **kw)

    def rows(self):
        with db.connect(self.db) as conn:
            return [r[0] for r in conn.execute(
                "SELECT path FROM indexed_files ORDER BY path")]

    def test_builds_the_index(self):
        self.assertTrue(self.build())
        self.assertIn("営業資料/2026_提案書/表紙.jpg", self.rows())

    def test_excluded_folders_are_left_out(self):
        self.build(self.volume(exclude=("個人用",)))
        self.assertNotIn("個人用/メモ.txt", self.rows())

    def test_a_missing_mount_keeps_the_previous_index(self):
        """マウントが外れた日に索引を消すと、エージェントが「無い」と嘘を答える。"""
        self.build()
        before = self.rows()
        self.assertFalse(self.build(self.volume(path="/no/such/mount")))
        self.assertEqual(self.rows(), before)
        self.assertTrue(any("マウントが見当たらない" in m for m in self.logs))

    def test_dry_run_saves_nothing(self):
        self.assertTrue(self.build(dry_run=True))
        self.assertEqual(self.rows(), [])


class ToolGateTest(unittest.TestCase):
    """find_file は二重ゲート（全体設定×エージェントのスキル）の内側だけ。"""

    def setUp(self):
        registry.ensure_loaded()
        self.agent = {"id": "agent1", "skills": {"file_index": True}}

    def test_both_gates_open(self):
        skills = launch.skills_for(self.agent, {"file_index": {"enabled": True}})
        self.assertIn("file_index", skills)

    def test_global_off_closes_it(self):
        skills = launch.skills_for(self.agent, {"file_index": {"enabled": False}})
        self.assertNotIn("file_index", skills)

    def test_no_global_config_means_off(self):
        """評価側が設定を渡し忘れたときは、本番より広いツールを見せない。"""
        self.assertNotIn("file_index", launch.skills_for(self.agent))

    def test_agent_without_the_skill(self):
        skills = launch.skills_for({"id": "agent1"},
                                   {"file_index": {"enabled": True}})
        self.assertNotIn("file_index", skills)

    def test_the_tool_is_hidden_without_the_skill(self):
        ctx = ToolContext(agent_id="agent1", actor_id="100", db_path=":memory:",
                          guild_id="1", skills=frozenset())
        self.assertNotIn("find_file",
                         {t.name for t in registry.visible_tools(ctx)})

    def test_the_tool_is_visible_with_the_skill(self):
        ctx = ToolContext(agent_id="agent1", actor_id="100", db_path=":memory:",
                          guild_id="1", skills=frozenset({"file_index"}))
        self.assertIn("find_file",
                      {t.name for t in registry.visible_tools(ctx)})

    def test_it_is_a_read_tool(self):
        """書き込みではないので、シャドー中・Bot起点でも見えてよい。"""
        tool = next(t for t in registry.all_tools() if t.name == "find_file")
        self.assertEqual(tool.kind, "read")

    def test_an_empty_query_is_refused(self):
        tool = next(t for t in registry.all_tools() if t.name == "find_file")
        ctx = ToolContext(agent_id="agent1", actor_id="100", db_path=":memory:",
                          guild_id="1", skills=frozenset({"file_index"}))
        self.assertFalse(tool.handler(ctx, {"query": "  "})["ok"])


class IndexedAtTest(unittest.TestCase):

    def setUp(self):
        fd, self.db = tempfile.mkstemp(suffix=".db")
        os.close(fd)
        self.addCleanup(os.unlink, self.db)
        db.init_db(self.db)

    def save(self, volume, when):
        file_index.save(self.db, volume, [
            {"path": f"{volume}/x.png", "name": "x.png", "is_dir": False,
             "size": 1, "mtime": "2026-12-01T10:00"}], when)

    def test_the_oldest_volume_decides_the_age(self):
        """新しい方を名乗ると、古い索引の分まで「最新」に見えてしまう。"""
        self.save("共有", datetime(2026, 12, 3, 4, 0))
        self.save("usb", datetime(2026, 11, 1, 4, 0))
        with db.connect(self.db) as conn:
            self.assertEqual(file_index.indexed_at(conn), "2026-11-01T04:00")

    def test_unconfigured_volumes_do_not_drag_it_down(self):
        self.save("共有", datetime(2026, 12, 3, 4, 0))
        self.save("外した", datetime(2025, 1, 1, 4, 0))
        with db.connect(self.db) as conn:
            self.assertEqual(file_index.indexed_at(conn, ["共有"]),
                             "2026-12-03T04:00")

    def test_empty_index_has_no_stamp(self):
        with db.connect(self.db) as conn:
            self.assertIsNone(file_index.indexed_at(conn))


if __name__ == "__main__":
    unittest.main()
