(() => {
  const id = document.body.dataset.songId;
  const $ = selector => document.querySelector(selector);
  const audio = $("#audio"), play = $("#play"), seek = $("#seek"), volume = $("#volume"), speed = $("#speed");
  const title = $("#track-title"), artist = $("#track-artist"), desc = $("#track-description"), art = $("#artwork");
  const lyricsBox = $("#lyrics"), lyricsState = $("#lyrics-state"), error = $("#error");
  let lyricLines = [], activeLine = -1;

  const timeValue = value => {
    const match = String(value).match(/^(\d{1,3}):(\d{2})(?:\.(\d{1,3}))?$/);
    if (!match) return null;
    return Number(match[1]) * 60 + Number(match[2]) + (match[3] ? Number("0." + match[3]) : 0);
  };
  const stamp = seconds => Number.isFinite(seconds)
    ? Math.floor(seconds / 60) + ":" + String(Math.floor(seconds % 60)).padStart(2, "0") : "0:00";

  function parseLrc(source) {
    const lines = [];
    let offset = 0;
    for (const raw of source.replace(/^\uFEFF/, "").split(/\r?\n/)) {
      const offsetMatch = raw.match(/^\[offset:([+-]?\d+)\]/i);
      if (offsetMatch) { offset = Number(offsetMatch[1]) / 1000; continue; }
      const stamps = [...raw.matchAll(/\[(\d{1,3}:\d{2}(?:\.\d{1,3})?)\]/g)];
      if (!stamps.length) continue;
      const content = raw.slice(stamps[stamps.length - 1].index + stamps[stamps.length - 1][0].length);
      if (!content.trim() || /^\[(ti|ar|al|by|re|ve|length|la):/i.test(content)) continue;
      const tokens = [];
      const pattern = /<((?:\d{1,3}:)?\d{1,3}:\d{2}(?:\.\d{1,3})?)>([^<]*)/g;
      let match;
      while ((match = pattern.exec(content)) !== null) {
        const at = timeValue(match[1]);
        if (at !== null && match[2]) tokens.push({ at: at + offset, text: match[2] });
      }
      const cleanText = content.replace(/<((?:\d{1,3}:)?\d{1,3}:\d{2}(?:\.\d{1,3})?)>/g, "");
      for (const item of stamps) {
        const at = timeValue(item[1]);
        if (at !== null) lines.push({ at: at + offset, text: cleanText, tokens });
      }
    }
    lines.sort((a, b) => a.at - b.at);
    return lines;
  }

  function renderLyrics() {
    lyricsBox.replaceChildren();
    if (!lyricLines.length) {
      const p = document.createElement("p"); p.className = "lyrics-placeholder";
      p.textContent = "Lyrics aren't available for this track."; lyricsBox.append(p); return;
    }
    lyricLines.forEach((line, index) => {
      const row = document.createElement("div"); row.className = "lyric-line"; row.dataset.index = index;
      if (line.tokens.length) {
        line.tokens.forEach((token, wordIndex) => {
          const button = document.createElement("button"); button.type = "button";
          button.className = "lyric-word";
          const trailingSpace = token.text.match(/\s+$/)?.[0] || "";
          button.textContent = token.text.slice(0, token.text.length - trailingSpace.length);
          button.dataset.word = wordIndex; button.setAttribute("aria-label", "Seek to " + token.text.trim());
          row.append(button);
          if (trailingSpace) row.append(document.createTextNode(trailingSpace));
        });
      } else {
        const button = document.createElement("button"); button.type = "button";
        button.className = "lyric-line-jump"; button.textContent = line.text;
        button.setAttribute("aria-label", "Seek to lyric line"); row.append(button);
      }
      lyricsBox.append(row);
    });
  }

  function syncLyrics() {
    if (!lyricLines.length) return;
    const now = audio.currentTime;
    let low = 0, high = lyricLines.length - 1, found = -1;
    while (low <= high) {
      const mid = (low + high) >> 1;
      if (lyricLines[mid].at <= now) { found = mid; low = mid + 1; } else high = mid - 1;
    }
    if (found !== activeLine) {
      activeLine = found;
      lyricsBox.querySelectorAll(".lyric-line").forEach((node, i) => node.classList.toggle("active", i === activeLine));
      if (found >= 0) lyricsBox.querySelector('[data-index="' + found + '"]')?.scrollIntoView({
        block: "center", behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth"
      });
    }
    if (found >= 0) {
      const line = lyricLines[found], next = lyricLines[found + 1]?.at ?? Infinity;
      if (line.tokens.length) {
        let word = -1;
        for (let i = 0; i < line.tokens.length; i++) {
          if (line.tokens[i].at <= now && (line.tokens[i + 1]?.at ?? next) > now) word = i;
        }
        lyricsBox.querySelector('[data-index="' + found + '"]')?.querySelectorAll(".lyric-word")
          .forEach((node, i) => node.classList.toggle("active", i === word));
      }
    }
  }

  lyricsBox.addEventListener("click", event => {
    const word = event.target.closest(".lyric-word");
    const lineNode = event.target.closest(".lyric-line");
    if (!lineNode) return;
    const line = lyricLines[Number(lineNode.dataset.index)];
    if (!line) return;
    const wordIndex = word ? Number(word.dataset.word) : -1;
    audio.currentTime = wordIndex >= 0 && line.tokens[wordIndex] ? line.tokens[wordIndex].at : line.at;
    if (audio.paused) audio.play().catch(() => {});
    syncLyrics();
  });

  function showError(message) { error.hidden = false; error.textContent = message; }
  function updatePlay() {
    play.textContent = audio.paused ? "▶" : "Ⅱ";
    play.setAttribute("aria-label", audio.paused ? "Play" : "Pause");
  }
  play.addEventListener("click", () => audio.paused
    ? audio.play().catch(() => showError("Playback couldn't start. Please try again.")) : audio.pause());
  audio.addEventListener("play", updatePlay); audio.addEventListener("pause", updatePlay); audio.addEventListener("ended", updatePlay);
  audio.addEventListener("loadedmetadata", () => { $("#duration").textContent = stamp(audio.duration); seek.disabled = false; });
  audio.addEventListener("timeupdate", () => {
    $("#current-time").textContent = stamp(audio.currentTime);
    if (Number.isFinite(audio.duration) && audio.duration > 0) seek.value = Math.round(audio.currentTime / audio.duration * 1000);
    syncLyrics();
  });
  audio.addEventListener("error", () => showError("The audio couldn't be loaded. The media link may have expired; return to the archive and reopen this track."));
  seek.addEventListener("input", () => { if (Number.isFinite(audio.duration)) audio.currentTime = Number(seek.value) / 1000 * audio.duration; syncLyrics(); });
  volume.addEventListener("input", () => audio.volume = Number(volume.value));
  speed.addEventListener("change", () => audio.playbackRate = Number(speed.value));

  fetch("/api/songs/" + encodeURIComponent(id))
    .then(response => { if (!response.ok) throw new Error("This track is unavailable."); return response.json(); })
    .then(async song => {
      title.textContent = song.title; artist.textContent = song.artist || ""; desc.textContent = song.description || "";
      if (song.cover_url) { const img = document.createElement("img"); img.src = song.cover_url; img.alt = ""; art.replaceChildren(img); }
      audio.src = song.audio_url; play.disabled = false; audio.load();
      if (!song.has_lyrics) { lyricsState.textContent = "NO LYRICS FILE"; renderLyrics(); return; }
      try {
        let response = await fetch("/api/songs/" + encodeURIComponent(id) + "/lyrics");
        let source;
        if (response.ok && response.headers.get("content-type")?.includes("text/plain")) source = await response.text();
        else {
          const legacy = response.ok ? await response.json() : null;
          const url = legacy?.lyrics_url || song.lyrics_url;
          if (!url) throw new Error("Lyrics are unavailable.");
          response = await fetch(url);
          if (!response.ok) throw new Error("Lyrics could not be loaded.");
          source = await response.text();
        }
        lyricLines = parseLrc(source); renderLyrics();
        lyricsState.textContent = lyricLines.some(line => line.tokens.length) ? "WORD-SYNCED LYRICS" : "LINE-SYNCED LYRICS";
        if (!lyricLines.length) lyricsState.textContent = "NO VALID LYRICS";
      } catch {
        lyricsState.textContent = "LYRICS UNAVAILABLE";
        const p = document.createElement("p"); p.className = "lyrics-placeholder";
        p.textContent = "Lyrics couldn't be loaded."; lyricsBox.replaceChildren(p);
      }
    })
    .catch(e => { showError(e.message || "Could not load this track."); title.textContent = "Track unavailable"; lyricsState.textContent = "UNAVAILABLE"; });
})();