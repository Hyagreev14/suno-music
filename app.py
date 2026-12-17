import os
import secrets
from urllib.parse import urlparse
from datetime import timedelta
from functools import wraps
from dotenv import load_dotenv
from flask import Flask, abort, flash, jsonify, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash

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
    video_url = db.Column(db.String(1000), nullable=True)
    audio_url = db.Column(db.String(1000), nullable=True)
    cover_url = db.Column(db.String(1000), nullable=True)
    lyrics_url = db.Column(db.String(1000), nullable=True)  # Legacy external lyrics URL
    lyrics_text = db.Column(db.Text, nullable=True)
    published = db.Column(db.Boolean, nullable=False, default=False)
    created_at = db.Column(db.DateTime, server_default=db.func.now())


class Setting(db.Model):
    key = db.Column(db.String(80), primary_key=True)
    value = db.Column(db.Text, nullable=False, default="")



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
            "cover_url": song.cover_url,
            "has_video": bool(song.video_url),
            "has_lyrics": bool(song.lyrics_text or song.lyrics_url),
        }
        for song in songs
    ])


def public_song_or_404(song_id):
    song = db.get_or_404(Song, song_id)
    if not song.published or not song.audio_url:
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
        "cover_url": song.cover_url,
        "audio_url": song.audio_url,
        "video_url": song.video_url,
        "has_video": bool(song.video_url),
        "has_lyrics": bool(song.lyrics_text or song.lyrics_url),
    })


@app.get("/api/songs/<int:song_id>/lyrics")
def api_song_lyrics(song_id):
    song = public_song_or_404(song_id)
    if song.lyrics_text:
        response = app.response_class(song.lyrics_text, mimetype="text/plain; charset=utf-8")
        response.headers["Cache-Control"] = "public, max-age=300"
        return response
    if song.lyrics_url:
        return jsonify({"lyrics_url": song.lyrics_url})
    abort(404)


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
    if not song.video_url:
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
    return render_template("admin.html", songs=songs)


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


@app.post("/admin/api/songs/<int:song_id>/lyrics")
@admin_required
def api_upload_song_lyrics(song_id):
    song = db.get_or_404(Song, song_id)
    uploaded = request.files.get("lyrics_file")
    if not uploaded or not uploaded.filename:
        return jsonify({"error": "Choose an .lrc file to upload."}), 400
    if not uploaded.filename.lower().endswith(".lrc"):
        return jsonify({"error": "Only .lrc files are supported."}), 400
    raw = uploaded.read(256 * 1024 + 1)
    if len(raw) > 256 * 1024:
        return jsonify({"error": "The LRC file must be 256 KB or smaller."}), 400
    try:
        lyrics = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        return jsonify({"error": "The LRC file must use UTF-8 encoding."}), 400
    if not lyrics.strip():
        return jsonify({"error": "The LRC file is empty."}), 400
    if not __import__("re").search(r"\\[\\d{1,3}:\\d{2}(?:\\.\\d{1,3})?\\]", lyrics):
        return jsonify({"error": "No valid LRC line timestamps were found."}), 400
    song.lyrics_text = lyrics
    song.lyrics_url = None
    db.session.commit()
    return jsonify({"id": song.id, "message": "LRC lyrics uploaded and saved."})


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
    if not song.published and not song.audio_url:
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
    # db.create_all() does not add columns to existing SQLite databases.
    from sqlalchemy import inspect
    if "lyrics_text" not in {column["name"] for column in inspect(db.engine).get_columns("song")}:
        with db.engine.begin() as connection:
            connection.exec_driver_sql("ALTER TABLE song ADD COLUMN lyrics_text TEXT")


if __name__ == "__main__":
    app.run(debug=os.environ.get("FLASK_DEBUG") == "1")
