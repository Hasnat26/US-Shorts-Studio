"""Upload one reviewed studio episode to YouTube, once. Private unless --privacy public."""
import argparse
import json
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parent.parent
SCOPES = ["https://www.googleapis.com/auth/youtube.upload",
          "https://www.googleapis.com/auth/youtube.readonly"]


def sign_in(secrets):
    client = secrets / "client.json"
    if not client.is_file():
        raise ValueError("Place your Google Desktop OAuth client JSON at .studio-secrets/client.json.")
    from google_auth_oauthlib.flow import InstalledAppFlow
    from google.oauth2.credentials import Credentials
    from google.auth.exceptions import RefreshError
    from google.auth.transport.requests import Request
    from googleapiclient.discovery import build
    token = secrets / "token.json"
    creds = Credentials.from_authorized_user_file(str(token), SCOPES) if token.exists() else None
    if creds and creds.expired and creds.refresh_token:
        try:
            creds.refresh(Request())
        except RefreshError:  # an expired or revoked sign-in: ask again
            creds = None
    if not creds or not creds.valid or not creds.has_scopes(SCOPES):
        creds = InstalledAppFlow.from_client_secrets_file(str(client), SCOPES).run_local_server(port=0)
    token.write_text(creds.to_json(), encoding="utf-8")
    try:
        token.chmod(0o600)
    except OSError:
        pass
    return build("youtube", "v3", credentials=creds, cache_discovery=False)


def set_thumbnail(api, video_id, media, sleep=time.sleep, checks=40):
    """A Short takes a custom thumbnail only after YouTube has processed it."""
    for _ in range(checks):
        items = api.videos().list(part="processingDetails", id=video_id).execute().get("items", [])
        state = items[0].get("processingDetails", {}).get("processingStatus") if items else None
        if state == "succeeded":
            api.thumbnails().set(videoId=video_id, media_body=media).execute()
            return
        if state in ("failed", "terminated"):
            raise ValueError("YouTube could not process the video.")
        sleep(15)
    raise ValueError("YouTube was still processing after 10 minutes.")


def upload(api, folder, meta, profile, channel_id, privacy, video, thumbnail, sleep=time.sleep):
    """video and thumbnail are media bodies (thumbnail may be None). Returns the new video's id."""
    receipt = folder / "upload-receipt.json"
    if receipt.exists():
        raise ValueError(f"This episode was already uploaded, or an upload was interrupted. Check YouTube "
                         f"Studio first; see {receipt}.")
    channels = api.channels().list(part="id", mine=True).execute().get("items", [])
    if len(channels) != 1 or channels[0]["id"] != channel_id:
        raise ValueError("Authorized account does not match the configured channel. No upload made.")
    snippet = {"title": meta["title"], "description": meta["description"],
               "categoryId": str(profile.get("category_id", "27"))}
    if meta.get("tags"):
        snippet["tags"] = meta["tags"]
    request = api.videos().insert(part="snippet,status", body={
        "snippet": snippet,
        "status": {"privacyStatus": privacy, "selfDeclaredMadeForKids": profile["made_for_kids"],
                   "containsSyntheticMedia": False}}, media_body=video)
    record = {"state": "started", "channel_id": channel_id, "made_for_kids": profile["made_for_kids"]}
    save = lambda: receipt.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
    with receipt.open("x", encoding="utf-8") as f:  # before any byte is sent, so a crash cannot cause a second copy
        json.dump(record, f)
    try:
        result = None
        while result is None:
            _, result = request.next_chunk(num_retries=5)
    except Exception as e:
        if 400 <= getattr(getattr(e, "resp", None), "status", 0) < 500:
            receipt.unlink()  # YouTube refused it, so there is no video
        raise
    video_id = result["id"]
    actual = result.get("status", {}).get("privacyStatus", privacy)
    record.update(state="uploaded", video_id=video_id, privacy=actual, thumbnail=False)
    save()
    print(f"Uploaded ({actual}): https://www.youtube.com/watch?v={video_id}", flush=True)
    if actual != privacy:
        print(f"YouTube made it {actual}, not {privacy}. Change it in YouTube Studio.")
    if thumbnail is None:
        print("No thumbnail file, so none was set.")
        return video_id
    try:
        print("Waiting for YouTube to process the video, then setting the thumbnail...", flush=True)
        set_thumbnail(api, video_id, thumbnail, sleep)
        record["thumbnail"] = True
        save()
        print("Thumbnail set.")
    except Exception as e:
        print(f"The video is uploaded, but the thumbnail was NOT set: {e}\n"
              "Add it in YouTube Studio. Do not upload the video again.")
    return video_id


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("name", help="Episode name used with studio.py")
    parser.add_argument("--config", help="settings file instead of studio.local.json")
    parser.add_argument("--privacy", choices=("private", "public"), default="private")
    parser.add_argument("--confirm-upload", action="store_true",
                        help="Authorize one upload after reviewing the video")
    args = parser.parse_args(argv)
    if not args.confirm_upload:
        parser.error("Review the video and metadata first, then pass --confirm-upload.")
    from studio import safe_slug, read_json, EPISODES, load_config, load_profile, metadata_errors
    try:
        slug = safe_slug(args.name)
        folder = EPISODES / slug
        video = ROOT / "out" / (slug + ".mp4")
        thumbnail = ROOT / "out" / (slug + "-thumbnail.jpg")
        meta = read_json(folder / "metadata.json")
        problems = metadata_errors(meta)
        if problems:
            raise ValueError("Fix metadata.json first: " + " ".join(problems))
        cfg = load_config(args.config)
        profile = load_profile(cfg)
        channel_id = cfg.get("youtube", {}).get("channel_id")
        if not isinstance(channel_id, str) or not channel_id.startswith("UC") or len(channel_id) != 24:
            raise ValueError("Set youtube.channel_id in your settings file.")
        if not video.is_file():
            raise ValueError("Render and review the MP4 first.")
        api = sign_in(ROOT / ".studio-secrets")
        from googleapiclient.http import MediaFileUpload
        upload(api, folder, meta, profile, channel_id, args.privacy,
               MediaFileUpload(str(video), mimetype="video/mp4", chunksize=8 * 1024 * 1024, resumable=True),
               MediaFileUpload(str(thumbnail), mimetype="image/jpeg") if thumbnail.is_file() else None)
    except Exception as e:
        print("Upload stopped:", e, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
