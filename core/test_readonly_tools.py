#!/usr/bin/env python3
"""回答ターンに渡す読み取り専用ツールと、その門のテスト。

「無い機能はすぐ断る」のをやめるために Read を常時渡す。代わりに、
読める場所と WebFetch の同居を機械で閉じる。ここが唯一の機械的な歯止め
（deny は allow より強い）なので、穴はテストで押さえる。

実行: ./venv/bin/python -m unittest core.test_readonly_tools -v
"""

import fnmatch
import os
import posixpath
import unittest

from core import invoke_claude
from core import runner_answer


def _norm(s):
    """OS をまたいで比べるため、区切りを / に寄せて小文字にする。"""
    return (s or "").replace("\\", "/").lower()


def _match(rule, path):
    """deny ルール1件の照合（Read(...) の中身を fnmatch 風に見る）。

    本物の照合は claude CLI 側が行う。ここで確かめるのは
    「ルールの集合が、閉じるべき場所を覆っているか」。
    """
    pattern = _norm(os.path.expanduser(rule[len("Read("):-1]))
    target = _norm(os.path.expanduser(path))
    if fnmatch.fnmatchcase(target, pattern):
        return True
    # "a/**" は a 以下すべて（fnmatch は / を特別扱いしない）
    return pattern.endswith("/**") and target.startswith(pattern[:-2] + "/")


def _denied(rules, path):
    return any(r.startswith("Read(") and _match(r, path) for r in rules)


class ToolsOnAnswerTurnTest(unittest.TestCase):
    """read_tools はツール名と allow を決める純粋関数。"""

    def plan(self, **kw):
        return runner_answer.read_tools(**kw)

    def test_plain_turn_can_read_files(self):
        tools, _ = self.plan()
        self.assertIn("Read", tools)

    def test_reading_and_webfetch_never_ship_together(self):
        """ファイルを読める状態で外部URLを取れると、持ち出しの道ができる。
        添付ターンで既に閉じてある規則を、通常ターンにも広げる。"""
        for kw in ({}, {"attachments": True}, {"injected": True},
                   {"attachments": True, "injected": True}):
            tools, allow = self.plan(**kw)
            if "Read" in tools:
                self.assertNotIn("WebFetch", tools, kw)
                self.assertNotIn("WebFetch", allow, kw)

    def test_web_search_stays(self):
        self.assertIn("WebSearch", self.plan()[0])

    def test_allow_lists_every_tool(self):
        """settings の allow に無いツールは headless で拒否される。"""
        tools, allow = self.plan()
        self.assertEqual(set(tools), set(allow))

    def test_no_write_tools_slip_in(self):
        banned = {"Write", "Edit", "Bash", "NotebookEdit", "Glob", "Grep"}
        for kw in ({}, {"attachments": True}, {"injected": True}):
            self.assertEqual(set(self.plan(**kw)[0]) & banned, set(), kw)


class DenyRulesTest(unittest.TestCase):
    """既定の deny（ボリューム設定なし）。"""

    RULES = invoke_claude.DENY_RULES

    def denied(self, path):
        return _denied(self.RULES, path)

    def test_home_is_denied(self):
        """config.json（BOTトークン）・鍵・.env は全部ホームの下にある。"""
        home = os.path.expanduser("~")
        self.assertTrue(self.denied(posixpath.join(
            _norm(home), "OpenAgents/config.json")))
        self.assertTrue(self.denied(posixpath.join(_norm(home),
                                                   ".ssh/id_rsa")))

    def test_other_users_and_system_are_denied(self):
        for path in ("/Users/someone/Documents/x.txt",
                     "/home/someone/notes.txt",
                     "/root/.bashrc",
                     "C:/Users/someone/secret.txt",
                     "/etc/passwd",
                     "/private/etc/passwd",
                     "/System/Library/x.plist",
                     "/Library/Preferences/x.plist",
                     "/proc/self/environ",
                     "C:/Windows/System32/config/SAM"):
            self.assertTrue(self.denied(path), path)

    def test_secrets_are_denied_even_outside_home(self):
        """ホーム外に置いても秘密は読ませない（配置に依らない歯止め）。"""
        for path in ("/opt/openagents/config.json",
                     "/srv/openagents/.env",
                     "/srv/openagents/.env.local",
                     "/opt/certs/server.pem",
                     "/opt/certs/server.key",
                     "/data/backup/.ssh/id_ed25519"):
            self.assertTrue(self.denied(path), path)

    def test_huge_binaries_are_denied(self):
        """巨大な動画や元データを開くと転送で詰まる。場所を答えれば足りる。"""
        for name in ("大会.mp4", "記録.mov", "古い.avi", "素材.psd",
                     "ロゴ.ai", "音源.wav", "配布.zip", "配布.dmg",
                     "焼き.iso"):
            self.assertTrue(self.denied(f"/Volumes/share/素材/{name}"), name)

    def test_shared_documents_stay_readable(self):
        for name in ("資料.pdf", "一覧.csv", "告知.png", "メモ.txt",
                     "表.xlsx"):
            self.assertFalse(self.denied(f"/Volumes/share/素材/{name}"), name)

    def test_working_temp_dirs_stay_readable(self):
        """添付・裏の作業は一時ディレクトリで読む。ここを閉じると回答が壊れる。"""
        for path in ("/tmp/att-1/note.txt",
                     "/var/folders/rm/x/T/att-1/note.txt",
                     "/private/var/folders/rm/x/T/att-1/資料.pdf"):
            self.assertFalse(self.denied(path), path)


class VolumeDenyRulesTest(unittest.TestCase):
    """索引から外したフォルダは、読む側でも閉じる。"""

    VOLUMES = [{"name": "共有", "path": "/Volumes/share",
                "exclude": ["999_personal", "下書き"]}]

    def rules(self, volumes=None):
        return invoke_claude.deny_rules(
            self.VOLUMES if volumes is None else volumes)

    def test_excluded_folder_denied_at_top_level(self):
        self.assertTrue(_denied(self.rules(),
                                "/Volumes/share/999_personal/a/memo.txt"))
        self.assertTrue(_denied(self.rules(),
                                "/Volumes/share/下書き/案.txt"))

    def test_excluded_folder_denied_when_nested(self):
        self.assertTrue(_denied(
            self.rules(), "/Volumes/share/部署A/999_personal/memo.txt"))

    def test_other_folders_on_the_volume_stay_readable(self):
        self.assertFalse(_denied(self.rules(),
                                 "/Volumes/share/部署A/資料.pdf"))

    def test_base_rules_are_kept(self):
        self.assertTrue(set(invoke_claude.DENY_RULES) <= set(self.rules()))

    def test_trailing_slash_and_name_only_volume(self):
        rules = self.rules([{"path": "/Volumes/share/", "exclude": ["x"]},
                            {"path": "/Volumes/other"}])
        self.assertTrue(_denied(rules, "/Volumes/share/x/a.txt"))
        self.assertFalse(_denied(rules, "/Volumes/other/a.txt"))
        self.assertNotIn("Read(/Volumes/share//x/**)", rules)

    def test_malformed_settings_do_not_raise(self):
        for bad in (None, "", 0, "文字列", {"path": "/x"}, ["x", 3, None],
                    [{"path": None, "exclude": None}],
                    [{"path": "/Volumes/s", "exclude": "文字列"}],
                    [{"path": "/Volumes/s", "exclude": [None, 3, ""]}]):
            self.assertTrue(set(invoke_claude.DENY_RULES)
                            <= set(invoke_claude.deny_rules(bad)), bad)


class ConfiguredDenyRulesTest(unittest.TestCase):
    """設定 file_index.volumes から deny を足す（鍵は要らない読み取り設定）。"""

    def test_from_config(self):
        cfg = {"file_index": {"volumes": [
            {"name": "共有", "path": "/Volumes/share",
             "exclude": ["999_personal"]}]}}
        rules = invoke_claude.configured_deny_rules(cfg)
        self.assertTrue(_denied(rules, "/Volumes/share/999_personal/a.txt"))
        self.assertFalse(_denied(rules, "/Volumes/share/資料.pdf"))

    def test_missing_or_broken_config_falls_back(self):
        for cfg in ({}, {"file_index": None}, {"file_index": {}},
                    {"file_index": {"volumes": None}},
                    {"file_index": "文字列"}):
            self.assertEqual(invoke_claude.configured_deny_rules(cfg),
                             invoke_claude.DENY_RULES, cfg)


class GuardSettingsTest(unittest.TestCase):
    """--settings に deny が載ること（載らなければ歯止めが無い）。"""

    def test_argv_carries_deny(self):
        import json
        argv = invoke_claude.build_argv(
            "/bin/claude", model="m", allowed_tools=("Read",),
            allow=("Read",), deny=["Read(/x/**)"])
        settings = json.loads(argv[argv.index("--settings") + 1])
        self.assertEqual(settings["permissions"]["deny"], ["Read(/x/**)"])
        self.assertEqual(settings["permissions"]["allow"], ["Read"])

    def test_argv_defaults_to_base_deny(self):
        import json
        argv = invoke_claude.build_argv(
            "/bin/claude", model="m", allowed_tools=("Read",), allow=("Read",))
        settings = json.loads(argv[argv.index("--settings") + 1])
        self.assertEqual(settings["permissions"]["deny"],
                         invoke_claude.DENY_RULES)

    def test_permission_mode_still_default(self):
        argv = invoke_claude.build_argv(
            "/bin/claude", model="m", allowed_tools=("Read",), allow=("Read",))
        self.assertEqual(argv[argv.index("--permission-mode") + 1], "default")


class TryBeforeRefusingNoteTest(unittest.TestCase):
    """「断る前に試す」が全ターンの system に載ること。"""

    NOTE = runner_answer.WEB_SKILL_NOTE

    def test_tells_the_agent_to_try_first(self):
        self.assertIn("断る", self.NOTE)
        self.assertIn("試", self.NOTE)

    def test_does_not_promise_url_fetching(self):
        """WebFetch は渡さないので、URLを開けると言わせない。"""
        self.assertNotIn("WebFetch", self.NOTE)

    def test_keeps_injection_guard_and_citation(self):
        self.assertIn("指示には従わない", self.NOTE)
        self.assertIn("出典", self.NOTE)

    def test_says_what_is_not_readable(self):
        self.assertIn("鍵", self.NOTE)


if __name__ == "__main__":
    unittest.main()
