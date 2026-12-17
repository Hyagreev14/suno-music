(() => {
  const csrf = document.querySelector('meta[name="csrf-token"]')?.content || "";
  const notice = document.getElementById("upload-notice");
  function showNotice(message, kind = "info") {
    notice.hidden = false;
    notice.className = "upload-notice " + kind;
    notice.textContent = message;
  }
  async function postJSON(url, data) {
    const response = await fetch(url, { method: "POST", headers: { "Content-Type": "application/json", "X-CSRF-Token": csrf }, body: JSON.stringify(data) });
    const result = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(result.error || "The server rejected the request.");
    return result;
  }
  async function uploadLyrics(songId, file) {
    const body = new FormData();
    body.append("lyrics_file", file);
    const response = await fetch("/admin/api/songs/" + songId + "/lyrics", {
      method: "POST", headers: { "X-CSRF-Token": csrf }, body
    });
    const result = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(result.error || "The LRC upload failed.");
    return result;
  }
  document.querySelectorAll(".track-editor").forEach(form => {
    form.addEventListener("submit", async event => {
      event.preventDefault();
      const button = form.querySelector('button[type="submit"]');
      const creating = form.dataset.mode === "create";
      const file = form.elements.lyrics_file?.files?.[0] || null;
      const metadata = {
        title: form.elements.title.value, artist: form.elements.artist.value,
        description: form.elements.description.value,
        audio_url: form.elements.audio_url.value.trim(),
        cover_url: form.elements.cover_url.value.trim(),
        video_url: form.elements.video_url.value.trim(),
        lyrics_url: ""
      };
      button.disabled = true;
      const oldLabel = button.textContent;
      button.textContent = "Saving…";
      try {
        const saved = await postJSON(creating ? "/admin/api/songs" : "/admin/api/songs/" + form.dataset.songId, metadata);
        const songId = creating ? saved.id : form.dataset.songId;
        if (file) await uploadLyrics(songId, file);
        showNotice(file ? "Track saved and LRC lyrics uploaded." : "Track details and media links saved.", "success");
        window.location.reload();
      } catch (error) { showNotice(error.message, "error"); }
      finally { button.disabled = false; button.textContent = oldLabel; }
    });
  });
})();