---
name: studio-package
description: "Write the title, description, tags and thumbnail plan for a rendered studio episode and save them into its metadata.json after the studio checks them. Use for /studio-package, \"package this episode\", \"title and tags for <episode>\", or after /yt-package and /yt-seo when the result should go into the studio."
argument-hint: "[episode-name]"
---

# /studio-package

## Python

Use `.venv-voice\Scripts\python.exe` on Windows, `python3` elsewhere. Call it `PY` below.

## Steps

1. Read `src/private/episodes/studio-<episode-name>/script.json` and `metadata.json`.
   Package only what the script really says.
2. Write the title and thumbnail with /yt-package and the description and tags with /yt-seo
   if those skills are available. Otherwise follow these limits yourself: title at most 60
   characters, thumbnail text at most 3 words and different from the title, at most 15 tags.
3. Write `src/private/drafts/<episode-name>-meta.json`:

```json
{
  "title": "Title",
  "description": "First two lines say what the viewer gets.",
  "tags": ["tag one", "tag two"],
  "thumbnail": {"text": "THREE WORDS MAX", "idea": "What the picture shows."}
}
```

4. Run `PY scripts/studio.py meta <episode-name> src/private/drafts/<episode-name>-meta.json`.
5. If it prints `INVALID`, fix only the listed problems and run step 4 again (3 tries at most).
6. When it prints `OK`, show the user the final title and thumbnail text.

## Rules

- No `<` or `>` in the description. No tags that are not about the video.
- For a made-for-kids channel: no "subscribe", "like" or "comment" asks.
- Do not upload. Upload stays a manual, private step:
  `PY scripts/youtube_upload.py <episode-name> --dry-run` then without `--dry-run`.
