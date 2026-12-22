"""Explicit, private-only YouTube upload for a reviewed studio episode."""
import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent.parent
SCOPES = ["https://www.googleapis.com/auth/youtube.upload",
          "https://www.googleapis.com/auth/youtube.readonly"]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("name", help="Episode name used with studio.py")
    parser.add_argument("--confirm-upload", action="store_true",
                        help="Authorize one private upload after reviewing the video")
    args = parser.parse_args()
    if not args.confirm_upload:
        parser.error("Review the video and metadata first, then pass --confirm-upload.")
    from studio import safe_slug, read_json, EPISODES, CONFIG, load_config, load_profile, metadata_errors
    try:
        slug = safe_slug(args.name)
        folder = EPISODES / slug
        video = ROOT / "out" / (slug + ".mp4")
        meta = read_json(folder / "metadata.json")
        problems = metadata_errors(meta)
        if problems:
            raise ValueError("Fix metadata.json first: " + " ".join(problems))
        profile = load_profile(load_config())
        channel_id = read_json(CONFIG)["youtube"]["channel_id"]
        if not isinstance(channel_id, str) or not channel_id.startswith("UC") or len(channel_id) != 24:
            raise ValueError("Set the intended YouTube channel ID in studio.local.json.")
        if not video.is_file():
            raise ValueError("Render and review the MP4 first.")
        receipt = folder / "upload-receipt.json"
        if receipt.exists():
            raise ValueError("This episode already has an upload receipt.")
        secrets = ROOT / ".studio-secrets"
        client = secrets / "client.json"
        if not client.is_file():
            raise ValueError("Place your Google Desktop OAuth client JSON at .studio-secrets/client.json.")
        from google_auth_oauthlib.flow import InstalledAppFlow
        from google.oauth2.credentials import Credentials
        from google.auth.transport.requests import Request
        from googleapiclient.discovery import build
        from googleapiclient.http import MediaFileUpload
        token = secrets / "token.json"
        creds = Credentials.from_authorized_user_file(str(token), SCOPES) if token.exists() else None
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        if not creds or not creds.valid or not creds.has_scopes(SCOPES):
            creds = InstalledAppFlow.from_client_secrets_file(str(client), SCOPES).run_local_server(port=0)
        token.write_text(creds.to_json(), encoding="utf-8")
        try:
            token.chmod(0o600)
        except OSError:
            pass
        api = build("youtube", "v3", credentials=creds, cache_discovery=False)
        channels = api.channels().list(part="id,snippet", mine=True).execute().get("items", [])
        if len(channels) != 1 or channels[0]["id"] != channel_id:
            raise ValueError("Authorized account does not match the configured channel. No upload made.")
        print("Uploading privately to channel:", channel_id, "| made for kids:", profile["made_for_kids"], flush=True)
        snippet = {"title": meta["title"], "description": meta["description"],
                   "categoryId": str(profile.get("category_id", "27"))}
        if meta.get("tags"):
            snippet["tags"] = meta["tags"]
        request = api.videos().insert(part="snippet,status", body={
            "snippet": snippet,
            "status": {"privacyStatus": "private", "selfDeclaredMadeForKids": profile["made_for_kids"]}
        }, media_body=MediaFileUpload(str(video), mimetype="video/mp4", chunksize=8*1024*1024, resumable=True))
        result = None
        while result is None:
            _, result = request.next_chunk()
        receipt.write_text(json.dumps({"video_id": result["id"], "channel_id": channel_id,
                                       "privacy": "private", "made_for_kids": profile["made_for_kids"]}, indent=2) + "\n", encoding="utf-8")
        print("Private upload:", "https://www.youtube.com/watch?v=" + result["id"])
    except Exception as e:
        print("Upload stopped:", e, file=sys.stderr)
        print("If upload had started, check YouTube Studio before retrying to avoid duplicates.", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
