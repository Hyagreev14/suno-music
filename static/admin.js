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
  document.querySelectorAll(".track-editor").forEach(form => {
    form.addEventListener("submit", async event => {
      event.preventDefault();
      const button = form.querySelector('button[type="submit"]');
      const creating = form.dataset.mode === "create";
      const metadata = { title: form.elements.title.value, artist: form.elements.artist.value, description: form.elements.description.value, audio_url: form.elements.audio_url.value.trim(), cover_url: form.elements.cover_url.value.trim(), video_url: form.elements.video_url.value.trim(), lyrics_url: form.elements.lyrics_url.value.trim() };
      button.disabled = true;
      const oldLabel = button.textContent;
      button.textContent = "Saving…";
      try {
        await postJSON(creating ? "/admin/api/songs" : "/admin/api/songs/" + form.dataset.songId, metadata);
        showNotice("Track details and media links saved.", "success");
        window.location.reload();
      } catch (error) { showNotice(error.message, "error"); }
      finally { button.disabled = false; button.textContent = oldLabel; }
    });
  });
})();