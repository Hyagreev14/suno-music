(() => {
  const list=document.querySelector("#song-list");
  if(!list)return;
  const search=document.querySelector("#search-input"),count=document.querySelector("#track-count"),empty=document.querySelector("#empty-state");
  const dialog=document.querySelector("#playback-choice"),choiceTrack=document.querySelector("#choice-track");
  const audioChoice=document.querySelector("#choose-audio"),videoChoice=document.querySelector("#choose-video");
  let songs=[],pending=null;
  const escapeHTML=value=>String(value??"").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
  function go(mode){if(!pending)return;location.href="/"+(mode==="video"?"video_player.html":"audio_player.html")+"?id="+encodeURIComponent(pending.id);}
  function choose(song){
    pending=song;
    if(song.has_video){choiceTrack.textContent=song.title+" · "+(song.artist||"");videoChoice.hidden=false;dialog.showModal();}
    else go("audio");
  }
  audioChoice.addEventListener("click",()=>go("audio"));
  videoChoice.addEventListener("click",()=>go("video"));
  dialog.addEventListener("click",event=>{if(event.target===dialog)dialog.close();});
  function render(){
    const q=search.value.trim().toLowerCase();
    const filtered=songs.filter(song=>[song.title,song.artist,song.description].join(" ").toLowerCase().includes(q));
    count.textContent=songs.length;empty.hidden=filtered.length>0;
    list.innerHTML=filtered.map(song=>'<button class="song-row" type="button" data-song-id="'+song.id+'"><span class="song-art">'+(song.cover_url?'<img src="'+escapeHTML(song.cover_url)+'" alt="" loading="lazy">':'<span>B.</span>')+'</span><span class="song-meta"><strong>'+escapeHTML(song.title)+'</strong><small>'+escapeHTML(song.artist||"BitBlock")+'</small></span><span class="song-tag">'+(song.has_video?"VIDEO + WAV":"WAV")+'</span><span class="row-play" aria-hidden="true">↗</span></button>').join("");
    list.querySelectorAll("[data-song-id]").forEach(button=>button.addEventListener("click",()=>{const song=songs.find(item=>String(item.id)===button.dataset.songId);if(song)choose(song);}));
  }
  search.addEventListener("input",render);
  fetch("/api/songs").then(response=>{if(!response.ok)throw new Error();return response.json();}).then(data=>{
    songs=Array.isArray(data)?data:[];render();
    if(!songs.length)list.innerHTML='<div class="loading-state"><p>The archive is waiting for its first release.</p></div>';
  }).catch(()=>{list.innerHTML='<div class="loading-state"><p>Could not load the collection. Please refresh in a moment.</p></div>';});
})();