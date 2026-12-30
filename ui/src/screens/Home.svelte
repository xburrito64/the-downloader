<script>
  import { api } from "../lib/api.js";
  import { addJob, app, attempt, notify } from "../lib/state.svelte.js";
  import { duration, plural } from "../lib/format.js";
  import Cover from "../lib/Cover.svelte";
  import VirtualGrid from "../lib/VirtualGrid.svelte";
  import { KINDS, isList, packed } from "../lib/songlist.js";

  let link = $state("");
  let reading = $state(false);
  let adding = $state(false);
  let problem = $state("");
  let found = $state.raw(null);      // what the link contains
  let picked = $state({});           // item number -> true
  let dealt = $state(false);         // cards slide in once after a link is read
  let dealing = $state(false);       // true only while they slide in, so later touches answer at once
  let gulp = $state(false);
  let slot = $state();
  let over = $state(false);          // a file is held over the page

  // Anything that is no address is looked for by name. The engine decides; this is only what the button says.
  const address = $derived(/^([a-z][a-z0-9+.-]*:\/\/|www\.|spotify:)|^[a-z0-9-]+(\.[a-z0-9-]+)+\//i.test(link.trim()));

  let mode = $state(app.settings.mode);
  let audioFormat = $state(app.settings.audio_format);
  let videoQuality = $state(app.settings.video_quality);

  const pickedCount = $derived(found ? found.items.reduce((n, item) => n + (picked[item.index] ? 1 : 0), 0) : 0);
  const searched = $derived(found?.kind === "search");
  const canVideo = $derived(found?.provider === "youtube");
  // What the playlist holds that needs no download or cannot have one, said once above the cards.
  const count = (state) => found.items.reduce((n, item) => n + (item.already === state ? 1 : 0), 0);
  const have = $derived(found ? count("downloaded") : 0);
  const copies = $derived(found ? count("elsewhere") : 0);
  const onPhone = $derived(found ? count("on phone") : 0);
  const fresh = $derived(found ? count("") : 0);
  const leftOut = $derived(found?.left_out ?? []);
  let showLeftOut = $state(false);
  const reasons = $derived.by(() => {
    const kinds = new Map();
    for (const { title, why } of leftOut) {
      if (!kinds.has(why)) kinds.set(why, { why, count: 0, titles: [] });
      const kind = kinds.get(why);
      kind.count++;
      if (title) kind.titles.push(title);
    }
    return [...kinds.values()];
  });
  const because = {
    "podcast episode": ["podcast episode", "podcast episodes", "only songs can be matched"],
    "own file": ["file of your own", "files of your own", "they are on your PC already, not on Spotify"],
    "no longer on Spotify": ["song Spotify no longer has", "songs Spotify no longer has", "Spotify doesn't say which"],
    "deleted video": ["deleted video", "deleted videos", "YouTube doesn't say which"],
    "only a link": ["link", "links", ""],
    "no title": ["line without a title", "lines without a title", ""],
    "private video": ["private video", "private videos", "YouTube doesn't say which"],
  };
  const labels = { downloaded: "Have it", elsewhere: "Copy", "on phone": "On phone", "in queue": "In queue" };
  function explain(item) {
    if (found.kind === "search" && !item.already) return `${item.title}, ${item.artist}${item.album ? `, from ${item.album}` : ""}`;
    switch (item.already) {
      case "downloaded": return item.where ? `You have it in ${item.where}.` : "You have it.";
      case "elsewhere": return `You have it in ${item.where}. It is copied from there, not downloaded.`;
      case "on phone": return "It is on your phone, but not on this PC. Pick it to download it here too.";
      default: return null;
    }
  }

  const kindLabel = $derived(!found ? "" : found.provider === "list" ? "Song list" : found.kind === "search" ? "Search" : `${found.provider === "spotify" ? "Spotify" : "YouTube"} ${found.kind}`);

  /** ask: how to get at what is to be shown. Without it, the link or the words in the field are read. */
  async function read(ask = null) {
    const text = link.trim();
    if ((!text && !ask) || reading) return;
    reading = true;
    problem = "";
    gulp = true;
    setTimeout(() => (gulp = false), 140);
    try {
      const result = await (ask ? ask() : api.resolve(text));
      if (result.kind === "search" && !result.count) throw new Error(`YouTube Music knows no song for “${text}”. Try the title together with the artist.`);
      const next = {};
      // Things that are already here start unpicked, so pressing Download never fetches them twice by accident.
      // A song from another playlist's folder is picked: it only gets copied, so this folder is complete too.
      for (const item of result.items) next[item.index] = result.kind !== "search" && (!item.already || item.already === "elsewhere");   // of a search, most are not meant
      showLeftOut = false;
      picked = next;
      found = result;
      if (result.provider !== "youtube") mode = "audio";
      dealt = false;
      dealing = true;
      // A timer, not an animation frame: frames stop while the window is minimised, and the cards must still appear.
      setTimeout(() => (dealt = true), 40);
      setTimeout(() => (dealing = false), 1000);
    } catch (error) {
      found = null;
      problem = error.message;
    }
    reading = false;
  }

  function pasted(event) {
    const text = event.clipboardData?.getData("text") ?? "";
    if (isList(text)) {   // several lines: a list of songs. The field would run them together.
      event.preventDefault();
      link = "";
      read(() => api.listRead({ name: "Pasted songs", text }));
      return;
    }
    // A pasted link is read right away; words and typing wait for Enter or the button.
    setTimeout(() => address && read(), 0);
  }

  async function openList(file) {
    if (!file) return;
    link = "";
    await read(async () => api.listRead(await packed(file)));
  }
  const holdsFile = (event) => [...(event.dataTransfer?.types ?? [])].includes("Files");
  function dropped(event) {
    if (!holdsFile(event)) return;
    event.preventDefault();
    over = false;
    openList(event.dataTransfer.files[0]);
  }

  function setAll(value) {
    const next = {};
    for (const item of found.items) next[item.index] = value;
    picked = next;
  }

  async function download() {
    if (!found || !pickedCount || adding) return;
    adding = true;
    const chosen = found.items.filter((item) => picked[item.index]);
    const result = await attempt(() => api.enqueue({
      resolve_id: found.resolve_id,
      indexes: chosen.map((item) => item.index),
      mode: canVideo ? mode : "audio",
      audio_format: audioFormat,
      video_quality: videoQuality,
      // Picking something that was downloaded before means "get it again".
      force: chosen.filter((item) => item.already === "downloaded").map((item) => item.index),
    }));
    adding = false;
    if (!result) return;
    for (const job of result.jobs) if (job.result === "queued") addJob(job);
    app.settings.mode = canVideo ? mode : app.settings.mode;
    app.settings.audio_format = audioFormat;
    app.settings.video_quality = videoQuality;
    const skipped = result.skipped ? ` ${plural(result.skipped, "item")} skipped (already in the queue).` : "";
    const copied = result.copied ? ` ${result.copied === 1 ? "1 of them is" : `${result.copied} of them are`} copied from your other folders.` : "";
    notify(`${plural(result.queued, "song")} added to the queue.${copied}${skipped}`, result.queued ? "good" : "info");
    if (result.queued) {
      const again = searched;
      found = null;
      link = "";
      if (again) slot?.focus();   // most likely the next song is looked for
      else app.screen = "queue";
    }
  }

  // Cards lean toward the pointer. Done with CSS variables on the one card, so nothing else redraws.
  function tilt(event) {
    const card = event.currentTarget;
    const box = card.getBoundingClientRect();
    const x = (event.clientX - box.left) / box.width - 0.5;
    const y = (event.clientY - box.top) / box.height - 0.5;
    card.classList.add("tilting");
    card.style.setProperty("--ry", `${x * 14}deg`);
    card.style.setProperty("--rx", `${-y * 14}deg`);
    card.style.setProperty("--lift", "-6px");
  }
  function settle(event) {
    const card = event.currentTarget;
    card.classList.remove("tilting");
    card.style.setProperty("--ry", "0deg");
    card.style.setProperty("--rx", "0deg");
    card.style.setProperty("--lift", "0px");
  }
</script>

<svelte:window ondragover={(event) => { if (holdsFile(event)) { event.preventDefault(); over = true; } }}
  ondragleave={(event) => { if (!event.relatedTarget) over = false; }} ondrop={dropped} />

<div class="screen" class:open={!found}>
  <div class="slot" class:gulp>
    <input class="well" aria-label="Link or song" placeholder="Paste a link, or type a song" spellcheck="false" autocomplete="off"
      bind:this={slot} bind:value={link} onpaste={pasted} onkeydown={(event) => event.key === "Enter" && read()}>
    <button class="big" onclick={() => read()} disabled={reading || !link.trim()}>{reading ? (address || !link.trim() ? "Reading" : "Searching") : address || !link.trim() ? "Read link" : "Search"}</button>
    <label class="list" class:busy={reading} title="Open a song list (.csv, .txt or .m3u)">
      <svg viewBox="0 0 16 18" width="32" height="36" shape-rendering="crispEdges" aria-hidden="true"><path fill="var(--edge)" d="M1 0h10v1h1v1h1v1h1v1h1v13h-1v1H1v-1H0V1h1z"/><path fill="var(--ink)" d="M1 1h9v4h4v12H1z"/><path fill="var(--ink-soft)" d="M11 2h1v1h1v1h-2z"/><path fill="var(--accent)" d="M3 7h1v1H3zM3 10h1v1H3zM3 13h1v1H3z"/><path fill="var(--edge)" d="M5 7h7v1H5zM5 10h5v1H5zM5 13h6v1H5z"/></svg>
      <span>Open a<br>song list</span>
      <input type="file" accept={KINDS} disabled={reading} onchange={(event) => { openList(event.currentTarget.files[0]); event.currentTarget.value = ""; }}>
    </label>
  </div>

  {#if problem}
    <p class="problem" role="alert">{problem}</p>
  {/if}

  {#if found}
    <div class="found">
      <span class="chip">{kindLabel}</span>
      <h3 title={found.title}>{found.title}</h3>
      <span class="sub">{searched ? (pickedCount ? `${pickedCount} picked` : "Pick the ones you mean") : `${pickedCount} of ${found.count} picked`}</span>
      {#if found.count > 1 && found.kind !== "search"}
        <button class="key" onclick={() => setAll(true)} disabled={pickedCount === found.count}>Pick all</button>
        <button class="key" onclick={() => setAll(false)} disabled={!pickedCount}>Pick none</button>
      {/if}
    </div>

    {#if have || copies || onPhone || leftOut.length || (found.home && found.home !== found.title)}
      <div class="facts">
        {#if have || copies || onPhone}
          <span><b>{fresh}</b> new</span>
          {#if have}<span><b>{have}</b> you have</span>{/if}
          {#if copies}<span title="You have them in another playlist's folder. They are copied, not downloaded."><b>{copies}</b> to copy</span>{/if}
          {#if onPhone}<span title="Not on this PC, so they are not picked."><b>{onPhone}</b> only on your phone</span>{/if}
        {/if}
        {#if found.home}<span class="home" title="This playlist's folder in your music folder">Lives in <em>{found.home}</em></span>{/if}
        {#if leftOut.length}
          <button class="out" aria-expanded={showLeftOut} onclick={() => (showLeftOut = !showLeftOut)}>{leftOut.length} left out</button>
        {/if}
      </div>
      {#if showLeftOut}
        <ul class="why">
          {#each reasons as { why, count, titles } (why)}
            {@const [one, many, note] = because[why] ?? [why, why, ""]}
            <li><b>{count} {count === 1 ? one : many}</b>{#if titles.length}: {titles.join(", ")}{:else if note}{` (${note})`}{/if}</li>
          {/each}
        </ul>
      {/if}
    {/if}

    <div class="hand" class:dealt class:dealing>
      <VirtualGrid items={found.items} itemWidth={canVideo ? 216 : 140} itemHeight={canVideo ? 206 : searched ? 236 : 218} gap={16} keyOf={(item) => item.index}>
        {#snippet cell(item)}
          <button class="card" title={explain(item)} class:wide={canVideo} class:hit={searched} class:off={!picked[item.index]} aria-pressed={Boolean(picked[item.index])}
            style:--delay="{Math.min(item.index, 12) * 35}ms"
            onclick={() => (picked[item.index] = !picked[item.index])} onpointermove={tilt} onpointerleave={settle}>
            <Cover url={item.cover_url} label={item.title} wide={canVideo} />
            <h4 title={item.title}>{item.title}</h4>
            <p>{item.artist || " "}</p>
            <span class="foot">
              <span>{labels[item.already] ?? duration(item.duration_seconds)}</span>
              <i class="tick"></i>
            </span>
          </button>
        {/snippet}
      </VirtualGrid>
    </div>

    <div class="choices">
      {#if canVideo}
        <div class="seg" role="group" aria-label="What to save">
          <button aria-pressed={mode === "audio"} onclick={() => (mode = "audio")}>Audio</button>
          <button aria-pressed={mode === "video"} onclick={() => (mode = "video")}>Video</button>
        </div>
      {/if}
      {#if mode === "audio" || !canVideo}
        <div class="seg" role="group" aria-label="Audio format">
          <button aria-pressed={audioFormat === "original"} onclick={() => (audioFormat = "original")}>Original quality</button>
          <button aria-pressed={audioFormat === "mp3"} onclick={() => (audioFormat = "mp3")}>mp3</button>
        </div>
      {:else}
        <div class="seg" role="group" aria-label="Video quality">
          <button aria-pressed={videoQuality === "best"} onclick={() => (videoQuality = "best")}>Best</button>
          <button aria-pressed={videoQuality === "1080p"} onclick={() => (videoQuality = "1080p")}>1080p</button>
          <button aria-pressed={videoQuality === "720p"} onclick={() => (videoQuality = "720p")}>720p</button>
        </div>
      {/if}
      <button class="big go" onclick={download} disabled={!pickedCount || adding}>Download {pickedCount || ""}</button>
    </div>
  {:else if !problem && !reading}
    <p class="empty">
      <strong>Paste a link to begin.</strong>
      YouTube videos and playlists, and Spotify tracks, albums and your own playlists. No link? Type the song and the artist.
    </p>
  {/if}
  {#if over}<div class="drop" aria-hidden="true"><strong>Let go to read this song list</strong></div>{/if}
</div>

<style>
  .slot { display: flex; gap: 12px; align-items: stretch; padding-right: 10px; }
  .slot input { padding: 15px 20px; border-radius: var(--r-m); font-size: 17px; transition: transform var(--settle) var(--spring), border-color var(--quick); }
  .slot.gulp input { transform: scale(1.012, .9); transition-duration: 90ms; transition-timing-function: ease-out; }
  .slot .big { padding-top: 0; padding-bottom: 0; }

  .list { position: relative; flex: none; display: flex; align-items: center; gap: 10px; padding: 0 14px 0 12px; background: var(--panel); border-radius: var(--r-m); box-shadow: 0 6px 0 var(--edge); cursor: pointer;
    font: 700 14px/1.2 var(--font-body); transition: transform var(--quick), box-shadow var(--quick); }
  .list:hover { transform: translateY(-1px); box-shadow: 0 7px 0 var(--edge); }
  .list:hover svg { animation: flutter 520ms ease-in-out; }
  @keyframes flutter { 30% { transform: rotate(-9deg) translateY(-2px); } 65% { transform: rotate(6deg); } }
  .list:active { transform: translateY(4px); box-shadow: 0 2px 0 var(--edge); }
  .list:focus-within { outline: 3px solid var(--sky); outline-offset: 2px; }
  .list.busy { opacity: .5; }
  .list input { position: absolute; inset: 0; width: 100%; opacity: 0; cursor: pointer; font-size: 0; }
  .drop { position: absolute; inset: 10px; z-index: 5; display: grid; place-items: center; background: rgba(2, 15, 8, .82); border: 4px dashed var(--accent); border-radius: var(--r-l); pointer-events: none; }
  .drop strong { font: 400 38px/1.1 var(--font-display); }

  .found { display: flex; flex-wrap: wrap; align-items: center; gap: 6px 14px; padding-right: 10px; }
  .chip { background: var(--good); color: var(--on-good); font-weight: 800; font-size: 14px; padding: 4px 12px; border-radius: 999px; }
  .found h3 { font: 400 34px/1 var(--font-display); letter-spacing: .5px; min-width: 0; max-width: 100%; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  .sub { color: var(--ink-soft); margin-right: auto; }

  .facts { display: flex; flex-wrap: wrap; align-items: baseline; gap: 4px 18px; margin: -6px 10px 0 0; color: var(--ink-soft); font-size: 15px; }
  .facts b { font: 400 22px/1 var(--font-display); color: var(--good); }
  .facts em { font-style: normal; font-weight: 800; color: var(--ink); }
  .out { border: 0; background: none; padding: 0; cursor: pointer; color: var(--sky); font: 700 15px/1.4 var(--font-body); text-decoration: underline; text-underline-offset: 3px; }
  .why { list-style: none; margin: -6px 10px 0 0; padding: 9px 14px; background: var(--edge); border-radius: var(--r-m); box-shadow: inset 4px 0 0 var(--sky);
    display: grid; gap: 3px; font-size: 14px; color: var(--ink-soft); max-height: 110px; overflow-y: auto; flex: none; }
  .why b { color: var(--ink); }

  .hand { flex: 1; min-height: 0; display: flex; perspective: 900px; }
  .card {
    --rx: 0deg; --ry: 0deg; --lift: 0px;
    border: 0; text-align: left; display: block; width: 140px; height: 218px; background: var(--raised); border-radius: var(--r-m); padding: 8px 8px 10px;
    box-shadow: 0 6px 0 var(--edge); cursor: pointer; position: relative;
    opacity: 0; transform: translateY(40px) rotate(7deg) scale(.88);
  }
  .card.wide { width: 216px; height: 206px; }   /* videos: a 16:9 picture */
  .dealt .card {
    opacity: 1; transform: translateY(var(--lift)) rotateX(var(--rx)) rotateY(var(--ry));
    transition: transform var(--settle) var(--spring), opacity 200ms;
  }
  .dealing .card { transition-delay: var(--delay); }
  .dealt .card:global(.tilting) { transition: transform 90ms linear; }
  .dealt .card:active { transform: translateY(var(--lift)) scale(1.06, .94); transition-duration: 90ms; transition-delay: 0ms; }
  .dealt .card.off { opacity: .45; }
  .card h4 { margin: 8px 2px 0; font: 800 14px/1.25 var(--font-body); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  .card p { margin: 1px 2px 0; font-size: 13px; color: var(--ink-soft); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  /* What a search found is not left out, only not picked yet: it stays bright, and a picked one is framed. */
  .card.hit { height: 236px; }
  .card.hit h4 { white-space: normal; display: -webkit-box; -webkit-line-clamp: 2; line-clamp: 2; -webkit-box-orient: vertical; line-height: 1.2; height: 34px; }
  .dealt .card.hit.off { opacity: 1; }
  .card.hit:not(.off) { box-shadow: 0 6px 0 var(--edge), 0 0 0 3px var(--accent); }
  .card.hit.off .tick { background: var(--edge); }
  .foot { margin: 7px 2px 0; height: 18px; display: flex; align-items: center; justify-content: space-between; font: 400 19px/1 var(--font-display); color: var(--ink-soft); }
  .tick { width: 18px; height: 18px; border-radius: 5px; background: var(--accent); display: grid; place-items: center; }
  .tick::after { content: ""; width: 9px; height: 5px; border-left: 3px solid var(--accent-ink); border-bottom: 3px solid var(--accent-ink); transform: rotate(-45deg) translateY(-1px); }
  .off .tick { background: var(--panel); }
  .off .tick::after { display: none; }

  .choices { display: flex; flex-wrap: wrap; gap: 12px 18px; align-items: center; padding: 4px 10px 6px 0; }
  .go { margin-left: auto; }
</style>
