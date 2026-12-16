(() => {
  const csrf = document.querySelector('meta[name="csrf-token"]')?.content || "";
  const notice = document.getElementById("upload-notice");

  function showNotice(message, kind = "info") {
    notice.hidden = false;
    notice.className = "upload-notice " + kind;
    notice.textContent = message;
  }

  async function postJSON(url, data) {
    const response = await fetch(url, {
      method: "POST",
      headers: { "Content-Type": "application/json", "X-CSRF-Token": csrf },
      body: JSON.stringify(data)
    });
    const result = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(result.error || "The server rejected the request.");
    return result;
  }

  function selectedFiles(form) {
    return ["audio", "cover", "video"]
      .map(role => ({ role, file: form.elements[role]?.files?.[0] }))
      .filter(item => item.file);
  }

  async function uploadTrackFiles(songId, files) {
    if (!files.length) return;
    const details = files.map(({ role, file }) => ({
      role, name: file.name, content_type: file.type, size: file.size
    }));
    const signed = await postJSON(`/admin/api/songs/${songId}/presign`, { files: details });
    const completed = [];

    for (const upload of signed.uploads) {
      const chosen = files.find(item => item.role === upload.role);
      showNotice(`Uploading ${upload.role}…`, "info");
      const response = await fetch(upload.url, {
        method: "PUT",
        headers: { "Content-Type": upload.content_type },
        body: chosen.file
      });
      if (!response.ok) {
        throw new Error(`Tigris upload failed for ${upload.role} (HTTP ${response.status}). Check bucket CORS settings and try again.`);
      }
      completed.push({ role: upload.role, key: upload.key });
    }

    await postJSON(`/admin/api/songs/${songId}/complete`, { uploads: completed });
  }

  document.querySelectorAll(".track-editor").forEach(form => {
    form.addEventListener("submit", async event => {
      event.preventDefault();
      const button = form.querySelector('button[type="submit"]');
      const files = selectedFiles(form);
      const creating = form.dataset.mode === "create";
      const existingId = form.dataset.songId;

      if (creating && !files.some(item => item.role === "audio")) {
        showNotice("Choose a WAV file before creating a new track.", "error");
        return;
      }

      const metadata = {
        title: form.elements.title.value,
        artist: form.elements.artist.value,
        description: form.elements.description.value
      };

      button.disabled = true;
      const oldLabel = button.textContent;
      button.textContent = "Saving…";
      try {
        const saved = await postJSON(
          creating ? "/admin/api/songs" : `/admin/api/songs/${existingId}`,
          metadata
        );
        await uploadTrackFiles(saved.id, files);
        showNotice(files.length ? "Track details saved and files uploaded to Tigris." : "Track details saved.", "success");
        window.location.reload();
      } catch (error) {
        showNotice(error.message + " The track metadata is saved as a draft; you can retry the upload by editing it.", "error");
      } finally {
        button.disabled = false;
        button.textContent = oldLabel;
      }
    });
  });
})();