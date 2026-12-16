import os
import secrets
from datetime import timedelta
from functools import wraps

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

# SQLite is ideal for this small library. PythonAnywhere should keep this file
# in a persistent project directory, not in a temporary folder.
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


def admin_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if not session.get("is_admin"):
            return redirect(url_for("admin_login", next=request.path))
        return view(*args, **kwargs)
    return wrapped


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


@app.post("/admin/songs")
@admin_required
def create_song():
    title = request.form.get("title", "").strip()
    artist = request.form.get("artist", "BitBlock").strip() or "BitBlock"
    description = request.form.get("description", "").strip()
    if not title:
        flash("A song title is required.", "error")
        return redirect(url_for("admin_dashboard"))
    song = Song(title=title, artist=artist, description=description)
    db.session.add(song)
    db.session.commit()
    flash("Song added. You can attach its files next.", "success")
    return redirect(url_for("admin_dashboard"))


@app.post("/admin/songs/<int:song_id>/publish")
@admin_required
def toggle_publish(song_id):
    song = db.get_or_404(Song, song_id)
    song.published = not song.published
    db.session.commit()
    return redirect(url_for("admin_dashboard"))


@app.post("/admin/songs/<int:song_id>/delete")
@admin_required
def delete_song(song_id):
    song = db.get_or_404(Song, song_id)
    db.session.delete(song)
    db.session.commit()
    flash("Song entry deleted. Stored objects are not automatically deleted.", "success")
    return redirect(url_for("admin_dashboard"))


@app.post("/admin/settings/default-video")
@admin_required
def set_default_video():
    # Reserved for a future optional site-wide visualizer/default video.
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


@app.get("/health")
def health():
    return {"status": "ok"}


with app.app_context():
    db.create_all()


if __name__ == "__main__":
    app.run(debug=os.environ.get("FLASK_DEBUG") == "1")
