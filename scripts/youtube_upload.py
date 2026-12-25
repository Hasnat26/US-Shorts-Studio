"""Upload one finished Short to YouTube (Data API v3). Default privacy: private.

  python scripts/youtube_upload.py studio-handwash-1 --dry-run
  python scripts/youtube_upload.py studio-handwash-1 --privacy private
"""
import argparse
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SECRETS = ROOT / ".secrets"
SCOPES = ["https://www.googleapis.com/auth/youtube.upload"]


def build_body(meta, privacy="private"):
    """Request body for videos.insert from an episode's metadata.json."""
    desc = meta["description"].rstrip()
    if "#shorts" not in desc.lower():
        desc += "\n\n#shorts"
    tags = list(dict.fromkeys(["kids learning", *meta.get("tags", [])]))
    return {
        "snippet": {"title": meta["title"], "description": desc, "tags": tags, "categoryId": "27"},
        "status": {"privacyStatus": privacy, "selfDeclaredMadeForKids": True,
                   "containsSyntheticMedia": False},
    }


def credentials():
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials
    from google_auth_oauthlib.flow import InstalledAppFlow
    token = SECRETS / "token.json"
    creds = Credentials.from_authorized_user_file(str(token), SCOPES) if token.exists() else None
    if creds and not creds.valid and creds.refresh_token:
        creds.refresh(Request())
    if not creds or not creds.valid:
        creds = InstalledAppFlow.from_client_secrets_file(
            str(SECRETS / "client_secret.json"), SCOPES).run_local_server(port=0)
    token.write_text(creds.to_json(), encoding="utf-8")
    return creds


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("name", help="episode name, e.g. studio-handwash-1")
    p.add_argument("--privacy", choices=["private", "unlisted", "public"], default="private")
    p.add_argument("--dry-run", action="store_true", help="print the request, send nothing")
    a = p.parse_args()
    video = ROOT / "out" / f"{a.name}.mp4"
    meta = json.loads((ROOT / "src/private/episodes" / a.name / "metadata.json").read_text(encoding="utf-8"))
    body = build_body(meta, a.privacy)
    if a.dry_run:
        print(video, "\n" + json.dumps(body, indent=2))
        return 0
    if not video.is_file():
        p.error(f"missing {video}")
    from googleapiclient.discovery import build
    from googleapiclient.http import MediaFileUpload
    yt = build("youtube", "v3", credentials=credentials(), cache_discovery=False)
    req = yt.videos().insert(part="snippet,status", body=body,
                             media_body=MediaFileUpload(str(video), mimetype="video/mp4", resumable=True))
    res = None
    while res is None:
        _, res = req.next_chunk()
    print("video id:", res["id"], "| privacy:", res["status"]["privacyStatus"],
          "| uploadStatus:", res["status"].get("uploadStatus"))
    print("https://studio.youtube.com/video/%s/edit" % res["id"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
