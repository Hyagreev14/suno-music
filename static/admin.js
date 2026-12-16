(() => {
  const csrf = document.querySelector('meta[name="csrf-token"]')?.content || "";
  const notice = document.getElementById("upload-notice");
  const limits = {
    audio: { max: 150 * 1024 * 1024, extensions: [".wav"], label: "WAV audio" },
    cover: { max: 12 * 1024 * 1024, extensions: [".jpg", ".jpeg", ".png", ".webp"], label: "artwork" },
    video: { max: 500 * 1024 * 1024, extensions: [".mp4", ".webm", ".mov"], label: "music video" },
    lyrics: { max: 2 * 1024 * 1024, extensions: [".lrc"], label: "LRC lyrics" }
  };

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
    return ["audio", "cover", "video", "lyrics"]
      .map(role => ({ role, file: form.elements[role]?.files?.[0] }))
      .filter(item => item.file);
  }

  function validateFiles(files) {
    for (const { role, file } of files) {
      const rule = limits[role];
      const name = file.name.toLowerCase();
      if (!rule.extensions.some(extension => name.endsWith(extension))) {
        throw new Error("Choose a supported file format for " + rule.label + ".");
      }
      if (!file.size || file.size > rule.max) {
        throw new Error(rule.label + " must be smaller than " + Math.floor(rule.max / 1024 / 1024) + " MB.");
      }
      if (!file.type && role !== "lyrics") {
        throw new Error("Your browser could not identify the " + rule.label + " file type. Try another file.");
      }
    }
  }

  function putFile(upload, file) {
    return new Promise((resolve, reject) => {
      const xhr = new XMLHttpRequest();
      xhr.open("PUT", upload.url);
      xhr.setRequestHeader("Content-Type", upload.content_type);
      xhr.upload.addEventListener("progress", event => {
        if (event.lengthComputable) {
          const percent = Math.round((event.loaded / event.total) * 100);
          showNotice("Uploading " + upload.role + "… " + percent + "%", "info");
        }
      });
      xhr.addEventListener("load", () => {
        if (xhr.status >= 200 && xhr.status < 300) resolve();
        else reject(new Error("Tigris upload failed for " + upload.role + " (HTTP " + xhr.status + "). Check the bucket CORS settings and try again."));
      });
      xhr.addEventListener("error", () => reject(new Error("Network error while uploading " + upload.role + ". Check your connection and bucket CORS settings.")));
      xhr.addEventListener("abort", () => reject(new Error("Upload cancelled.")));
      xhr.send(file);
    });
  }

  async function uploadTrackFiles(songId, files) {
    if (!files.length) return;
    const details = files.map(({ role, file }) => ({
      role, content_type: file.type || (role === "lyrics" ? "text/plain" : ""), size: file.size
    }));
    const signed = await postJSON("/admin/api/songs/" + songId + "/presign", { files: details });
    const completed = [];

    for (const upload of signed.uploads) {
      const chosen = files.find(item => item.role === upload.role);
      showNotice("Uploading " + upload.role + "… 0%", "info");
      await putFile(upload, chosen.file);
      completed.push({ role: upload.role, key: upload.key });
    }

    await postJSON("/admin/api/songs/" + songId + "/complete", { uploads: completed });
  }

  document.querySelectorAll(".track-editor").forEach(form => {
    form.addEventListener("submit", async event => {
      event.preventDefault();
      const button = form.querySelector('button[type="submit"]');
      const files = selectedFiles(form);
      const creating = form.dataset.mode === "create";
      const existingId = form.dataset.songId;

      try {
        validateFiles(files);
        if (creating && !files.some(item => item.role === "audio")) {
          throw new Error("Choose a WAV file before creating a new track.");
        }
      } catch (error) {
        showNotice(error.message, "error");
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
          creating ? "/admin/api/songs" : "/admin/api/songs/" + existingId,
          metadata
        );
        await uploadTrackFiles(saved.id, files);
        showNotice(files.length ? "Track details saved and files uploaded to Tigris." : "Track details saved.", "success");
        window.location.reload();
      } catch (error) {
        showNotice(error.message + " Track details have been saved; open the track editor to retry any file uploads.", "error");
      } finally {
        button.disabled = false;
        button.textContent = oldLabel;
      }
    });
  });
})();
