"""別チャンネル用YouTube Data API v3 アップロード"""
import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

if sys.stdout.encoding and sys.stdout.encoding.lower() != "utf-8":
    sys.stdout.reconfigure(encoding="utf-8")

import google.auth.transport.requests
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload

import config

SCOPES = ["https://www.googleapis.com/auth/youtube.upload"]
CLIENT_SECRET = config.ROOT / "client_secret.json"
TOKEN = config.ROOT / "token.json"

DEFAULT_TAGS = ["海外ニュース", "翻訳", "速報", "Shorts", "WorldNews"]


def get_creds():
    creds = None
    if TOKEN.exists():
        creds = Credentials.from_authorized_user_file(str(TOKEN), SCOPES)
    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(google.auth.transport.requests.Request())
        else:
            flow = InstalledAppFlow.from_client_secrets_file(str(CLIENT_SECRET), SCOPES)
            creds = flow.run_local_server(port=0)
        TOKEN.write_text(creds.to_json(), encoding="utf-8")
        print(f"   token saved to {TOKEN}")
    return creds


def upload(
    run_dir: Path,
    privacy: str = "private",
    title: str | None = None,
    title_index: int = 0,
    schedule_iso: str | None = None,
    tags: list[str] | None = None,
):
    script_path = run_dir / "script.json"
    script = json.loads(script_path.read_text(encoding="utf-8"))
    if not title:
        cand = script.get("title_candidates") or []
        title = cand[title_index] if title_index < len(cand) else (cand[0] if cand else "海外ニュース速報")
    title = title[:95] + " #Shorts" if "#Shorts" not in title else title

    desc_path = run_dir / "youtube_description.txt"
    desc = desc_path.read_text(encoding="utf-8") if desc_path.exists() else title
    video_path = next(run_dir.glob("*_shorts.mp4"))

    print(f"📜 タイトル: {title}")
    print(f"🔒 公開: {privacy}{' (予約: ' + schedule_iso + ')' if schedule_iso else ''}")
    print(f"📤 アップ: {video_path.name}")

    creds = get_creds()
    yt = build("youtube", "v3", credentials=creds)

    body = {
        "snippet": {
            "title": title,
            "description": desc,
            "tags": (tags or []) + DEFAULT_TAGS,
            "categoryId": "25",  # News & Politics
            "defaultLanguage": "ja",
            "defaultAudioLanguage": "ja",
        },
        "status": {
            "privacyStatus": privacy,
            "selfDeclaredMadeForKids": False,
        },
    }
    if schedule_iso:
        body["status"]["privacyStatus"] = "private"
        body["status"]["publishAt"] = schedule_iso

    media = MediaFileUpload(str(video_path), chunksize=-1, resumable=True, mimetype="video/mp4")
    req = yt.videos().insert(part="snippet,status", body=body, media_body=media)

    response = None
    while response is None:
        status, response = req.next_chunk()
        if status:
            print(f"   ... {int(status.progress() * 100)}%")
    vid = response.get("id")
    url = f"https://youtu.be/{vid}"
    print(f"✅ 完了: {url}")
    return url


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("run_dir")
    ap.add_argument("--privacy", choices=["private", "unlisted", "public"], default="private")
    ap.add_argument("--title")
    ap.add_argument("--title-index", type=int, default=0)
    ap.add_argument("--schedule")
    ap.add_argument("--tags", nargs="*")
    a = ap.parse_args()
    upload(
        run_dir=Path(a.run_dir),
        privacy=a.privacy,
        title=a.title,
        title_index=a.title_index,
        schedule_iso=a.schedule,
        tags=a.tags,
    )


if __name__ == "__main__":
    main()
