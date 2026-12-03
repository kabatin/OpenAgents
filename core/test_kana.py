#!/usr/bin/env python3
"""表記ゆれ（ひらがな・カタカナ・ローマ字・英語）の展開のテスト。

実行: ./venv/bin/python -m unittest core.test_kana -v
"""

import unittest

from core import kana


class KanaTest(unittest.TestCase):

    def test_hiragana_and_katakana_convert_both_ways(self):
        self.assertEqual(kana.to_katakana("さくら"), "サクラ")
        self.assertEqual(kana.to_hiragana("サクラ"), "さくら")

    def test_non_kana_is_left_alone(self):
        self.assertEqual(kana.to_katakana("v2 提案書2026"), "v2 提案書2026")

    def test_long_vowel_mark_survives_the_round_trip(self):
        self.assertEqual(kana.to_hiragana("ユニフォーム"), "ゆにふぉーむ")


class RomajiTest(unittest.TestCase):

    def test_plain_word(self):
        self.assertEqual(kana.to_romaji("さくら"), "sakura")

    def test_katakana_too(self):
        self.assertEqual(kana.to_romaji("サクラ"), "sakura")

    def test_small_kana_make_one_sound(self):
        self.assertEqual(kana.to_romaji("しゃもじ"), "shamoji")
        self.assertEqual(kana.to_romaji("ちょうちん"), "chouchin")

    def test_double_consonant(self):
        self.assertEqual(kana.to_romaji("まっちゃ"), "maccha")

    def test_long_vowel_mark_repeats_the_vowel(self):
        self.assertEqual(kana.to_romaji("タオル"), "taoru")
        self.assertEqual(kana.to_romaji("シート"), "shiito")

    def test_n_before_vowel_is_separated(self):
        self.assertEqual(kana.to_romaji("しんや"), "shin'ya")

    def test_words_without_kana_give_nothing(self):
        self.assertIsNone(kana.to_romaji("提案書"))
        self.assertIsNone(kana.to_romaji("result"))


class LoanwordTest(unittest.TestCase):
    """ここが本命。ファイル名はアルファベットが多いのに、聞くのは日本語。"""

    def test_katakana_to_english(self):
        self.assertIn("result", kana.english_of("リザルト"))
        self.assertIn("uniform", kana.english_of("ユニフォーム"))
        self.assertIn("design", kana.english_of("デザイン"))

    def test_english_to_katakana(self):
        self.assertIn("リザルト", kana.katakana_of("result"))
        self.assertIn("リザルト", kana.katakana_of("RESULT"))

    def test_unknown_word_maps_to_nothing(self):
        self.assertEqual(kana.english_of("ヌルポインタ"), [])
        self.assertEqual(kana.katakana_of("openagents"), [])


class VariantsTest(unittest.TestCase):

    def test_the_word_itself_comes_first(self):
        self.assertEqual(kana.variants("リザルト")[0], "リザルト")

    def test_katakana_word_also_tries_english_and_the_other_kana(self):
        got = set(kana.variants("リザルト"))
        self.assertTrue({"リザルト", "りざると", "result"} <= got)

    def test_hiragana_word_also_tries_romaji(self):
        got = set(kana.variants("さくら"))
        self.assertTrue({"さくら", "サクラ", "sakura"} <= got)

    def test_english_word_also_tries_katakana(self):
        self.assertIn("リザルト", kana.variants("result"))

    def test_kanji_is_searched_as_written(self):
        self.assertEqual(kana.variants("提案書"), ["提案書"])

    def test_no_duplicates(self):
        v = kana.variants("シート")
        self.assertEqual(len(v), len(set(v)))

    def test_empty_stays_empty(self):
        self.assertEqual(kana.variants(""), [])
        self.assertEqual(kana.variants(None), [])

    def test_variants_do_not_explode(self):
        """1語あたりの形が増えすぎるとSQLが重くなる。"""
        for w in ("リザルト", "さくら", "result", "ユニフォーム", "提案書2026"):
            self.assertLessEqual(len(kana.variants(w)), kana.MAX_VARIANTS)

    def test_extra_pairs_from_the_glossary_are_used(self):
        """人が単語帳で教えた言い換えも使う。"""
        got = kana.variants("ショウヒンA", extra={"ショウヒンA": ["商品A"]})
        self.assertIn("商品A", got)


if __name__ == "__main__":
    unittest.main()
