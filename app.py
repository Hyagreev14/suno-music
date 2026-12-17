import os
import secrets
import uuid
from urllib.parse import urlparse
from datetime import timedelta
from functools import wraps

import boto3
from botocore.config import Config
from dotenv import load_dotenv
from flask import Flask, abort, flash, jsonify, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash
from sqlalchemy import inspect

load_dotenv()

DEBUG_MODE = os.environ.get("FLASK_DEBUG") == "1"
SECRET_KEY = os.environ.get("SECRET_KEY")
if not SECRET_KEY:
    if not DEBUG_MODE:
        raise RuntimeError("Set a unique SECRET_KEY environment variable before starting the production server.")
    SECRET_KEY = secrets.token_urlsafe(48)

app = Flask(__name__)
app.config.update(
    SECRET_KEY=SECRET_KEY,
    PERMANENT_SESSION_LIFETIME=timedelta(hours=8),
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=os.environ.get("COOKIE_SECURE", "0" if DEBUG_MODE else "1") == "1",
    MAX_CONTENT_LENGTH=2 * 1024 * 1024,
)

from flask_sqlalchemy import SQLAlchemy

app.config["SQLALCHEMY_DATABASE_URI"] = os.environ.get(
    "DATABASE_URL", "sqlite:///suno_music.sqlite3"
)
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False

db = SQLAlchemy(app)


class Song(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(180), nullable=False)
    artist = db.Column(db.String(180), nullable=False, default="BitBlock")
    description = db.Column(db.Text, nullable=False, default="")
    cover_key = db.Column(db.String(500), nullable=True)
    audio_key = db.Column(db.String(500), nullable=True)
    video_key = db.Column(db.String(500), nullable=True)  # Legacy Tigris videos
    video_url = db.Column(db.String(1000), nullable=True)
    audio_url = db.Column(db.String(1000), nullable=True)
    cover_url = db.Column(db.String(1000), nullable=True)
    lyrics_url = db.Column(db.String(1000), nullable=True)
    lyrics_key = db.Column(db.String(500), nullable=True)
    published = db.Column(db.Boolean, nullable=False, default=False)
    created_at = db.Column(db.DateTime, server_default=db.func.now())


class Setting(db.Model):
    key = db.Column(db.String(80), primary_key=True)
    value = db.Column(db.Text, nullable=False, default="")


UPLOAD_RULES = {
    "audio": {
        "max_bytes": 150 * 1024 * 1024,
        "types": {"audio/wav": "wav", "audio/x-wav": "wav", "audio/wave": "wav", "audio/vnd.wave": "wav"},
        "column": "audio_key",
    },
    "cover": {
        "max_bytes": 12 * 1024 * 1024,
        "types": {"image/jpeg": "jpg", "image/png": "png", "image/webp": "webp"},
        "column": "cover_key",
    },
    "lyrics": {
        "max_bytes": 2 * 1024 * 1024,
        "types": {"text/plain": "lrc", "application/octet-stream": "lrc"},
        "column": "lyrics_key",
    },
}


def storage_client():
    required = ["TIGRIS_ACCESS_KEY_ID", "TIGRIS_SECRET_ACCESS_KEY", "TIGRIS_BUCKET"]
    if not all(os.environ.get(name) for name in required):
        return None
    return boto3.client(
        "s3",
        endpoint_url=os.environ.get("TIGRIS_ENDPOINT", "https://t3.storage.dev"),
        aws_access_key_id=os.environ["TIGRIS_ACCESS_KEY_ID"],
        aws_secret_access_key=os.environ["TIGRIS_SECRET_ACCESS_KEY"],
        region_name=os.environ.get("TIGRIS_REGION", "auto"),
        config=Config(signature_version="s3v4"),
    )


def bucket_name():
    return os.environ.get("TIGRIS_BUCKET", "")


def signed_file_url(key, expires=3600):
    if not key:
        return None
    client = storage_client()
    if not client:
        return None
    try:
        return client.generate_presigned_url(
            "get_object",
            Params={"Bucket": bucket_name(), "Key": key},
            ExpiresIn=expires,
        )
    except Exception:
        app.logger.exception("Could not create a signed file URL")
        return None


def admin_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if not session.get("is_admin"):
            if request.path.startswith("/admin/api/"):
                return jsonify({"error": "Your admin session has expired. Sign in again."}), 401
            return redirect(url_for("admin_login", next=request.path))
        return view(*args, **kwargs)
    return wrapped


@app.context_processor
def inject_csrf_token():
    def csrf_token():
        if "_csrf_token" not in session:
            session["_csrf_token"] = secrets.token_urlsafe(32)
        return session["_csrf_token"]
    return {"csrf_token": csrf_token}


@app.before_request
def protect_post_requests():
    if request.method == "POST":
        expected = session.get("_csrf_token", "")
        supplied = request.form.get("_csrf_token", "") or request.headers.get("X-CSRF-Token", "")
        if not expected or not secrets.compare_digest(expected, supplied):
            abort(400, description="The form expired or its security token was invalid. Refresh and try again.")


@app.after_request
def security_headers(response):
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Cache-Control", "no-store" if request.path.startswith("/admin") else "public, max-age=60")
    response.headers.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
    return response


@app.route("/")
def index():
    return render_template("index.html")


@app.get("/api/songs")
def api_songs():
    songs = Song.query.filter_by(published=True).order_by(Song.created_at.desc()).all()
    return jsonify([
        {
            "id": song.id,
            "title": song.title,
            "artist": song.artist,
            "description": song.description,
            "cover_url": song.cover_url or signed_file_url(song.cover_key),
            "has_video": bool(song.video_url or song.video_key),
            "has_lyrics": bool(song.lyrics_url or song.lyrics_key),
        }
        for song in songs
    ])


def public_song_or_404(song_id):
    song = db.get_or_404(Song, song_id)
    if not song.published or not (song.audio_url or song.audio_key):
        abort(404)
    return song


@app.get("/api/songs/<int:song_id>")
def api_song(song_id):
    song = public_song_or_404(song_id)
    return jsonify({
        "id": song.id,
        "title": song.title,
        "artist": song.artist,
        "description": song.description,
        "cover_url": song.cover_url or signed_file_url(song.cover_key),
        "audio_url": song.audio_url or signed_file_url(song.audio_key),
        "video_url": song.video_url or (signed_file_url(song.video_key) if song.video_key else None),
        "lyrics_url": song.lyrics_url or (signed_file_url(song.lyrics_key) if song.lyrics_key else None),
        "has_video": bool(song.video_url or song.video_key),
        "has_lyrics": bool(song.lyrics_url or song.lyrics_key),
    })


@app.get("/audio_player.html")
def audio_player():
    song_id = request.args.get("id", type=int)
    if not song_id:
        abort(404)
    song = public_song_or_404(song_id)
    return render_template("audio_player.html", song_id=song.id)


@app.get("/video_player.html")
def video_player():
    song_id = request.args.get("id", type=int)
    if not song_id:
        abort(404)
    song = public_song_or_404(song_id)
    if not (song.video_url or song.video_key):
        abort(404)
    return render_template("video_player.html", song_id=song.id)


@app.route("/admin/login", methods=["GET", "POST"])
def admin_login():
    if request.method == "POST":
        password_hash = os.environ.get("ADMIN_PASSWORD_HASH", "")
        supplied = request.form.get("password", "")
        if password_hash and check_password_hash(password_hash, supplied):
            session.clear()
            session["is_admin"] = True
            session["_csrf_token"] = secrets.token_urlsafe(32)
            session.permanent = True
            return redirect(url_for("admin_dashboard"))
        flash("That password didn't match. Try again.", "error")
    return render_template("login.html")


@app.post("/admin/logout")
@admin_required
def admin_logout():
    session.clear()
    return redirect(url_for("index"))


@app.route("/admin")
@admin_required
def admin_dashboard():
    songs = Song.query.order_by(Song.created_at.desc()).all()
    return render_template("admin.html", songs=songs, storage_ready=True)


def validate_media_url(value, label, extensions):
    value = (value or "").strip()
    if not value:
        return None
    parsed = urlparse(value)
    if (len(value) > 1000 or parsed.scheme != "https" or not parsed.netloc
            or not any(parsed.path.lower().endswith(ext) for ext in extensions)):
        raise ValueError("Enter a direct HTTPS " + label + " URL ending in " + ", ".join(extensions) + ".")
    return value


def read_song_data(data, song):
    title = (data.get("title") or "").strip()
    artist = (data.get("artist") or "").strip()
    description = (data.get("description") or "").strip()
    if not title:
        raise ValueError("A track title is required.")
    if len(title) > 180 or len(artist) > 180:
        raise ValueError("Title and artist must be 180 characters or fewer.")
    if len(description) > 5000:
        raise ValueError("Description must be 5000 characters or fewer.")
    song.title = title
    song.artist = artist or "Unknown artist"
    song.description = description
    song.audio_url = validate_media_url(data.get("audio_url"), "WAV audio", (".wav",))
    song.cover_url = validate_media_url(data.get("cover_url"), "artwork", (".jpg", ".jpeg", ".png", ".webp"))
    song.video_url = validate_media_url(data.get("video_url"), "music video", (".mp4",))
    song.lyrics_url = validate_media_url(data.get("lyrics_url"), "lyrics", (".lrc", ".txt"))

@app.post("/admin/api/songs")
@admin_required
def api_create_song():
    data = request.get_json(silent=True) or {}
    song = Song()
    try:
        read_song_data(data, song)
    except ValueError as error:
        return jsonify({"error": str(error)}), 400
    db.session.add(song)
    db.session.commit()
    return jsonify({"id": song.id, "message": "Track draft created."}), 201


@app.post("/admin/api/songs/<int:song_id>")
@admin_required
def api_update_song(song_id):
    song = db.get_or_404(Song, song_id)
    data = request.get_json(silent=True) or {}
    try:
        read_song_data(data, song)
    except ValueError as error:
        return jsonify({"error": str(error)}), 400
    db.session.commit()
    return jsonify({"id": song.id, "message": "Track details saved."})


@app.post("/admin/songs/<int:song_id>/edit")
@admin_required
def edit_song(song_id):
    song = db.get_or_404(Song, song_id)
    try:
        read_song_data(request.form, song)
    except ValueError as error:
        flash(str(error), "error")
        return redirect(url_for("admin_dashboard"))
    db.session.commit()
    flash(f'“{song.title}” was updated.', "success")
    return redirect(url_for("admin_dashboard"))


@app.post("/admin/songs/<int:song_id>/publish")
@admin_required
def toggle_publish(song_id):
    song = db.get_or_404(Song, song_id)
    if not song.published and not (song.audio_url or song.audio_key):
        flash("Add a direct WAV URL before publishing this track.", "error")
        return redirect(url_for("admin_dashboard"))
    song.published = not song.published
    db.session.commit()
    flash("Track published." if song.published else "Track moved back to drafts.", "success")
    return redirect(url_for("admin_dashboard"))


@app.post("/admin/songs/<int:song_id>/delete")
@admin_required
def delete_song(song_id):
    song = db.get_or_404(Song, song_id)
    db.session.delete(song)
    db.session.commit()
    flash("Track entry deleted. Catbox files are not automatically deleted.", "success")
    return redirect(url_for("admin_dashboard"))


@app.get("/health")
def health():
    return {"status": "ok"}


with app.app_context():
    db.create_all()
    # Lightweight forward migration for existing SQLite deployments.
    inspector = inspect(db.engine)
    if "song" in inspector.get_table_names():
        columns = {column["name"] for column in inspector.get_columns("song")}
        with db.engine.begin() as connection:
            if "lyrics_key" not in columns:
                connection.exec_driver_sql("ALTER TABLE song ADD COLUMN lyrics_key VARCHAR(500)")
            if "video_url" not in columns:
                connection.exec_driver_sql("ALTER TABLE song ADD COLUMN video_url VARCHAR(1000)")
            for column in ("audio_url", "cover_url", "lyrics_url"):
                if column not in columns:
                    connection.exec_driver_sql(f"ALTER TABLE song ADD COLUMN {column} VARCHAR(1000)")


if __name__ == "__main__":
    app.run(debug=os.environ.get("FLASK_DEBUG") == "1")
