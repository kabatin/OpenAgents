#!/usr/bin/env python3
"""表記ゆれを広げる（純粋関数だけ・DBもIOも持たない）。

ファイル名はアルファベットで付けられていることが多い（2026_RESULT.psd）のに、
人は日本語で聞く（「リザルトのデータどこ？」）。字面どおりに引くと空振りする
ので、1語を「ひらがな・カタカナ・ローマ字・英語」に広げてから引く。

  リザルト → りざると / result        （カタカナ語の英語）
  さくら   → サクラ / sakura          （ヘボン式のローマ字）
  result   → リザルト                 （逆引き）

漢字の読みは持たない（辞書が要る）。人が単語帳で教えた言い換えは extra で渡す。

いまの利用先はファイル索引の検索（core/file_index.py）。
単体テスト: python -m unittest core.test_kana -v
"""

MAX_VARIANTS = 8   # 1語あたりの形の上限（増やすとSQLが重くなる）

_HIRA_START, _HIRA_END, _KATA_START = 0x3041, 0x3096, 0x30A1


def to_katakana(s):
    return "".join(
        chr(ord(c) + (_KATA_START - _HIRA_START))
        if _HIRA_START <= ord(c) <= _HIRA_END else c
        for c in s or "")


def to_hiragana(s):
    return "".join(
        chr(ord(c) - (_KATA_START - _HIRA_START))
        if _KATA_START <= ord(c) <= _KATA_START + (_HIRA_END - _HIRA_START)
        else c
        for c in s or "")


def has_kana(s):
    return any(_HIRA_START <= ord(c) <= 0x30F6 for c in s or "")


def is_ascii_word(s):
    return bool(s) and all(c.isascii() for c in s)


# ---------------------------------------------------------------- ローマ字

# 2文字（拗音）を先に当てる。訓令式ではなくヘボン式（ファイル名の実例に合わせる）
_YOON = {
    "キャ": "kya", "キュ": "kyu", "キョ": "kyo", "シャ": "sha", "シュ": "shu",
    "ショ": "sho", "チャ": "cha", "チュ": "chu", "チョ": "cho", "ニャ": "nya",
    "ニュ": "nyu", "ニョ": "nyo", "ヒャ": "hya", "ヒュ": "hyu", "ヒョ": "hyo",
    "ミャ": "mya", "ミュ": "myu", "ミョ": "myo", "リャ": "rya", "リュ": "ryu",
    "リョ": "ryo", "ギャ": "gya", "ギュ": "gyu", "ギョ": "gyo", "ジャ": "ja",
    "ジュ": "ju", "ジョ": "jo", "ビャ": "bya", "ビュ": "byu", "ビョ": "byo",
    "ピャ": "pya", "ピュ": "pyu", "ピョ": "pyo", "ファ": "fa", "フィ": "fi",
    "フェ": "fe", "フォ": "fo", "ウィ": "wi", "ウェ": "we", "ヴァ": "va",
    "ヴィ": "vi", "ヴェ": "ve", "ヴォ": "vo", "ティ": "ti", "ディ": "di",
    "シェ": "she", "ジェ": "je", "チェ": "che", "ツァ": "tsa", "ツォ": "tso",
}
_MORA = {
    "ア": "a", "イ": "i", "ウ": "u", "エ": "e", "オ": "o",
    "カ": "ka", "キ": "ki", "ク": "ku", "ケ": "ke", "コ": "ko",
    "サ": "sa", "シ": "shi", "ス": "su", "セ": "se", "ソ": "so",
    "タ": "ta", "チ": "chi", "ツ": "tsu", "テ": "te", "ト": "to",
    "ナ": "na", "ニ": "ni", "ヌ": "nu", "ネ": "ne", "ノ": "no",
    "ハ": "ha", "ヒ": "hi", "フ": "fu", "ヘ": "he", "ホ": "ho",
    "マ": "ma", "ミ": "mi", "ム": "mu", "メ": "me", "モ": "mo",
    "ヤ": "ya", "ユ": "yu", "ヨ": "yo",
    "ラ": "ra", "リ": "ri", "ル": "ru", "レ": "re", "ロ": "ro",
    "ワ": "wa", "ヲ": "o", "ン": "n",
    "ガ": "ga", "ギ": "gi", "グ": "gu", "ゲ": "ge", "ゴ": "go",
    "ザ": "za", "ジ": "ji", "ズ": "zu", "ゼ": "ze", "ゾ": "zo",
    "ダ": "da", "ヂ": "ji", "ヅ": "zu", "デ": "de", "ド": "do",
    "バ": "ba", "ビ": "bi", "ブ": "bu", "ベ": "be", "ボ": "bo",
    "パ": "pa", "ピ": "pi", "プ": "pu", "ペ": "pe", "ポ": "po",
    "ヴ": "vu", "ァ": "a", "ィ": "i", "ゥ": "u", "ェ": "e", "ォ": "o",
    "ャ": "ya", "ュ": "yu", "ョ": "yo",
}
_VOWELS = "aiueo"


def to_romaji(s):
    """ヘボン式。かなが1文字も無ければ None（漢字や英語はそのまま引く）。"""
    if not has_kana(s or ""):
        return None
    text = to_katakana(s)
    out, i = [], 0
    while i < len(text):
        pair = text[i:i + 2]
        if pair in _YOON:
            out.append(_YOON[pair])
            i += 2
            continue
        c = text[i]
        if c == "ッ":            # 促音: 次の子音を重ねる
            nxt = to_romaji_head(text[i + 1:i + 3])
            if nxt:
                out.append("c" if nxt.startswith("ch") else nxt[0])
            i += 1
            continue
        if c == "ー":            # 長音: 直前の母音を伸ばす
            if out and out[-1] and out[-1][-1] in _VOWELS:
                out.append(out[-1][-1])
            i += 1
            continue
        if c in _MORA:
            # ン の次が母音・ヤ行だと切れ目が分からないので ' を入れる
            if (c == "ン" and i + 1 < len(text)
                    and (_MORA.get(text[i + 1], "z")[0] in _VOWELS + "y")):
                out.append("n'")
            else:
                out.append(_MORA[c])
            i += 1
            continue
        out.append(c.lower())
        i += 1
    return "".join(out)


def to_romaji_head(text):
    """促音の次の音（子音を知るためだけ）。"""
    if text[:2] in _YOON:
        return _YOON[text[:2]]
    return _MORA.get(text[:1], "")


# ---------------------------------------------------------------- 外来語

# ファイル名に出てくる語だけ（仕事のファイル名と会話の両方に出る語から作った）。
# 足すときは、索引か会話に両方の綴りが実在することを確かめてから
# （当たらない形を増やすと、1語あたりのSQLが重くなるだけで終わる）
LOANWORDS = {
    "リザルト": "result", "ユニフォーム": "uniform", "デザイン": "design",
    "ロゴ": "logo", "バナー": "banner", "アイコン": "icon",
    "サムネイル": "thumbnail", "サムネ": "thumbnail", "テンプレート": "template",
    "テンプレ": "template", "サンプル": "sample", "イベント": "event",
    "グッズ": "goods", "ショップ": "shop", "チーム": "team", "シート": "sheet",
    "データ": "data", "ファイル": "file", "フォルダ": "folder",
    "スケジュール": "schedule", "カレンダー": "calendar", "レポート": "report",
    "プロフィール": "profile", "メンバー": "member", "スポンサー": "sponsor",
    "ステッカー": "sticker", "シール": "sticker", "ポスター": "poster",
    "チラシ": "flyer", "パンフレット": "pamphlet", "カタログ": "catalog",
    "タオル": "towel", "シャツ": "shirt", "パーカー": "hoodie",
    "キーホルダー": "keyholder", "アクリル": "acrylic", "ステージ": "stage",
    "トーナメント": "tournament", "エントリー": "entry", "ランキング": "ranking",
    "スコア": "score", "プレビュー": "preview", "アーカイブ": "archive",
    "バックアップ": "backup", "テスト": "test", "リリース": "release",
    "バージョン": "version", "マニュアル": "manual", "ガイド": "guide",
    "ムービー": "movie", "ビデオ": "video", "オーディオ": "audio",
    "サウンド": "sound", "フォント": "font", "カラー": "color",
    "パターン": "pattern", "レイアウト": "layout", "ドキュメント": "document",
    "メール": "mail", "リンク": "link", "サイト": "site", "ページ": "page",
    "トップ": "top", "キャンペーン": "campaign", "セール": "sale",
    "オープン": "open", "クローズ": "close", "ファイナル": "final",
    "プレゼン": "presentation", "ミーティング": "meeting",
}
_ENGLISH_TO_KANA = {}
for _k, _e in LOANWORDS.items():
    _ENGLISH_TO_KANA.setdefault(_e, []).append(_k)


def english_of(word):
    """カタカナ語に対応する英語（無ければ空）。"""
    hit = LOANWORDS.get(to_katakana(word or ""))
    return [hit] if hit else []


def katakana_of(word):
    """英語に対応するカタカナ語（無ければ空）。"""
    return list(_ENGLISH_TO_KANA.get((word or "").lower(), []))


# ---------------------------------------------------------------- まとめ

def variants(word, extra=None):
    """引くときに試す形。元の語が必ず先頭で、重複は除く。

    extra は人が単語帳で教えた言い換え（{語: [別の書き方, ...]}）。
    """
    word = (word or "").strip()
    if not word:
        return []
    out = [word]

    def add(*items):
        for v in items:
            if v and v not in out and len(out) < MAX_VARIANTS:
                out.append(v)

    add(*((extra or {}).get(word) or []))
    if has_kana(word):
        add(to_katakana(word), to_hiragana(word))
        add(*english_of(word))
        add(to_romaji(word))
    elif is_ascii_word(word):
        add(*katakana_of(word))
        add(*[to_hiragana(k) for k in katakana_of(word)])
    return out
