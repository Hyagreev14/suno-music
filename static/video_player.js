(() => {
  const id=document.body.dataset.songId, $=s=>document.querySelector(s);
  const video=$("#video"), shell=$("#video-shell"), play=$("#play"), big=$("#big-play"), seek=$("#seek"), volume=$("#volume"), speed=$("#speed"), error=$("#error");
  const stamp=t=>Number.isFinite(t)?Math.floor(t/60)+":"+String(Math.floor(t%60)).padStart(2,"0"):"0:00";
  function update(){const playing=!video.paused;play.textContent=playing?"Ⅱ":"▶";play.setAttribute("aria-label",playing?"Pause":"Play");big.textContent=playing?"Ⅱ":"▶";shell.classList.toggle("is-playing",playing);}
  function toggle(){if(video.paused)video.play().catch(()=>{error.hidden=false;error.textContent="Playback couldn't start. Please try again.";});else video.pause();}
  play.addEventListener("click",toggle);big.addEventListener("click",toggle);video.addEventListener("click",toggle);video.addEventListener("play",update);video.addEventListener("pause",update);video.addEventListener("ended",update);
  video.addEventListener("loadedmetadata",()=>{$("#duration").textContent=stamp(video.duration);});
  video.addEventListener("timeupdate",()=>{$("#current-time").textContent=stamp(video.currentTime);if(Number.isFinite(video.duration)&&video.duration>0)seek.value=Math.round(video.currentTime/video.duration*1000);});
  video.addEventListener("error",()=>{error.hidden=false;error.textContent="The video couldn't be loaded. Return to the archive and reopen this track.";});
  seek.addEventListener("input",()=>{if(Number.isFinite(video.duration))video.currentTime=Number(seek.value)/1000*video.duration;});
  volume.addEventListener("input",()=>video.volume=Number(volume.value));speed.addEventListener("change",()=>video.playbackRate=Number(speed.value));
  $("#fullscreen").addEventListener("click",()=>{const target=shell;if(document.fullscreenElement)document.exitFullscreen?.();else target.requestFullscreen?.();});
  fetch("/api/songs/"+encodeURIComponent(id)).then(r=>{if(!r.ok)throw new Error("This track is unavailable.");return r.json();}).then(song=>{
    if(!song.video_url)throw new Error("This track doesn't have a video.");
    $("#track-title").textContent=song.title;$("#track-artist").textContent=song.artist||"";
    $("#audio-link").href="/audio_player.html?id="+encodeURIComponent(id);
    video.src=song.video_url;video.load();
  }).catch(e=>{error.hidden=false;error.textContent=e.message||"Could not load this video.";});
})();