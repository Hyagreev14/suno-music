(() => {
  const id = document.body.dataset.songId;
  const $ = selector => document.querySelector(selector);
  const audio = $("#audio"), play = $("#play"), seek = $("#seek"), volume = $("#volume"), speed = $("#speed");
  const title = $("#track-title"), artist = $("#track-artist"), desc = $("#track-description"), art = $("#artwork");
  const lyricsBox = $("#lyrics"), lyricsState = $("#lyrics-state"), error = $("#error");
  let lyricLines = [], activeLine = -1, offset = 0;

  const timeValue = value => {
    const match = String(value).match(/^(\d{1,3}):(\d{2})(?:\.(\d{1,3}))?$/);
    if (!match) return null;
    return Number(match[1]) * 60 + Number(match[2]) + (match[3] ? Number("0." + match[3]) : 0);
  };
  const stamp = seconds => {
    if (!Number.isFinite(seconds)) return "0:00";
    return Math.floor(seconds / 60) + ":" + String(Math.floor(seconds % 60)).padStart(2,"0");
  };
  function parseLrc(source) {
    const lines = [];
    let currentOffset = 0;
    for (const raw of source.replace(/^\uFEFF/,"").split(/\r?\n/)) {
      const off = raw.match(/^\[offset:([+-]?\d+)\]/i);
      if (off) { currentOffset = Number(off[1]) / 1000; continue; }
      const stamps = [...raw.matchAll(/\[(\d{1,3}:\d{2}(?:\.\d{1,3})?)\]/g)];
      if (!stamps.length) continue;
      const textStart = stamps[stamps.length - 1].index + stamps[stamps.length - 1][0].length;
      const content = raw.slice(textStart);
      if (!content.trim() || /^\[(ti|ar|al|by|re|ve|length|la):/i.test(content)) continue;
      for (const item of stamps) {
        const start = timeValue(item[1]);
        if (start === null) continue;
        const tokens = [];
        const tokenPattern = /<(\d{1,3}:\d{2}(?:\.\d{1,3})?)>([^<]*)/g;
        let token;
        while ((token = tokenPattern.exec(content)) !== null) {
          const at = timeValue(token[1]);
          const word = token[2];
          if (at !== null && word.length) tokens.push({at: at + currentOffset, text: word});
        }
        lines.push({at: start + currentOffset, text: content.replace(/<\d{1,3}:\d{2}(?:\.\d{1,3})?>/g,""), tokens});
      }
    }
    lines.sort((a,b) => a.at-b.at);
    return {lines, offset: currentOffset};
  }
  function renderLyrics() {
    lyricsBox.replaceChildren();
    if (!lyricLines.length) {
      const p=document.createElement("p"); p.className="lyrics-placeholder"; p.textContent="Lyrics aren't available for this track."; lyricsBox.append(p); return;
    }
    lyricLines.forEach((line,index) => {
      const p=document.createElement("div"); p.className="lyric-line"; p.dataset.index=index;
      if (line.tokens.length) {
        line.tokens.forEach((token,wordIndex) => {
          const button=document.createElement("button"); button.type="button"; button.className="lyric-word"; button.textContent=token.text;
          button.dataset.word=wordIndex; button.setAttribute("aria-label","Seek to "+token.text.trim()); p.append(button);
        });
      } else {
        const button=document.createElement("button"); button.type="button"; button.className="lyric-line-jump"; button.textContent=line.text; button.setAttribute("aria-label","Seek to lyric line"); p.append(button);
      }
      lyricsBox.append(p);
    });
  }
  function syncLyrics() {
    if (!lyricLines.length) return;
    const now=audio.currentTime;
    let low=0,high=lyricLines.length-1,found=-1;
    while(low<=high){const mid=(low+high)>>1;if(lyricLines[mid].at<=now){found=mid;low=mid+1;}else high=mid-1;}
    if(found!==activeLine){
      activeLine=found;
      lyricsBox.querySelectorAll(".lyric-line").forEach((node,i)=>node.classList.toggle("active",i===activeLine));
      if(found>=0){const node=lyricsBox.querySelector('[data-index="'+found+'"]');node?.scrollIntoView({block:"center",behavior:matchMedia("(prefers-reduced-motion: reduce)").matches?"auto":"smooth"});}
    }
    if(found>=0){
      const line=lyricLines[found], next=lyricLines[found+1]?.at ?? Infinity;
      if(line.tokens.length){
        let word=-1;
        for(let i=0;i<line.tokens.length;i++){if(line.tokens[i].at<=now && (line.tokens[i+1]?.at ?? next)>now) word=i;}
        const node=lyricsBox.querySelector('[data-index="'+found+'"]');
        node?.querySelectorAll(".lyric-word").forEach((span,i)=>span.classList.toggle("active",i===word));
      }
    }
  }
  lyricsBox.addEventListener("click",event=>{\n    const word=event.target.closest(".lyric-word");\n    const lineNode=event.target.closest(".lyric-line");\n    if(!lineNode)return;\n    const line=lyricLines[Number(lineNode.dataset.index)];\n    if(!line)return;\n    const wordIndex=word?Number(word.dataset.word):-1;\n    audio.currentTime=wordIndex>=0&&line.tokens[wordIndex]?line.tokens[wordIndex].at:line.at;\n    if(audio.paused)audio.play().catch(()=>{});\n    syncLyrics();\n  });\n  function showError(message){error.hidden=false;error.textContent=message;}
  function updatePlay(){play.textContent=audio.paused?"▶":"Ⅱ";play.setAttribute("aria-label",audio.paused?"Play":"Pause");}
  play.addEventListener("click",()=>audio.paused?audio.play().catch(()=>showError("Playback couldn't start. Please try again.")):audio.pause());
  audio.addEventListener("play",updatePlay);audio.addEventListener("pause",updatePlay);audio.addEventListener("ended",updatePlay);
  audio.addEventListener("loadedmetadata",()=>{$("#duration").textContent=stamp(audio.duration);seek.disabled=false;});
  audio.addEventListener("timeupdate",()=>{$("#current-time").textContent=stamp(audio.currentTime);if(Number.isFinite(audio.duration)&&audio.duration>0)seek.value=Math.round(audio.currentTime/audio.duration*1000);syncLyrics();});
  audio.addEventListener("error",()=>showError("The audio couldn't be loaded. The media link may have expired; return to the archive and reopen this track."));
  seek.addEventListener("input",()=>{if(Number.isFinite(audio.duration))audio.currentTime=Number(seek.value)/1000*audio.duration;syncLyrics();});
  volume.addEventListener("input",()=>audio.volume=Number(volume.value));
  speed.addEventListener("change",()=>audio.playbackRate=Number(speed.value));

  fetch("/api/songs/"+encodeURIComponent(id)).then(response=>{if(!response.ok)throw new Error("This track is unavailable.");return response.json();}).then(async song=>{
    title.textContent=song.title;artist.textContent=song.artist||"";desc.textContent=song.description||"";
    if(song.cover_url){const img=document.createElement("img");img.src=song.cover_url;img.alt="";art.replaceChildren(img);}
    audio.src=song.audio_url;play.disabled=false;audio.load();
    if(song.lyrics_url){
      try{const response=await fetch(song.lyrics_url);if(!response.ok)throw new Error();const parsed=parseLrc(await response.text());lyricLines=parsed.lines;renderLyrics();lyricsState.textContent=lyricLines.some(line=>line.tokens.length)?"WORD-SYNCED LYRICS":"LINE-SYNCED LYRICS";}
      catch{lyricsState.textContent="LYRICS UNAVAILABLE";const p=document.createElement("p");p.className="lyrics-placeholder";p.textContent="Lyrics couldn't be loaded.";lyricsBox.replaceChildren(p);}
    }else{lyricsState.textContent="NO LYRICS FILE";renderLyrics();}
  }).catch(e=>{showError(e.message||"Could not load this track.");title.textContent="Track unavailable";lyricsState.textContent="UNAVAILABLE";});
})();