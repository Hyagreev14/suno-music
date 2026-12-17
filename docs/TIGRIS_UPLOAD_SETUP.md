# Tigris upload setup

The admin dashboard uploads WAV audio, artwork, and synchronized lyrics directly from the browser to the private Tigris bucket using short-lived presigned PUT URLs. Music videos are **not uploaded to Tigris**: paste a direct HTTPS URL ending in `.mp4` into the track's Music Video URL field instead.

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

Avoid using `*` for origins on a private media bucket.

## 3. Upload limits

- WAV audio: 150 MB maximum
- Artwork: 12 MB maximum (JPG, PNG, WebP)
- Synchronized lyrics: 2 MB maximum (`.lrc`, plain text)
- Music videos: paste a direct HTTPS URL ending in `.mp4` (the URL is stored in the song database)

The WAV is required for a new track. Artwork, music videos, and LRC lyrics are optional.

## 4. How the media flow works

1. The admin saves track metadata and, optionally, a direct MP4 URL.
2. Flask validates that the video URL uses HTTPS and its path ends in `.mp4`.
3. The admin uploads selected WAV, artwork, and LRC files directly to Tigris.
4. Flask verifies each uploaded object and stores its Tigris key. It stores the MP4 URL separately in `song.video_url`.
5. The public song API returns the direct MP4 URL to the custom HTML5 video player.

Use a direct media-file URL, not a video watch page or an embedded YouTube URL. The media host must permit playback from this website and support browser video requests (including byte-range requests for reliable seeking).

## 5. Playback and synchronized lyrics

- Selecting a track without a video opens `audio_player.html` directly.
- Selecting a track with a video offers Audio Only or Video. Video opens `video_player.html`.
- The video player uses the native HTML5 `<video>` element and the URL returned by the songs API.
- The audio and video pages support play/pause, seeking, volume, and playback speed.
- An optional `.lrc` file can contain standard line timestamps such as `[00:12.50]Words here`, or word-level timestamps such as `[00:09.96]<00:09.96>One <00:10.14>year...`.
- Word-level timestamps are preserved and highlighted individually. Both line-level and word-level lyric entries can be clicked to seek playback.
- The API generates short-lived signed GET URLs for WAV, artwork, and LRC files. Ensure bucket CORS permits GET from the deployed site origin so the browser can fetch the LRC file.

## 6. Production settings

- Set a unique, randomly generated `SECRET_KEY`; the app refuses to start in production mode without one.
- Set `COOKIE_SECURE=1` when served over HTTPS. Use `COOKIE_SECURE=0` only for local HTTP development.
- Keep `FLASK_DEBUG=0` in production and run behind a production WSGI server such as Gunicorn.
- Set `ADMIN_PASSWORD_HASH` to a Werkzeug password hash, not the plaintext password.
- Configure `DATABASE_URL` to a persistent database for deployment. Startup migrations add the optional lyrics key and video URL columns to existing songs tables.

## 7. Important notes

- Tigris bucket CORS applies to WAV, artwork, and LRC uploads/downloads. The external video host has its own playback and CORS/range-request behavior.
- A track cannot be published until its WAV has been uploaded.
- Deleting a track entry does not currently delete its Tigris objects. Remove those objects separately if needed.
