/**
 * エージェント1体ぶんの設定カタログ（基本動作・スキル）。
 * パスは config.json の `agents[]` の1要素を基準にした相対パス。
 *
 * 対応するコード: chatbot/bot.py `AgentClient.__init__`（113-152行）
 */
import type { Setting, SettingGroup } from "./types.ts";
import { PROACTIVE_GROUPS } from "./catalog.proactive.ts";

const BASICS: Setting[] = [
  {
    path: "name",
    label: "表示名",
    desc: "Discordでの名前。プロンプトにも埋め込まれるので、変えると自己紹介の内容も変わります。",
    kind: "string",
  },
  {
    path: "role",
    label: "担当分野の説明",
    desc: "このAIが何の担当かを一文で。同僚一覧・組織図・引き継ぎ判断に使われます。",
    kind: "text",
    default: "",
  },
  {
    path: "token",
    label: "Botトークン",
    desc: "Discordに接続するための鍵。ここに貼ると保存されますが、保存後は読み出せません（画面には ●●●● と出ます）。",
    kind: "string",
    secret: true,
  },
  {
    path: "home_channel_id",
    level: "basic",
    label: "ホームチャンネル",
    desc: "このAIの自室。ここでは（下の設定次第で）呼ばれなくても答えます。",
    kind: "string",
    readonly: true,
  },
  {
    path: "persona_files",
    label: "人格ファイル",
    desc: "口調と人格を定義しているMarkdownファイル。中身の編集はエディタで行ってください。",
    kind: "stringList",
    readonly: true,
  },
  {
    path: "archiver",
    label: "アーカイブ保存係",
    desc: "全チャンネルの会話をDBに保存する係。必ずちょうど1体だけがこの役目を持ちます。",
    kind: "bool",
    default: false,
    readonly: true,
    fixedNote: "2体以上／0体になるとBOTが起動しなくなるため画面からは変更できません",
  },
  {
    path: "require_mention",
    level: "basic",
    label: "呼ばれた時だけ答える",
    desc: "オンにすると、自室でも「@名前」で呼ばれた時だけ返事します。チャンネルを静かに保ちたい子に。",
    kind: "bool",
    default: false,
  },
  {
    path: "turn_wait.enabled",
    level: "basic",
    label: "言い終わるのを待ってから答える",
    desc: "短い投稿を続けて送る人や、打つのに時間がかかる人のために、依頼が言い終わったと判断できるまで待ってからまとめて答えます。「〜なんだけど、」のような言いかけや、入力中の表示が出ている間は待ちます。待っている間の同じ人の投稿は、メンションが無くても一緒に読みます。",
    kind: "bool",
    default: false,
    children: [
      {
        path: "turn_wait.max_wait_sec",
        label: "待つ時間の上限",
        desc: "言いかけのまま止まっても、この秒数が過ぎたら答え始めます。",
        kind: "int",
        default: 180,
        min: 10,
        max: 600,
        unit: "秒",
      },
    ],
  },
  {
    path: "reminder_max_active",
    label: "リマインダーの登録上限（1人あたり）",
    desc: "同じ人が同時に持てるアクティブなリマインダーの数。超えると新規登録を断ります。",
    kind: "int",
    default: 30,
    min: 1,
    max: 200,
    unit: "件",
  },
  {
    path: "runner_enabled",
    label: "新しい回答経路を使う",
    desc: "Web検索やツールを使える新しい経路で回答します。オフにすると旧経路（ツール無し）に戻ります。この経路は Claude Code 専用で、他のAIを選んでいるときは自動で旧経路になります。",
    kind: "bool",
    default: true,
  },
  {
    path: "self_review.enabled",
    label: "回答の自己採点",
    desc: "投稿した自分の回答を後からAIが採点して記録します。投稿内容には影響しない裏方の計測です。",
    kind: "bool",
    default: false,
    fixedNote: "100文字未満の短い回答は採点しません",
  },
  {
    path: "peer_review",
    label: "納品後にレビューを頼む相手",
    desc: "画像などを納品したあと、指定した同僚AIに一言レビューをもらいます。",
    kind: "enum",
    default: null,
    options: [
      { value: null, label: "頼まない" },
      { value: "agent1", label: "エージェント1" },
      { value: "agent2", label: "エージェント2" },
      { value: "agent3", label: "エージェント3" },
    ],
  },
  {
    path: "session_resume.enabled",
    label: "会話の続きを覚える",
    desc: "同じチャンネルでのやりとりを「続き」として記憶し続けます。添付ファイルがあるターンは対象外です。「新しい回答経路」がオフのときは一緒にオフになります。「調べてから答える（ツールループ）」がオンの間は使われません（引き継いだ会話ではツールを使わなくなるため。直近の会話は従来どおり読みます）。",
    kind: "bool",
    default: true,
    requires: [{ path: "runner_enabled", label: "新しい回答経路" }],
    children: [
      {
        path: "session_resume.hot_minutes",
        label: "続きとみなす間隔",
        desc: "前回から何分以内なら同じ会話として続けるか。過ぎたら仕切り直します。",
        kind: "int",
        default: 60,
        min: 1,
        max: 1440,
        unit: "分",
      },
      {
        path: "session_resume.max_turns",
        label: "続ける往復の上限",
        desc: "同じ会話を何往復まで続けるか。超えたら作り直します。",
        kind: "int",
        default: 20,
        min: 1,
        max: 200,
        unit: "往復",
      },
      {
        path: "session_resume.max_age_hours",
        label: "会話の寿命",
        desc: "古い記憶が腐るのを防ぐための上限時間。",
        kind: "int",
        default: 6,
        min: 1,
        max: 168,
        unit: "時間",
      },
    ],
  },
  {
    path: "thread_reply",
    label: "スレッドで返信する",
    desc: "返信をチャンネルに直接ではなく、元の投稿のスレッドの中に入れます。チャンネルが流れにくくなります。",
    kind: "tri",
    default: { enabled: false, shadow: true },
    children: [
      {
        path: "thread_reply.flows",
        label: "スレッド化する対象",
        desc: "mention=通常の応答 / pdf=PDFの自動要約。",
        kind: "stringList",
        default: ["mention", "pdf"],
      },
    ],
  },
  {
    path: "name_call",
    label: "名前で呼ばれたら答える",
    desc: "@メンションが無くても「〇〇、これ見て」のように名前で呼ばれた人の発言に応答します。シャドーでは応答せず記録だけ。他のエージェントが名指しされている発言、他のエージェントの自室、観察から外したチャンネルでは出ません。",
    kind: "tri",
    default: { enabled: false, shadow: true },
    children: [
      {
        path: "name_call.aliases",
        label: "呼び名",
        desc: "この文字列が含まれていたら呼ばれたとみなします（例: あかり, アカリ）。空なら反応しません。",
        kind: "stringList",
        default: [],
      },
    ],
  },
  {
    path: "tool_loop",
    label: "調べてから答える（ツールループ）",
    desc: "回答の途中で過去ログの検索・事実台帳・決定台帳・一覧を自分で引き、本番では事実の記録・ルール・リマインダー・追跡タスク・単語帳・起票もツールで実行して結果を見てから答えます（失敗は本文1行目で伝える）。シャドーは読み取りだけで、証拠行は本文に付けず活動ログ（概要のタイムライン）に記録するのみ。オンの間は「会話の続きを覚える」を使いません（引き継いだ会話ではツールを使わなくなるため）。",
    kind: "tri",
    default: { enabled: false, shadow: true },
    requires: [{ path: "runner_enabled", label: "新しい回答経路" }],
    children: [
      {
        path: "tool_loop.max_budget_usd",
        label: "1回答の上限額",
        desc: "ツールを何度も呼んで止まらなくなるのを防ぐ上限（ドル）。超えたらその回答は打ち切られます。ファイルを読んだり調べ直したりする分、何度か往復します。例: 1.5",
        kind: "string",
        default: "1.5",
      },
      {
        path: "tool_loop.inject_search_hits",
        label: "先に渡す関連メッセージの件数",
        desc: "質問を受けた時点で過去ログを1回検索して渡す件数。0にすると渡さず、必要なときにエージェント自身が検索します（キーワード抽出の1呼び出しも省けます）。",
        kind: "int",
        default: 24,
        min: 0,
        max: 24,
        unit: "件",
      },
      {
        path: "tool_loop.inject_facts",
        label: "事実台帳を先に渡す",
        desc: "質問に関係しそうな事実台帳を最初から渡すか。オフにすると必要なときにエージェントが引きます。",
        kind: "bool",
        default: true,
      },
      {
        path: "tool_loop.prompt_style",
        label: "指示文の様式",
        desc: "v3=従来の手順つき指示文 / v4=目的と制約だけの短い指示文（ツールの使い方は別途渡す）。ゴールデン評価（python -m core.golden_eval）で比べて選びます。",
        kind: "enum",
        default: "v3",
        options: [
          { value: "v3", label: "v3（従来・手順つき）" },
          { value: "v4", label: "v4（目的と制約だけ）" },
        ],
      },
    ],
  },
];

const SKILLS: Setting[] = [
  {
    path: "skills.bg_tasks.enabled",
    label: "重い作業は裏で進める",
    desc:
      "資料・表づくりや、いくつもの調べもののように時間がかかる依頼は「取りかかります」とすぐ返事をして、" +
      "スレッドで裏で進めます。時間がかかるときは途中経過を書き、終わったら依頼した人に結果とファイルを渡します。" +
      "作業は使い捨てのフォルダの中だけで行い、社内ログは読むだけ、書き込み・送信系の道具は使いません。" +
      "Claude Code を使うときだけ動きます。",
    kind: "bool",
    level: "basic",
    default: false,
    children: [
      {
        path: "skills.bg_tasks.report_interval_min",
        label: "途中経過を書く間隔",
        desc: "作業が続いている間、この間隔で進み具合をスレッドに書きます（進みが無いときは書きません）。",
        kind: "int",
        default: 3,
        min: 1,
        max: 30,
        unit: "分",
      },
      {
        path: "skills.bg_tasks.timeout_min",
        label: "1件の上限時間",
        desc: "これを超えたら打ち切り、作りかけのファイルがあれば置いて正直に知らせます。",
        kind: "int",
        default: 30,
        min: 5,
        max: 120,
        unit: "分",
      },
      {
        path: "skills.bg_tasks.max_parallel",
        label: "同時に進める数",
        desc: "これを超える依頼は、始められなかったと正直に伝えます。",
        kind: "int",
        default: 2,
        min: 1,
        max: 5,
        unit: "件",
      },
    ],
  },
  {
    path: "skills.reminder",
    level: "basic",
    label: "リマインダー",
    desc: "「明日9時に◯◯を知らせて」のような自然な言葉でリマインダーを登録し、時間が来たら配信します。",
    kind: "bool",
    default: false,
  },
  {
    path: "skills.youtube_summary",
    label: "YouTube要約",
    desc: "YouTubeのURLが貼られたら、字幕から内容を要約して返します。",
    kind: "bool",
    default: false,
  },
  {
    path: "skills.pdf_summary",
    label: "PDFの自動要約",
    desc: "PDFが添付されたら、呼ばれていなくても自動で要約します。",
    kind: "bool",
    default: false,
  },
  {
    path: "skills.file_index",
    label: "ファイルの置き場検索",
    desc:
      "「あの素材どこ？」「◯◯ってアップされてる？」に、置き場のパス（設定していればリンクも）で答えます。" +
      "ファイル名の索引を引くだけなので、中身が何かは答えられません。索引に入れないフォルダは探しません。",
    kind: "bool",
    default: false,
    requires: [{ path: "$global:file_index.enabled", label: "全体設定のファイル索引" }],
  },
  {
    // image_gen は「設定オブジェクトの存在＝有効」。トグルは .enabled リーフに
    // 書き（既存のbackend等を保全）、表示は presenceIsOn で解決する
    path: "skills.image_gen.enabled",
    level: "basic",
    label: "画像生成",
    desc: "依頼に応じて画像を生成して投稿します。参考画像を添付すると、そのテイストを踏まえて作ります。",
    kind: "bool",
    default: false,
    presenceIsOn: true,
    children: [
      {
        path: "skills.image_gen.backend",
        label: "使う外部連携",
        desc: "画像を作る本体は同梱していません。integrations/ に入れた連携の名前を書きます（docs/07-integrations.md）。",
        kind: "string",
        default: "imagegen",
      },
      {
        path: "skills.image_gen.timeout_sec",
        label: "生成を待つ時間",
        desc: "1枚の生成を何秒待つか。",
        kind: "int",
        default: 900,
        min: 30,
        max: 3600,
        unit: "秒",
      },
    ],
  },
];

export function agentGroups(): SettingGroup[] {
  return [
    { id: "basics", label: "基本動作", settings: BASICS },
    {
      id: "skills",
      label: "スキル",
      desc: "呼ばれたとき／条件を満たしたときに働く能力。",
      settings: SKILLS,
    },
    ...PROACTIVE_GROUPS,
  ];
}
