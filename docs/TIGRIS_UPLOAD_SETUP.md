# Tigris upload setup

The admin dashboard uploads files directly from the browser to the private Tigris bucket using short-lived presigned PUT URLs. The Flask server never receives the large WAV or video bytes; it only creates signed URLs and verifies the resulting objects.

## 1. Server environment

Set these environment variables on the machine running Flask:

- `TIGRIS_ACCESS_KEY_ID`
- `TIGRIS_SECRET_ACCESS_KEY`
- `TIGRIS_BUCKET=suno-music-library`
- `TIGRIS_ENDPOINT=https://t3.storage.dev`
- `TIGRIS_REGION=auto`

Keep the secret access key on the server. Never put it in browser JavaScript or commit it to Git.

## 2. Configure bucket CORS

Browser uploads are cross-origin requests. In the Tigris bucket's CORS settings, add a rule for the exact origin(s) where this website is hosted. Include your local development origin while testing, and your deployed website origin when available.

Example S3-compatible CORS JSON (replace the example origins with the exact origins you use):

```json
[
  {
    "AllowedOrigins": [
      "http://localhost:5000",
      "https://your-real-site.example"
    ],
    "AllowedMethods": ["PUT", "GET", "HEAD"],
    "AllowedHeaders": ["Content-Type"],
    "ExposeHeaders": ["ETag"],
    "MaxAgeSeconds": 3600
  }
]
```

Replace the example production domain with your real site origin. Avoid using `*` for origins on a private media bucket.

## 3. Upload limits

- WAV audio: 150 MB maximum
- Artwork: 12 MB maximum (JPG, PNG, WebP)
- Music video: 500 MB maximum (MP4, WebM, MOV)
- Synchronized lyrics: 2 MB maximum (`.lrc`, plain text)

The WAV is required for a new track. Artwork, music videos, and LRC lyrics are optional. Uploads are sent one at a time and the dashboard displays upload progress.

## 4. How the flow works

1. The admin saves track metadata. A new entry is created as a draft.
2. Flask issues a 15-minute presigned PUT URL for each selected file.
3. The browser uploads each file directly to Tigris.
4. Flask checks that each object exists, is within its size limit, and has an allowed content type.
5. Flask stores only the Tigris object key in the song row.

## 5. Playback and synchronized lyrics

- Selecting a track without a video opens `audio_player.html` directly.
- Selecting a track with a video offers Audio Only or Video. Video opens `video_player.html`.
- The audio page supports play/pause, seeking, volume, and playback speed.
- The video page has its own play/pause, seek, volume, speed, and fullscreen controls.
- An optional `.lrc` file can contain standard line timestamps such as `[00:12.50]Words here`, or word-level timestamps such as `[00:09.96]<00:09.96>One <00:10.14>year...`.
- Word-level timestamps are preserved and highlighted individually. Both line-level and word-level lyric entries can be clicked to seek playback.
- Keep the bucket private. The API generates short-lived signed GET URLs for the WAV, video, artwork, and LRC file. Ensure your bucket CORS rule permits GET from the deployed site origin so the browser can fetch the LRC file.

## 6. Production settings

- Set a unique, randomly generated `SECRET_KEY`; the app refuses to start in production mode without one.
- Set `COOKIE_SECURE=1` when served over HTTPS. Use `COOKIE_SECURE=0` only for local HTTP development.
- Keep `FLASK_DEBUG=0` in production and run behind a production WSGI server such as Gunicorn.
- Set `ADMIN_PASSWORD_HASH` to a Werkzeug password hash, not the plaintext password.
- Configure `DATABASE_URL` to a persistent database for deployment. The lightweight startup migration adds the optional lyrics key to an existing songs table.

## 7. Important notes

The public player has not been changed. The existing songs API response shape is left as it was for the later player work.

## 7. Important notes

- If a browser upload fails with a CORS or network error, verify the bucket CORS rule and retry from the same website origin.
- If an upload fails after the track metadata was saved, the entry remains available; open its editor and select the file again.
- A track cannot be published until its WAV has been uploaded.
- Deleting a track entry does not currently delete its Tigris objects. Remove those objects separately if needed.
