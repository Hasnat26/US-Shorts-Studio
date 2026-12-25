"""Upload one finished Short to YouTube (Data API v3). Default privacy: private.

  python scripts/youtube_upload.py studio-handwash-1 --dry-run
  python scripts/youtube_upload.py studio-handwash-1 --privacy private
  python scripts/youtube_upload.py studio-handwash-1 --thumb-at 23.0   (writes out/<name>-thumb.png, no upload)

Upload also checks the signed-in channel against studio.local.json youtube.channel_id and
refuses a second upload of an episode that already has an upload-receipt.json.
"""
import subprocess
import sys
import argparse
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SECRETS = ROOT / ".secrets"
# readonly is only for the channel-id check (channels.list)
SCOPES = ["https://www.googleapis.com/auth/youtube.upload", "https://www.googleapis.com/auth/youtube.readonly"]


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
    if creds and not creds.has_scopes(SCOPES):
        creds = None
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
    p.add_argument("--thumb-at", type=float, metavar="SEC", help="save the frame at SEC as out/<name>-thumb.png and exit")
    p.add_argument("--dry-run", action="store_true", help="print the request, send nothing")
    a = p.parse_args()
    video = ROOT / "out" / f"{a.name}.mp4"
    folder = ROOT / "src/private/episodes" / a.name
    if a.thumb_at is not None:
        out = ROOT / "out" / f"{a.name}-thumb.png"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", str(a.thumb_at), "-i", str(video),
                        "-frames:v", "1", str(out)], check=True)
        print(out)
        return 0
    meta = json.loads((folder / "metadata.json").read_text(encoding="utf-8"))
    sys.path.insert(0, str(ROOT / "scripts"))
    from studio import metadata_errors, read_json, CONFIG
    if problems := metadata_errors(meta):
        p.error("fix metadata.json first: " + " ".join(problems))
    body = build_body(meta, a.privacy)
    if a.dry_run:
        print(video, "\n" + json.dumps(body, indent=2))
        return 0
    if not video.is_file():
        p.error(f"missing {video}")
    receipt = folder / "upload-receipt.json"
    if receipt.exists():
        p.error("already uploaded (upload-receipt.json exists); check YouTube Studio")
    from googleapiclient.discovery import build
    from googleapiclient.http import MediaFileUpload
    yt = build("youtube", "v3", credentials=credentials(), cache_discovery=False)
    mine = yt.channels().list(part="id", mine=True).execute().get("items", [])
    want = read_json(CONFIG).get("youtube", {}).get("channel_id")
    if len(mine) != 1 or mine[0]["id"] != want:
        p.error(f"signed-in channel {[c['id'] for c in mine]} != studio.local.json youtube.channel_id; "
                "set it to the right one. No upload made.")
    req = yt.videos().insert(part="snippet,status", body=body,
                             media_body=MediaFileUpload(str(video), mimetype="video/mp4", resumable=True))
    res = None
    while res is None:
        _, res = req.next_chunk()
    receipt.write_text(json.dumps({"video_id": res["id"], "privacy": a.privacy}, indent=2) + "\n", encoding="utf-8")
    print("video id:", res["id"], "| privacy:", res["status"]["privacyStatus"],
          "| uploadStatus:", res["status"].get("uploadStatus"))
    print("https://studio.youtube.com/video/%s/edit" % res["id"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
