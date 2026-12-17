# Catbox media setup

All track media is stored externally on Catbox. This application stores only direct HTTPS URLs; it does not upload, proxy, or download media.

## Supported URL types

- WAV audio: `.wav` (required before publishing)
- Artwork: `.jpg`, `.jpeg`, `.png`, or `.webp`
- Music video: `.mp4`
- Synchronized lyrics: `.lrc` or `.txt`

Upload each file separately to Catbox, then paste its direct file URL into the matching field in `/admin`. The player loads audio/video and artwork directly from those URLs; synchronized lyrics are fetched by the browser.

## Important notes

- Catbox's published terms restrict using Catbox as a source for videos streamed on sites other than files.catbox.moe directly without prior approval. A private, non-monetized site is not automatically exempt. Obtain permission before externally streaming Catbox-hosted MVs.
- Keep local backups. Catbox is not a guaranteed CDN or permanent storage service.
- Browser playback depends on Catbox allowing hotlinking, byte-range requests and (for LRC fetches) CORS. A URL passing extension validation does not guarantee playback.
- Anyone with access to the private site may be able to copy its Catbox URLs. Do not upload sensitive files.
- Deleting a track entry does not delete its Catbox files.

## Deployment

No object-storage credentials or upload dependencies are required. Keep `SECRET_KEY`, `ADMIN_PASSWORD_HASH`, `DATABASE_URL`, and secure-cookie settings configured. The application uses the existing database and stores the four direct media URL fields.

Older deployments may have unused object-storage key columns in their database. The app no longer reads or writes those columns; they can remain harmlessly in place. Add the corresponding Catbox URLs to every track before deploying if you need to preserve existing media. Keep a database backup.