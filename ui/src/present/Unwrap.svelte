<script>
  // The present stands wrapped in the evening forest. A click opens it: the ribbon goes, the lid flies, the lantern
  // rises out of the box and sings. From then on it plays the songs, and can be wrapped up again for the next time.
  import mascot from "../art/mascot.png";
  import Gift from "../lib/Gift.svelte";
  import { heart, lantern } from "../lib/lanternArt.js";
  import { duration, plural, tint } from "../lib/format.js";
  import { card } from "./card.js";

  const { songs } = card;
  const calm = matchMedia("(prefers-reduced-motion: reduce)").matches;
  const wait = (ms) => new Promise((done) => setTimeout(done, calm ? 0 : ms));

  let phase = $state("wrapped");   // "wrapped", "opening", "open"
  let tied = $state(1);
  let bowed = $state(true);
  let closed = $state(true);
  let up = $state(false);          // the lantern has left the box
  let at = $state(0);
  let playing = $state(false);
  let time = $state(0);
  let problem = $state("");
  let over = $state(false);        // the last song has ended
  let sound = $state();
  let box = $state();
  let air = $state();
  let rows = $state();

  const song = $derived(songs[at]);
  const picture = $derived(card.art[playing || time ? song.art : -1] || card.cover);
  const total = songs.reduce((sum, one) => sum + one.seconds, 0);
  const long = (seconds) => { const m = Math.round(seconds / 60); return m < 60 ? `${m} min` : `${Math.floor(m / 60)} h ${m % 60} min`; };
  const words = card.to ? `For ${card.to}` : "For you";
  const address = (file) => file.split("/").map(encodeURIComponent).join("/");

  async function open() {
    if (phase !== "wrapped") return;
    phase = "opening";
    // Asked for right in the click: later the browser would not allow sound any more.
    sound.volume = 0;
    load(0);
    await wait(620);
    bowed = false;
    tied = 0;
    await wait(560);
    fling();
    closed = false;
    sparks();
    await wait(260);
    up = true;
    fade();
    await wait(1500);
    phase = "open";
  }

  async function wrapUp() {
    sound.pause();
    phase = "opening";
    up = false;
    await wait(1100);
    thrown?.remove();
    closed = true;
    await wait(420);
    tied = 1;
    await wait(620);
    bowed = true;
    time = 0;
    over = false;
    at = 0;
    await wait(300);
    phase = "wrapped";
  }

  /** The lid does not simply go: it tumbles off to the side, and leans against the box from then on. */
  let thrown;
  function fling() {
    const lid = box?.querySelector(".lid");
    if (!lid || calm) return;
    thrown = lid.cloneNode();
    thrown.style.cssText = "opacity:1;transition:none;transform:translate(-173px, 48px) rotate(-78deg)";
    lid.after(thrown);
    thrown.animate([
      { transform: "none" },
      { transform: "translate(-50px, -190px) rotate(-34deg)", offset: 0.4, easing: "ease-in" },
      { transform: "translate(-190px, 48px) rotate(-96deg)", offset: 0.82, easing: "ease-out" },
      { transform: "translate(-178px, 44px) rotate(-74deg)", offset: 0.92 },
      { transform: "translate(-173px, 48px) rotate(-78deg)" },
    ], { duration: 1150, easing: "ease-out" });
  }

  function sparks() {
    if (calm || !air) return;
    for (let i = 0; i < 34; i++) {
      const spark = document.createElement("i");
      const angle = Math.PI * (0.12 + 0.76 * Math.random());
      const far = 130 + Math.random() * 330;
      const x = Math.cos(angle) * far;
      const y = -Math.sin(angle) * far;
      air.append(spark);
      spark.animate([
        { transform: "translate(0, 0) scale(.4)", opacity: 0 },
        { transform: `translate(${x * 0.7}px, ${y}px)`, opacity: 1, offset: 0.35 },
        { transform: `translate(${x}px, ${y * 0.72}px)`, opacity: 1, offset: 0.7 },
        { transform: `translate(${x * 1.1}px, ${y * 0.8 - 30}px)`, opacity: 0 },
      ], { duration: 1900 + Math.random() * 1500, delay: Math.random() * 260, easing: "ease-out", fill: "backwards" }).finished.then(() => spark.remove(), () => {});
    }
  }

  // Notes rise from the lantern while it plays, one every few seconds.
  const NOTES = [["..XX.", "..X.X", "..X..", "..X..", "XXX..", "XXX.."], [".XXXX", ".X..X", ".X..X", ".X..X", "XX.XX", "XX.XX"]];
  const COLOURS = ["#f4ffb0", "#ffd98a", "#ff8fc0", "#9fd8ff"];
  let sung = 0;
  $effect(() => {
    if (!playing || calm || !up) return;
    const timer = setInterval(() => {
      const lamp = document.querySelector(".lamp");
      if (!lamp || document.hidden) return;
      const note = document.createElement("canvas");
      [note.width, note.height] = [5, 6];
      const pen = note.getContext("2d");
      pen.fillStyle = COLOURS[sung % 4];
      NOTES[sung % 2].forEach((row, y) => [...row].forEach((dot, x) => dot === "X" && pen.fillRect(x, y, 1, 1)));
      note.style.cssText = `position:absolute;left:${20 + (sung * 53) % 140}px;top:110px;width:25px;height:30px;image-rendering:pixelated;z-index:3`;
      const side = sung++ % 2 ? 1 : -1;
      lamp.append(note);
      note.animate([{ transform: "scale(.6)", opacity: 0 }, { transform: `translate(${side * 14}px, -50px) rotate(${side * 12}deg)`, opacity: 1, offset: 0.25 },
        { transform: `translate(${side * -10}px, -110px) rotate(${side * -10}deg)`, opacity: 1, offset: 0.65 }, { transform: `translate(${side * 20}px, -170px)`, opacity: 0 }],
      { duration: 2600, easing: "ease-out" }).finished.then(() => note.remove(), () => {});
    }, 1500);
    return () => clearInterval(timer);
  });

  // ---- the songs

  function load(number) {
    at = number;
    time = 0;
    over = false;
    problem = "";
    sound.src = address(songs[number].file);
    sound.play().catch((error) => error.name !== "AbortError" && failed());
    rows?.children[number]?.scrollIntoView({ block: "nearest", behavior: calm ? "auto" : "smooth" });
    if (navigator.mediaSession && window.MediaMetadata) {
      navigator.mediaSession.metadata = new MediaMetadata({ title: songs[number].title, artist: songs[number].artist, album: card.title });
      navigator.mediaSession.setActionHandler("nexttrack", () => step(1));
      navigator.mediaSession.setActionHandler("previoustrack", () => step(-1));
    }
  }
  function fade() {
    const start = performance.now();
    const more = setInterval(() => {
      sound.volume = Math.min(1, (performance.now() - start) / 2200);
      if (sound.volume >= 1) clearInterval(more);
    }, 60);
  }
  function failed() {
    problem = "This song won't play. The folder “Songs” has to lie beside this page: if you got a .zip, unpack all of it first. The songs in the folder also play in any music player.";
  }
  function step(by) {
    if (at + by >= 0 && at + by < songs.length) load(at + by);
  }
  function toggle() {
    if (over || !sound.src) return load(over ? 0 : at);
    if (sound.paused) sound.play().catch(failed); else sound.pause();
  }
  function ended() {
    if (at + 1 < songs.length) return step(1);
    over = true;
  }
  function seek(event) {
    const { left, width } = event.currentTarget.getBoundingClientRect();
    if (Number.isFinite(sound.duration)) sound.currentTime = Math.max(0, Math.min(1, (event.clientX - left) / width)) * sound.duration;
  }
  function keys(event) {
    if (event.target.closest?.("button, a") || phase === "opening") return;
    if (event.key === " " || event.key === "Enter") {
      event.preventDefault();
      if (phase === "wrapped") open(); else toggle();
    }
  }
</script>

<svelte:window onkeydown={keys} />
<audio bind:this={sound} preload="auto" onplay={() => (playing = true)} onpause={() => (playing = false)} onended={ended}
  ontimeupdate={() => (time = sound.currentTime)} onerror={() => sound.getAttribute("src") && failed()}></audio>

<main class={phase} class:up>
  <div class="forest" aria-hidden="true"><i></i></div>

  <div class="stage">
    <div class="lamp" class:sings={playing} style:--lit={up ? (playing || !over ? 1 : 0.35) : 0}>
      <i class="string"></i><i class="glow"></i>
      <img class="art" src={lantern(false)} alt="" draggable="false">
      <span class="pic" style:background={tint(card.title)}>{#if picture}<img src={picture} alt="" draggable="false">{:else if card.liked}<img src={heart()} alt="" draggable="false">{/if}</span>
    </div>
    <div class="air" bind:this={air} aria-hidden="true"></div>
    <button class="box" bind:this={box} disabled={phase !== "wrapped"} onclick={open} aria-label="Open the present">
      <Gift paper={card.paper} {closed} {tied} done={bowed} words={bowed ? words : ""} />
    </button>
    <img class="me" class:dances={playing} src={mascot} alt="" draggable="false">
  </div>

  {#if phase === "wrapped"}
    <div class="hint"><h1>{card.to ? `A present for ${card.to}` : "A present for you"}</h1>
      <p>{card.from ? `From ${card.from}. ` : ""}Click it to open it. It makes music.</p></div>
  {/if}

  {#if phase === "open"}
    <section class="what">
      <h1>{card.title}</h1>
      <p class="meta">{words}{card.from ? `, from ${card.from}` : ""}. {plural(songs.length, "song")}{total ? `, ${long(total)}` : ""}.</p>
      {#if card.message}<p class="letter">{card.message}</p>{/if}

      <div class="player">
        <button class="key" aria-label="The song before" disabled={!at} onclick={() => step(-1)}><svg viewBox="0 0 9 9"><path d="M0 0h2v9H0zM8 0h1v9H8V8H7V7H6V6H4V5H3V4h1V3h2V2h1V1h1z"/></svg></button>
        <button class="key main" aria-label={playing ? "Pause" : "Play"} onclick={toggle}>
          <svg viewBox="0 0 9 9">{#if playing}<path d="M1 0h2v9H1zM6 0h2v9H6z"/>{:else}<path d="M1 0h2v1h2v1h2v1h1v1h1v1H8v1H7v1H5v1H3v1H1z"/>{/if}</svg></button>
        <button class="key" aria-label="The next song" disabled={at + 1 >= songs.length} onclick={() => step(1)}><svg viewBox="0 0 9 9"><path d="M7 0h2v9H7zM0 0h1v1h1v1h1v1h2v1h1v1H5v1H3v1H2v1H1v1H0z"/></svg></button>
        <div class="now"><b>{over ? "That was all of it." : song.title}</b><small>{over ? "Play it again, or pick a song." : song.artist}</small></div>
        <small class="clock">{duration(time) || "0:00"}{song.seconds ? ` / ${duration(song.seconds)}` : ""}</small>
        <div class="way" role="presentation" onclick={seek}><i style:width="{song.seconds ? Math.min(100, time / song.seconds * 100) : 0}%"></i></div>
      </div>
      {#if problem}<p class="problem" role="alert">{problem}</p>{/if}

      <ol bind:this={rows}>
        {#each songs as one, i (i)}
          <li><button class:on={i === at} onclick={() => (i === at && !over ? toggle() : load(i))}>
            <span class="n">{i + 1}</span><span class="t"><b>{one.title}</b><small>{one.artist}</small></span><small>{duration(one.seconds)}</small>
          </button></li>
        {/each}
      </ol>
      <p class="more">The songs are yours to keep. They lie in the folder “Songs” beside this page, for your phone or any player.<br>
        <a href="Song%20list.html" target="_blank">Print the song list</a><button class="link" onclick={wrapUp}>Wrap it up again</button></p>
    </section>
  {/if}
</main>

<style>
  main { position: relative; height: 100%; min-height: 560px; overflow: hidden; background: #0b1140; --night: #c9cdf0; isolation: isolate; }
  .forest { position: absolute; inset: 0; z-index: -1; background: var(--canopy) url("../art/forest.png") repeat-x center bottom / 1920px 2160px; image-rendering: pixelated; }
  .forest i { position: absolute; inset: 0; background: linear-gradient(to bottom, var(--evening), var(--evening-low)); }

  /* What happens happens in this strip. It stands in the middle, and makes room for the songs at the end. */
  .stage { position: absolute; left: 50%; top: 0; bottom: 0; width: 330px; margin-left: -165px; transition: transform 900ms cubic-bezier(.5, 0, .3, 1); }
  .open .stage { transform: translateX(-250px); }
  .box { position: absolute; left: 33px; bottom: 27px; border: 0; padding: 0; background: none; cursor: pointer; display: block; transform-origin: 50% 100%; }
  .box[disabled] { cursor: default; }
  .box::before { content: ""; position: absolute; z-index: 1; left: 18px; right: 18px; top: 6px; height: 38px; opacity: 0; transition: opacity 500ms; background: radial-gradient(60% 130% at 50% 100%, #ffe9ae, rgba(240, 178, 84, .55) 55%, rgba(240, 178, 84, 0)); pointer-events: none; }
  .up .box::before { opacity: 1; }
  .wrapped .box { animation: here 700ms var(--spring); }
  .wrapped .box:hover { animation: curious 700ms ease-in-out; }
  .opening:not(.up) .box { animation: shake 600ms ease-in-out; }
  .box:focus-visible { outline-offset: 12px; }
  @keyframes here { from { transform: translateY(-60px) scale(.9, 1.1); } 60% { transform: scale(1.05, .93); } }
  @keyframes curious { 25% { transform: rotate(-2.4deg) scale(1.02, .98); } 55% { transform: rotate(2.4deg) translateY(-6px); } 80% { transform: scale(1.03, .97); } }
  @keyframes shake { 15%, 55% { transform: rotate(-3deg); } 35%, 75% { transform: rotate(3deg) translateY(-7px); } 90% { transform: scale(1.06, .9); } }

  .lamp { position: absolute; left: 63px; top: clamp(70px, 16vh, 170px); width: 204px; height: 264px; z-index: 2; transform-origin: 50% 0; }
  .lamp { --drop: calc(100vh - clamp(70px, 16vh, 170px) - 238px); transform: translateY(var(--drop)) scale(.72); visibility: hidden; transition: transform 1500ms cubic-bezier(.35, 0, .2, 1.08), visibility 0s 1500ms; }
  .up .lamp { transform: none; visibility: visible; transition: transform 1700ms cubic-bezier(.35, 0, .2, 1.08), visibility 0s; }
  .up.opening .lamp { z-index: 2; }
  .string { position: absolute; left: 100px; bottom: 258px; width: 4px; height: 200vh; background: #6b4a34; }
  .art { position: absolute; inset: 0; width: 204px; height: 264px; }
  .pic { position: absolute; left: 24px; top: 66px; width: 156px; height: 156px; overflow: hidden; filter: brightness(calc(.62 + .42 * var(--lit))); transition: filter 700ms; }
  .pic img { width: 100%; height: 100%; object-fit: cover; display: block; }
  .glow { position: absolute; left: 50%; top: 56%; width: 620px; height: 620px; margin: -310px; border-radius: 50%; pointer-events: none; opacity: var(--lit); transition: opacity 900ms;
    background: radial-gradient(closest-side, rgba(255, 217, 138, .95), rgba(240, 178, 84, .42) 48%, rgba(232, 169, 74, 0)); }
  .air { position: absolute; left: 165px; bottom: 190px; z-index: 6; pointer-events: none; }
  .air :global(i) { position: absolute; width: 7px; height: 7px; background: #f4ffb0; box-shadow: 0 0 12px 6px rgba(214, 255, 122, .6); }
  .me { position: absolute; right: -40px; bottom: 24px; width: 48px; height: 48px; image-rendering: pixelated; transform-origin: 50% 100%; }
  .opening.up .me { animation: hop 640ms 2; }
  .dances { animation: sway 1.1s steps(2, jump-none) infinite alternate; }
  @keyframes hop { 20% { transform: scale(1.15, .8); } 50% { transform: translateY(-20px) scale(.92, 1.1); } 78% { transform: scale(1.1, .86); } }
  @keyframes sway { from { transform: rotate(-5deg); } to { transform: rotate(5deg); } }

  .hint { position: absolute; left: 0; right: 0; top: clamp(40px, 17vh, 190px); text-align: center; padding: 0 24px; animation: fade 700ms; text-shadow: 0 3px 0 #0a0c26; }
  h1 { font: 400 clamp(40px, 6vw, 64px)/1.02 var(--font-display); overflow-wrap: anywhere; }
  .hint p { font-size: 18px; color: var(--night); margin-top: 8px; }
  @keyframes fade { from { opacity: 0; } }

  .what { position: absolute; left: calc(50% - 40px); right: 0; top: 0; bottom: 0; max-width: 540px; padding: clamp(36px, 8vh, 90px) 28px 96px 0; display: flex; flex-direction: column; animation: come 600ms ease-out; text-shadow: 0 2px 0 rgba(10, 12, 38, .7); }
  @keyframes come { from { opacity: 0; transform: translateX(24px); } }
  .what h1 { font-size: 48px; }
  .meta, small, .more { color: var(--night); }
  .letter { flex: none; max-height: 30vh; overflow-y: auto; margin-top: 16px; padding: 14px 20px 16px; background: #fff3dc; color: #33152a; text-shadow: none; font-weight: 600; font-size: 17px; line-height: 1.45; white-space: pre-wrap; overflow-wrap: anywhere;
    user-select: text; box-shadow: 0 5px 0 #0a0c26; clip-path: polygon(0 6px, 6px 6px, 6px 0, calc(100% - 6px) 0, calc(100% - 6px) 6px, 100% 6px, 100% 100%, 0 100%); align-self: flex-start; }
  .player { flex: none; display: grid; grid-template-columns: auto auto auto minmax(0, 1fr) auto; gap: 8px; align-items: center; margin: 18px 0 10px; }
  .player .key { padding: 10px 11px 9px; background: #2b3278; box-shadow: 0 4px 0 #0a0c26; color: var(--ink); }
  .player .main { background: var(--accent); color: var(--accent-ink); padding: 13px 15px 12px; }
  .player svg { width: 18px; height: 18px; display: block; fill: currentColor; shape-rendering: crispEdges; }
  .now, .t { min-width: 0; display: grid; line-height: 1.25; }
  .now { padding-left: 8px; }
  .now b, .now small, .t b, .t small { white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  .now b { font-weight: 800; font-size: 17px; }
  small { font-size: 14px; }
  .clock { font-variant-numeric: tabular-nums; }
  .way { grid-column: 1 / -1; padding: 7px 0; cursor: pointer; background: linear-gradient(#0a0c26, #0a0c26) 0 50% / 100% 6px no-repeat; }
  .way i { display: block; height: 6px; background: #ffd98a; }
  ol { list-style: none; margin: 0; padding: 0; overflow-y: auto; min-height: 90px; flex: 0 1 auto; }
  ol::-webkit-scrollbar-thumb { background: rgba(201, 205, 240, .3); border: 3px solid transparent; background-clip: padding-box; }
  li button { width: 100%; border: 0; background: none; cursor: pointer; text-align: left; display: grid; grid-template-columns: 30px minmax(0, 1fr) auto; gap: 10px; align-items: center; padding: 6px 10px 6px 4px; border-radius: 7px; text-shadow: inherit; }
  li button:hover { background: rgba(201, 205, 240, .13); }
  .n { font: 400 22px/1 var(--font-display); color: var(--night); text-align: right; }
  .t b { font-weight: 700; font-size: 16px; }
  .on b, .on .n { color: #ffd98a; }
  .more { flex: none; font-size: 14px; margin-top: 14px; }
  a, .link { border: 0; background: none; padding: 0; margin-right: 20px; cursor: pointer; font: 700 14px/2 var(--font-body); color: var(--sky); text-decoration: none; }
  a:hover, .link:hover { text-decoration: underline; }
  .problem { flex: none; margin-bottom: 8px; }

  /* A narrow window or a phone: first the lantern, then the songs. */
  @media (max-width: 860px) {
    .open { overflow-y: auto; }
    .open .stage { position: relative; transform: none; height: 400px; }
    .open .box, .open .me { display: none; }
    .open .lamp { top: 70px; }
    .what { position: relative; left: 0; bottom: auto; margin: 0 auto; padding: 0 20px 60px; }
    ol { overflow: visible; }
    .forest { position: fixed; }
  }
  @media (max-height: 700px) { .what { padding-top: 30px; padding-bottom: 60px; } .what h1 { font-size: 40px; } }
</style>
