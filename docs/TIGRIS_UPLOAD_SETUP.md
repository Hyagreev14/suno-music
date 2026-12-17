# Catbox direct-media setup

The admin dashboard stores direct Catbox URLs for every media asset. Flask does not upload, proxy, or download media.

## Supported media URLs

- WAV audio: direct HTTPS URL ending in `.wav` (required before publishing)
- Artwork: direct HTTPS URL ending in `.jpg`, `.jpeg`, `.png`, or `.webp`
- Music video: direct HTTPS URL ending in `.mp4`
- Synchronized lyrics: direct HTTPS URL ending in `.lrc` or `.txt`

Paste the direct file URL from Catbox into the matching field in `/admin`. Do not paste a Catbox page URL or a video watch page.

## How it works

1. Upload each media file to Catbox separately.
2. Paste its direct file URL into the track editor.
3. Flask validates HTTPS and the file extension, then stores the URL in the song database.
4. The public API returns those URLs and the browser loads media directly from Catbox using native HTML audio/video elements.
5. LRC files are fetched by the browser and parsed for synchronized lyrics.

Existing Tigris-backed songs remain readable through their legacy storage keys. Edit each song and add direct URLs to migrate its assets. No Tigris credentials are needed for new URL-based media.

## Important hosting notes

- Catbox's published terms specifically restrict using Catbox as a source for videos streamed on sites other than files.catbox.moe directly without prior approval. A private, non-monetized site is not automatically exempt from that video clause. Get permission before using Catbox-hosted MVs in this external player.
- Catbox is not a guaranteed CDN or permanent backup. Keep original WAV, MP4, artwork and LRC files elsewhere.
- A URL can pass the app's extension check and still fail in a browser if the host blocks hotlinking, CORS requests (needed for LRC fetch), byte-range requests (useful for media seeking), or the relevant MIME type.
- Anyone who can access the private site may be able to copy the public Catbox URLs. Do not upload sensitive material.
- Deleting a track does not delete its Catbox files. Legacy Tigris objects are not automatically migrated or deleted.

## Deployment

Keep the Flask `SECRET_KEY`, `ADMIN_PASSWORD_HASH`, `DATABASE_URL`, and secure-cookie settings configured as before. Startup migration adds `audio_url`, `cover_url`, and `lyrics_url` columns to existing song tables.