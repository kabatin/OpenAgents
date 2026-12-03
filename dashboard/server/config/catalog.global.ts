/**
 * 全体設定のカタログ（config.json のトップレベル ＋ dev_bot ＋ 議事録BOTの別config）。
 *
 * 対応するコード:
 *   chatbot/agent_runtime.py 53-124行（トップレベル）
 *   devbot/bot.py load_dev_config / DevBot.__init__（dev_bot.*）
 *   platforms/discord/meeting/bot.py（config.json の meeting_bot）
 */
import { WEEKDAY_OPTIONS, type Setting, type SettingGroup } from "./types.ts";

const CONVERSATION: Setting[] = [
  {
    path: "archive.since",
    label: "過去の会話をいつから取り込むか",
    desc:
      "この日付より前の会話は取り込みません（エージェントはそれより前のやりとりを知りません）。" +
      "空にすると、サーバーができてからの全部を取り込みます。前の日付に変えると、次の再起動で足りない分だけを取りに行きます。" +
      "大きなサーバーで大きく遡ると、取り込みに数時間〜数日かかることがあります。書き方: 2026-07-01",
    kind: "string",
    default: null,
    fixedNote: "後ろの日付に変えても、取り込み済みの会話は消えません",
  },
  {
    path: "guild_id",
    level: "basic",
    label: "対象のDiscordサーバー",
    desc: "AIが動作する唯一のサーバーID。ここ以外のサーバーの発言はすべて無視されます。",
    kind: "string",
    readonly: true,
  },
  {
    path: "context_history_limit",
    label: "会話をさかのぼる件数",
    desc: "返答するときに「直前の会話」として何件読むか。多いほど話の流れを覚えていますが、遅く高価になります。",
    kind: "int",
    default: 30,
    min: 1,
    max: 200,
    unit: "件",
  },
  {
    path: "max_bot_chain",
    label: "AI同士の連続発言の上限",
    desc: "AI同士が続けて喋れる回数。これに達すると自動で黙り、無限ループを止めます（人間が発言するとリセット）。",
    kind: "int",
    default: 4,
    min: 1,
    max: 20,
    unit: "回",
  },
  {
    path: "max_concurrent_answers",
    label: "同時に考えてよい件数",
    desc: "AIが同時に処理できる回答数。増やすと反応が速くなりますが、マシンが重くなります。",
    kind: "int",
    default: 2,
    min: 1,
    max: 10,
    unit: "件",
  },
  {
    path: "history_limit",
    label: "（非推奨）履歴の窓",
    desc: "単独では使われず、上の「会話をさかのぼる件数」の下限としてのみ効きます。触る必要はありません。",
    kind: "int",
    default: 10,
    min: 1,
    max: 200,
    unit: "件",
    readonly: true,
  },
  {
    path: "admins",
    level: "basic",
    label: "管理者のDiscordユーザーID",
    desc: "全体ルールの設定・他人のリマインダー削除・AI採用の承認ができる人。",
    kind: "stringList",
    default: [],
  },
  {
    path: "agent_category_id",
    label: "新AI用チャンネルのカテゴリ",
    desc: "AI人事が新しいAI用のチャンネルを作るときの入れ物カテゴリID。",
    kind: "string",
    default: null,
    readonly: true,
    fixedNote:
      "DiscordのIDは構造そのものなので画面からは変更できません（変更はconfig.jsonを直接編集）",
  },
];

const LLM: Setting[] = [
  {
    path: "llm.provider",
    level: "basic",
    label: "使うAI（LLM）",
    desc:
      "回答を作るのに使うコマンドラインAI。インストール済みのものだけ選べます。" +
      "添付ファイルの読解など一部の機能は Claude Code でしか動きません。",
    kind: "enum",
    default: "claude",
    options: [
      { value: "claude", label: "Claude Code（claude）" },
      { value: "codex", label: "Codex CLI（codex）" },
      { value: "custom", label: "自分で指定したコマンド" },
    ],
  },
  {
    path: "llm.model",
    level: "basic",
    label: "モデル名",
    desc: "上で選んだAIに渡すモデル名。分からなければ既定のままで構いません。",
    kind: "string",
    default: "claude-sonnet-5",
  },
  {
    path: "llm.effort",
    label: "考える深さ",
    desc:
      "Claude Code に渡す思考の深さ（--effort）。深いほど丁寧ですが遅く・高くなります。" +
      "検索語の抽出など軽い下ごしらえは、ここに関わらず浅く回します。" +
      "古い claude CLI で --effort が通らないときは「指定しない」にしてください。",
    kind: "enum",
    default: "medium",
    options: [
      { value: "medium", label: "ふつう（既定）" },
      { value: "high", label: "深く" },
      { value: "xhigh", label: "とても深く" },
      { value: "low", label: "浅く" },
      { value: "max", label: "最大" },
      { value: "", label: "指定しない（CLI の既定）" },
    ],
  },
  {
    path: "llm.timeout_sec",
    label: "応答を待つ時間",
    desc: "AIの返事を何秒待つか。長い資料を読ませるときは長めにします。",
    kind: "int",
    default: 180,
    min: 10,
    max: 1800,
    unit: "秒",
  },
];

const INTEGRATIONS: Setting[] = [
  {
    path: "integrations.enabled",
    level: "basic",
    label: "有効にする外部連携",
    desc:
      "integrations/ フォルダに入れた連携のうち、実際に読み込むものの名前を並べます。" +
      "書き方は docs/07-integrations.md にあります。",
    kind: "stringList",
    default: [],
  },
];

const FILE_INDEX: Setting[] = [
  {
    path: "file_index.enabled",
    level: "basic",
    label: "ファイルの置き場検索",
    desc:
      "「あの素材どこ？」に、マウント済みのボリューム上の置き場で答える機能のON/OFF。" +
      "ファイル名の一覧（索引）だけを1日1回作って、それを引きます。" +
      "ファイルの中身は読まず、ダウンロードもしません。",
    kind: "bool",
    default: false,
    fixedNote:
      "索引を作るのは `python -m core.file_index_build`（1日1回、cron 等で回す）。" +
      "エージェントごとのON/OFFは、そのエージェントの「ファイルの置き場検索」",
  },
  {
    // ボリュームは {name, path, url_prefix, exclude} の配列。画面で編集できる形
    // （文字列・数値）に収まらないので、ここでは表示だけにして config.json で書く。
    // 配列の中身を画面から書けるようにすると、1つ壊れただけで索引が止まる
    path: "file_index.volumes",
    label: "索引を作るボリューム",
    desc:
      "索引の対象にするマウント済みボリューム。名前（答えに出る見出し）・パス・" +
      "リンクの先頭・索引に入れないフォルダの4つを、config.json に並べます。" +
      "書き方は docs/02-configuration.md にあります。",
    kind: "info",
    default: [],
    fixedNote:
      "例: {\"name\": \"共有ドライブ\", \"path\": \"/Volumes/shared\", " +
      "\"url_prefix\": \"\", \"exclude\": [\"個人用\"]}。" +
      "1件も書かないと、機能をONにしても何も探せません",
  },
];

const DASHBOARD: Setting[] = [
  {
    path: "dashboard.host",
    label: "この画面を開ける範囲",
    desc:
      "127.0.0.1 なら自分のPCからだけ。:: にすると同じLANの他の端末からも開けます" +
      "（IPv4/IPv6 の両方。その場合はパスワードを必ず設定してください）。" +
      "IPv6 が使えない環境では 0.0.0.0（IPv4のみ）を選んでください。" +
      "インターネットには公開しないでください。",
    kind: "enum",
    default: "127.0.0.1",
    options: [
      { value: "127.0.0.1", label: "自分のPCだけ（推奨）" },
      { value: "::", label: "同じLANの端末からも開く" },
      { value: "0.0.0.0", label: "同じLANの端末からも開く（IPv4のみ）" },
    ],
  },
  {
    path: "dashboard.port",
    label: "ポート番号",
    desc: "この画面を開くときのポート。既定は 8787 です。",
    kind: "int",
    default: 8787,
    min: 1024,
    max: 65535,
  },
  {
    path: "dashboard.password",
    label: "画面のパスワード",
    desc:
      "設定するとこの画面を開くときにパスワードを聞かれます（ユーザー名は admin）。" +
      "LANに公開するなら必須です。",
    kind: "string",
    secret: true,
    default: "",
  },
];

const DEV_BOT: Setting[] = [
  {
    path: "dev_bot.enabled",
    label: "開発BOT",
    desc: "Discordから開発を指示して、テストを通ったものだけを承認つきで反映できます。既定はオフです。",
    kind: "bool",
    default: false,
  },
  {
    path: "dev_bot.token",
    label: "Botトークン",
    desc: "開発BOTがDiscordに接続するための鍵。ここに貼ると保存されますが、保存後は読み出せません（画面には ●●●● と出ます）。",
    kind: "string",
    secret: true,
  },
  {
    path: "dev_bot.model",
    label: "実装に使うモデル",
    desc: "起票を実装するときに開発BOTが使う Claude のモデル名。空なら既定（claude-opus-5-5）。変更は次のジョブから。",
    kind: "string",
    default: "claude-opus-5-5",
  },
  {
    path: "dev_bot.verify_model",
    label: "検証に使うモデル",
    desc: "実装後に別のコンテキストで起票と差分を照合するモデル名。空にすると検証を省きます。実装と別のモデルにしておくと、同じ思い込みを見逃しにくくなります。",
    kind: "string",
    default: "claude-sonnet-5",
  },
  {
    path: "dev_bot.approval_expire_days",
    level: "basic",
    label: "👍待ちの期限",
    desc: "開発BOTの提案（ロードマップのカード・起票の着手）にこの日数お返事がないと、保留にして次の提案に進みます。保留は見送りではないので、あとから頼めます。",
    kind: "int",
    default: 7,
    min: 1,
    max: 60,
    unit: "日",
  },
  {
    path: "dev_bot.dev_channel_id",
    label: "開発用チャンネル",
    desc: "開発BOTが常駐して、監視の報告と開発指示の受付をするチャンネル。",
    kind: "string",
  },
  {
    path: "dev_bot.monitor.interval_sec",
    label: "監視の間隔",
    desc: "何秒おきに他のBOTの生死を確認するか。この周期で生存証明（heartbeat）も更新されます。",
    kind: "int",
    default: 60,
    min: 10,
    max: 600,
    unit: "秒",
  },
  {
    path: "dev_bot.monitor.stall_after_sec",
    label: "無音とみなす時間",
    desc: "ログが何秒動かなければ「止まっている」とみなすか。監視対象ごとに無音検知をオンにしたときだけ効きます。",
    kind: "int",
    default: 1800,
    min: 60,
    max: 86400,
    unit: "秒",
  },
  {
    path: "dev_bot.weekly_report.enabled",
    level: "basic",
    label: "開発の週次レポート",
    desc: "その週に実装・デプロイしたものをまとめて報告します。",
    kind: "bool",
    default: false,
    children: [
      {
        path: "dev_bot.weekly_report.weekday",
        label: "報告する曜日",
        desc: "レポートを出す曜日。",
        kind: "weekday",
        default: 4,
        options: WEEKDAY_OPTIONS,
      },
      {
        path: "dev_bot.weekly_report.hour",
        label: "報告する時刻",
        desc: "レポートを出す時刻。",
        kind: "hour",
        default: 18,
      },
      {
        path: "dev_bot.weekly_report.channel_id",
        label: "報告先チャンネル",
        desc: "未設定ならAI開発室に出します。",
        kind: "string",
        default: null,
      },
    ],
  },
];

/** 議事録BOT。パスは config.json の meeting_bot セクション基準。 */
const MEETING_BOT: Setting[] = [
  {
    path: "enabled",
    label: "議事録BOT",
    desc: "ボイスチャンネルの会話を録音して、文字起こしと議事録を作ります。音声の追加インストールが必要です（docs/05-autostart.md）。",
    kind: "bool",
    default: false,
  },
  {
    path: "token",
    label: "Botトークン",
    desc: "議事録BOT用のDiscord Botトークン。会話用のエージェントとは別のBotを作って登録します。",
    kind: "string",
    secret: true,
  },
  {
    path: "voice_channel_id",
    label: "録音する音声チャンネル",
    desc: "このIDのボイスチャンネルに人が集まると、議事録BOTが録音を始めます。チャンネル名を変えても影響しません。IDはDiscordでチャンネルを右クリック→「IDをコピー」で確認できます。",
    kind: "string",
  },
  {
    path: "user_mapping",
    label: "話者名のマッピング",
    desc: "Discordのユーザー名から、議事録に載せるメンション表記への対応表。新メンバーが入ったらここに追加します。",
    kind: "info",
    fixedNote: "編集は下の一覧から行えます",
  },
];

export const GLOBAL_GROUPS: SettingGroup[] = [
  {
    id: "conversation",
    label: "会話と上限",
    desc: "全エージェント共通の基本パラメータ。",
    settings: CONVERSATION,
  },
  { id: "llm", label: "使うAI（LLM）", settings: LLM },
  { id: "integrations", label: "外部連携", settings: INTEGRATIONS },
  {
    id: "file_index",
    label: "ファイルの置き場検索",
    desc:
      "共有ストレージや外付けドライブなど、マウント済みのボリュームのファイル名の索引を作って" +
      "「あの素材どこ？」に答えます。中身は読みません。",
    settings: FILE_INDEX,
  },
  { id: "dashboard", label: "この管理画面", settings: DASHBOARD },
];

export const DEV_BOT_GROUPS: SettingGroup[] = [
  {
    id: "devbot",
    label: "開発BOT",
    desc: "別プロセスで動くため、ここの変更は開発BOTだけを再起動します。",
    settings: DEV_BOT,
  },
];

export const MEETING_BOT_GROUPS: SettingGroup[] = [
  {
    id: "meetingbot",
    label: "議事録BOT",
    desc: "AIエージェントではありませんが、同じ仕組みで常駐しています。既定はオフです。",
    settings: MEETING_BOT,
  },
];
