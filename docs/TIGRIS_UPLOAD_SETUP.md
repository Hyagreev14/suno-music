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

The WAV is required for a new track. Artwork and music videos are optional. Uploads are sent one at a time and the dashboard displays upload progress.

## 4. How the flow works

1. The admin saves track metadata. A new entry is created as a draft.
2. Flask issues a 15-minute presigned PUT URL for each selected file.
3. The browser uploads each file directly to Tigris.
4. Flask checks that each object exists, is within its size limit, and has an allowed content type.
5. Flask stores only the Tigris object key in the song row.

The public player has not been changed. The existing songs API response shape is left as it was for the later player work.

## 5. Important notes

- If a browser upload fails with a CORS or network error, verify the bucket CORS rule and retry from the same website origin.
- If an upload fails after the track metadata was saved, the entry remains available; open its editor and select the file again.
- A track cannot be published until its WAV has been uploaded.
- Deleting a track entry does not currently delete its Tigris objects. Remove those objects separately if needed.
