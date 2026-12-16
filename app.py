import os
import secrets
from datetime import timedelta
from functools import wraps
from urllib.parse import urlsplit

import boto3
from botocore.config import Config
from dotenv import load_dotenv
from flask import Flask, abort, flash, jsonify, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash

load_dotenv()

app = Flask(__name__)
app.config.update(
    SECRET_KEY=os.environ.get("SECRET_KEY", "dev-only-change-this-before-deploying"),
    PERMANENT_SESSION_LIFETIME=timedelta(hours=8),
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
    # Direct media URLs are stored separately from future Tigris object keys.
    cover_url = db.Column(db.String(2048), nullable=True)
    audio_url = db.Column(db.String(2048), nullable=True)
    video_url = db.Column(db.String(2048), nullable=True)
    cover_key = db.Column(db.String(500), nullable=True)
    audio_key = db.Column(db.String(500), nullable=True)
    video_key = db.Column(db.String(500), nullable=True)
    published = db.Column(db.Boolean, nullable=False, default=False)
    created_at = db.Column(db.DateTime, server_default=db.func.now())


class Setting(db.Model):
    key = db.Column(db.String(80), primary_key=True)
    value = db.Column(db.Text, nullable=False, default="")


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
        app.logger.exception("Could not create a playback URL")
        return None


def clean_media_url(value, field_label):
    value = (value or "").strip()
    if not value:
        return None
    if len(value) > 2048:
        raise ValueError(f"{field_label} URL is too long (maximum 2048 characters).")
    parsed = urlsplit(value)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        raise ValueError(f"{field_label} must be a complete http:// or https:// URL.")
    if parsed.username or parsed.password:
        raise ValueError(f"{field_label} URL must not contain embedded login credentials.")
    return value


def admin_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if not session.get("is_admin"):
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
        supplied = request.form.get("_csrf_token", "")
        if not expected or not secrets.compare_digest(expected, supplied):
            abort(400, description="The form expired or its security token was invalid. Refresh and try again.")


@app.after_request
def security_headers(response):
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
    return response


@app.route("/")
def index():
    return render_template("index.html")


@app.get("/api/songs")
def api_songs():
    # Keep the listener API/player contract unchanged for now. URL-backed player
    # support will be wired after the playback requirements are finalized.
    songs = Song.query.filter_by(published=True).order_by(Song.created_at.desc()).all()
    return jsonify([
        {
            "id": song.id,
            "title": song.title,
            "artist": song.artist,
            "description": song.description,
            "cover_url": signed_file_url(song.cover_key),
            "audio_url": signed_file_url(song.audio_key),
            "video_url": signed_file_url(song.video_key) if song.video_key else None,
        }
        for song in songs
    ])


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
    return render_template("admin.html", songs=songs, storage_ready=storage_client() is not None)


def read_song_form(song):
    title = request.form.get("title", "").strip()
    artist = request.form.get("artist", "").strip()
    description = request.form.get("description", "").strip()
    if not title:
        raise ValueError("A track title is required.")
    if len(title) > 180 or len(artist) > 180:
        raise ValueError("Title and artist must be 180 characters or fewer.")
    if len(description) > 5000:
        raise ValueError("Description must be 5000 characters or fewer.")
    song.title = title
    song.artist = artist or "Unknown artist"
    song.description = description
    song.cover_url = clean_media_url(request.form.get("cover_url"), "Artwork")
    song.audio_url = clean_media_url(request.form.get("audio_url"), "WAV/audio")
    song.video_url = clean_media_url(request.form.get("video_url"), "Music video")


@app.post("/admin/songs")
@admin_required
def create_song():
    song = Song()
    try:
        read_song_form(song)
    except ValueError as error:
        flash(str(error), "error")
        return redirect(url_for("admin_dashboard"))
    db.session.add(song)
    db.session.commit()
    flash("Track details saved as a draft.", "success")
    return redirect(url_for("admin_dashboard"))


@app.post("/admin/songs/<int:song_id>/edit")
@admin_required
def edit_song(song_id):
    song = db.get_or_404(Song, song_id)
    try:
        read_song_form(song)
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
    flash("Track entry deleted. Stored objects are not automatically deleted.", "success")
    return redirect(url_for("admin_dashboard"))


@app.post("/admin/settings/default-video")
@admin_required
def set_default_video():
    value = request.form.get("default_video_url", "").strip()
    setting = db.session.get(Setting, "default_video_url")
    if setting is None:
        setting = Setting(key="default_video_url", value=value)
        db.session.add(setting)
    else:
        setting.value = value
    db.session.commit()
    flash("Default video setting saved.", "success")
    return redirect(url_for("admin_dashboard"))


def migrate_song_url_columns():
    """Add URL fields to existing SQLite databases without deleting old entries."""
    inspector = db.inspect(db.engine)
    if "song" not in inspector.get_table_names():
        return
    existing = {column["name"] for column in inspector.get_columns("song")}
    for name in ("cover_url", "audio_url", "video_url"):
        if name not in existing:
            db.session.execute(db.text(f"ALTER TABLE song ADD COLUMN {name} VARCHAR(2048)"))
    db.session.commit()


@app.get("/health")
def health():
    return {"status": "ok"}


with app.app_context():
    db.create_all()
    migrate_song_url_columns()


if __name__ == "__main__":
    app.run(debug=os.environ.get("FLASK_DEBUG") == "1")
