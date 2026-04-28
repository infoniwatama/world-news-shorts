# world-news-shorts

海外ニュース番組(BBC/Reuters/AP/AlJazeera/DW/France24等)の最新クリップを yt-dlp で取得 → Claude で日本語訳 + 30秒台本生成 → VOICEVOX で日本語ナレ → MoviePy で字幕オーバーレイ + 出典クレジット → YouTube Shorts に自動投稿。

## 著作権について
本リポジトリは原音声・原映像を引用しつつ報道目的の翻訳・要約を行います。著作権は元放送局に帰属し、出典明記を必須としています。とはいえ放送局からのクレーム/動画削除/収益化BANのリスクは常にあります。**自己責任で運用してください**。

## セットアップ手順

### 1. ローカル環境
```bash
git clone https://github.com/infoniwatama/world-news-shorts.git
cd world-news-shorts
pip install -r requirements.txt
```

`.env` を作成:
```
ANTHROPIC_API_KEY=sk-ant-xxx
```

VOICEVOX エンジンを起動（[公式](https://voicevox.hiroshiba.jp/)）。

### 2. 新YouTubeチャンネル作成
1. Google アカウントで https://www.youtube.com/ にアクセス
2. 右上のアイコン → "チャンネルを切り替える" → "+ チャンネルを作成"
3. ブランドアカウントとして作成（必須、auto-shorts と分離するため）
4. チャンネル名（例: 世界60秒ニュース / World Flash News）

### 3. YouTube Data API OAuth 設定
1. https://console.cloud.google.com/ で**新規プロジェクト作成**（例: world-news-shorts）
2. 「APIとサービス」→ 「YouTube Data API v3」を有効化
3. 「認証情報」→ 「認証情報を作成」→ 「OAuth クライアント ID」
   - アプリケーションの種類: **デスクトップアプリ**
4. JSON をダウンロード → `client_secret.json` としてリポジトリ直下に置く（gitignore済）
5. 初回アップロード時に OAuth フローが立ち上がるので、**新チャンネル**にログインして承認
6. `token.json` が生成される

### 4. ローカルテスト
```bash
python main.py                       # TOP1自動選定 → 生成
python main.py --video-id <YT_ID>    # 特定動画指定
python youtube_upload.py output/videos/<ts>/ --privacy unlisted
```

### 5. GitHub Actions セットアップ
リポジトリの Settings → Secrets and variables → Actions に追加:

| Secret 名 | 内容 |
|---|---|
| `ANTHROPIC_API_KEY` | Claude APIキー |
| `YOUTUBE_CLIENT_SECRET_JSON` | `client_secret.json` の中身全文 |
| `YOUTUBE_TOKEN_JSON` | `token.json` の中身全文 |

これで cron が 1日5回(07:00/12:00/17:00/19:30/22:00 JST) 自動実行。

### 6. 重複防止
- `posted_history.json`: 投稿済みリスト(自動更新)
- `excluded_topics.txt`: 手動ブロックワード(1行1ルール、AND条件)

## ファイル構成
- `config.py` 設定全般（ソースチャンネル、フォント、字幕、音量等）
- `source_fetcher.py` yt-dlp で各局YTチャンネルから候補抽出 + Claude選定
- `clip_pipeline.py` 動画+字幕DL → SRTパース → Claude翻訳台本生成
- `tts.py` VOICEVOX 日本語TTS
- `subtitle_render.py` PIL で字幕画像レンダリング(強調マークアップ対応)
- `video_assemble.py` 元クリップ縦変換 + JP字幕 + JPナレ + 出典クレジット
- `youtube_upload.py` YouTube Data API v3 アップロード
- `main.py` オーケストレーター
- `.github/workflows/daily-world.yml` 1日5回 cron
