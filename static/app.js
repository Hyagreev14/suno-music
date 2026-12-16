(() => {
  const list = document.querySelector("#song-list");
  if (!list) return;

  const audio = document.querySelector("#audio-player");
  const video = document.querySelector("#music-video");
  const stage = document.querySelector("#visual-stage");
  const playButton = document.querySelector("#play-button");
  const playIcon = document.querySelector("#play-icon");
  const seek = document.querySelector("#seek-bar");
  const currentTime = document.querySelector("#current-time");
  const duration = document.querySelector("#duration");
  const title = document.querySelector("#now-title");
  const artist = document.querySelector("#now-artist");
  const description = document.querySelector("#now-description");
  const status = document.querySelector("#player-status");
  const videoLabel = document.querySelector("#video-label");
  const count = document.querySelector("#track-count");
  const search = document.querySelector("#search-input");
  const empty = document.querySelector("#empty-state");

  let songs = [];
  let activeSong = null;

  const escapeHTML = (value = "") => String(value).replace(/[&<>"']/g, char => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"
  })[char]);

  const formatTime = seconds => {
    if (!Number.isFinite(seconds)) return "0:00";
    const mins = Math.floor(seconds / 60);
    const secs = Math.floor(seconds % 60).toString().padStart(2, "0");
    return `${mins}:${secs}`;
  };

  function renderSongs() {
    const query = search.value.trim().toLowerCase();
    const filtered = songs.filter(song =>
      [song.title, song.artist, song.description].join(" ").toLowerCase().includes(query)
    );

    count.textContent = songs.length;
    empty.hidden = filtered.length !== 0;
    list.innerHTML = filtered.map(song => {
      const selected = activeSong && activeSong.id === song.id;
      return `<button class="song-row ${selected ? "is-active" : ""}" type="button" data-song-id="${song.id}">
        <span class="song-art">${song.cover_url ? `<img src="${escapeHTML(song.cover_url)}" alt="" loading="lazy">` : '<span>B.</span>'}</span>
        <span class="song-meta"><strong>${escapeHTML(song.title)}</strong><small>${escapeHTML(song.artist || "BitBlock")}</small></span>
        <span class="song-tag">${song.video_url ? "VIDEO + WAV" : "WAV"} </span>
        <span class="row-play" aria-hidden="true">${selected && !audio.paused ? "Ⅱ" : "▶"}</span>
      </button>`;
    }).join("");

    list.querySelectorAll("[data-song-id]").forEach(button => {
      button.addEventListener("click", () => {
        const song = songs.find(item => String(item.id) === button.dataset.songId);
        if (song) selectSong(song);
      });
    });
  }

  function updatePlayState() {
    const playing = !audio.paused;
    playIcon.textContent = playing ? "Ⅱ" : "▶";
    playButton.setAttribute("aria-label", playing ? "Pause" : "Play");
    status.textContent = playing ? "NOW PLAYING" : "PAUSED";
    stage.classList.toggle("is-playing", playing);
    renderSongs();
  }

  function selectSong(song) {
    if (!song.audio_url) {
      status.textContent = "AUDIO NOT AVAILABLE";
      return;
    }
    activeSong = song;
    title.textContent = song.title;
    artist.textContent = song.artist || "BitBlock";
    description.textContent = song.description || "No description added.";
    audio.src = song.audio_url;
    audio.load();

    if (song.video_url) {
      video.src = song.video_url;
      video.hidden = false;
      stage.classList.add("has-video");
      videoLabel.textContent = "OFFICIAL MUSIC VIDEO";
      video.load();
    } else {
      video.pause();
      video.removeAttribute("src");
      video.load();
      video.hidden = true;
      stage.classList.remove("has-video");
      videoLabel.textContent = "AUDIO EXPERIENCE";
    }

    playButton.disabled = false;
    seek.disabled = false;
    status.textContent = song.video_url ? "VIDEO AVAILABLE" : "READY TO PLAY";
    renderSongs();
    audio.play().catch(() => {
      status.textContent = "PRESS PLAY TO LISTEN";
    });
  }

  playButton.addEventListener("click", () => {
    if (!activeSong) return;
    if (audio.paused) audio.play().catch(() => {});
    else audio.pause();
  });

  audio.addEventListener("play", () => {
    if (activeSong?.video_url && video.readyState >= 2) video.play().catch(() => {});
    updatePlayState();
  });
  audio.addEventListener("pause", () => {
    video.pause();
    updatePlayState();
  });
  audio.addEventListener("ended", () => {
    video.pause();
    updatePlayState();
  });
  audio.addEventListener("loadedmetadata", () => {
    duration.textContent = formatTime(audio.duration);
    seek.value = 0;
  });
  audio.addEventListener("timeupdate", () => {
    currentTime.textContent = formatTime(audio.currentTime);
    if (Number.isFinite(audio.duration) && audio.duration > 0) {
      seek.value = Math.round((audio.currentTime / audio.duration) * 1000);
    }
  });
  seek.addEventListener("input", () => {
    if (Number.isFinite(audio.duration)) audio.currentTime = (Number(seek.value) / 1000) * audio.duration;
  });
  video.addEventListener("click", () => {
    if (audio.paused) audio.play().catch(() => {});
    else audio.pause();
  });
  search.addEventListener("input", renderSongs);

  fetch("/api/songs")
    .then(response => {
      if (!response.ok) throw new Error("Could not load songs");
      return response.json();
    })
    .then(data => {
      songs = Array.isArray(data) ? data : [];
      renderSongs();
      if (!songs.length) {
        list.innerHTML = '<div class="loading-state"><p>The archive is waiting for its first release.</p></div>';
      }
    })
    .catch(() => {
      list.innerHTML = '<div class="loading-state"><p>Could not load the collection. Please refresh in a moment.</p></div>';
      status.textContent = "CONNECTION ISSUE";
    });
})();