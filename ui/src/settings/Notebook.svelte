<script>
  // Version 3: a notebook on the forest floor. The settings are sentences; the marked words can be changed.
  import squirrel from "../art/squirrel.png";
  import owl from "../art/owl.png";
  import fox from "../art/fox.png";
  import mascot from "../art/mascot.png";
  import { app, checkForUpdate } from "../lib/state.svelte.js";
  import { day } from "../lib/format.js";
  import { wisp } from "./art.js";
  import { CHOICES, GROUPS } from "./desk.svelte.js";
  import Detail from "./Detail.svelte";

  const tone = Object.fromEntries(GROUPS.map((group) => [group.id, group.tone]));
  // How each choice reads in the middle of a sentence.
  const SAY = {
    mode: { audio: "just the sound", video: "sound and picture" }, audio_format: { original: "in original quality", mp3: "as mp3" },
    video_quality: { best: "the best picture there is", "1080p": "1080p", "720p": "720p" }, playlist_folders: { true: "a folder of its own", false: "no folder of its own" },
    lyrics: { true: "its lyrics", false: "no lyrics" }, covers: { pc: "their cover", phone: "their cover, also on the phone", off: "no cover" }, playlist_files: { true: "a note with the right order", false: "no note about the order" },
    keep_song_lists: { true: "kept on this PC", false: "not kept" }, max_parallel_downloads: { 1: "one song", 2: "two songs", 3: "three songs", 4: "four songs" },
    easy_on_youtube: { true: "take short breaks", false: "keep going at full speed" }, reduce_motion: { false: "playful", true: "calm" }, renew_engine: { true: "by themselves", false: "only when I ask" },
  };
  const LENDERS = { "": "nobody", firefox: "Firefox", chrome: "Chrome", edge: "Edge", opera: "Opera", opera_gx: "Opera GX", brave: "Brave", file: "a cookies file" };
  const SLIPS = {
    places: ["Two places", "songs", ["places"]], names: ["Names", "songs", ["names"]], spotify: ["Spotify", "spotify", ["spotify"]], youtube: ["A login for YouTube", "youtube", ["youtube"]],
    engine: ["The engine", "app", ["engine"]], checks: ["What the app needs", "app", ["checks"]], updates: ["A new version", "app", ["updates"]],
  };
  const last = (path) => path?.split(/[\\/]/).filter(Boolean).at(-1) || "";
  const status = $derived(app.status);
  const bad = $derived((status?.checks ?? []).filter((check) => check.required && !check.ok));

  let book = $state();
  let tag = $state(null);    // the little tag with the options: { id, left, top, up, tone }
  let slip = $state("");     // the slip of paper on top
  function ask(event, id, of) {
    if (tag?.id === id) return (tag = null);
    const word = event.currentTarget.getClientRects()[0], page = book.getBoundingClientRect(), wide = 290;
    const tall = 84 + CHOICES[id].options.length * 52, up = word.bottom + tall > page.bottom && word.top - tall > page.top - 40;
    tag = { id, tone: tone[of], up, left: Math.max(10, Math.min(page.width - wide - 10, word.left - page.left - 12)), top: up ? page.bottom - word.top + 8 : word.bottom - page.top + 8 };
  }
  function pick(choice, value) {
    if (choice.now() !== value) choice.choose(value);
    tag = null;
  }
  function show(id) {
    tag = null;
    slip = id;
  }
  function away(event) {
    if (event.key ? event.key === "Escape" : !event.target.closest(".tag, .word")) tag = null;
    if (event.key === "Escape") slip = "";
  }
</script>

<svelte:window onkeydown={away} onpointerdown={away} onresize={() => (tag = null)} />

{#snippet word(id, of)}<button class="word" class:now={tag?.id === id} aria-haspopup="true" onclick={(event) => ask(event, id, of)}>{#key CHOICES[id].now()}<span>{SAY[id][CHOICES[id].now()]}</span>{/key}</button>{/snippet}
{#snippet open(id, text)}<button class="word" onclick={() => show(id)}><span>{text}</span></button>{/snippet}
{#snippet small(id, text)}<button class="small" onclick={() => show(id)}>{text}</button>{/snippet}
{#snippet head(id, who)}<h2><img src={who} alt="" draggable="false">{GROUPS.find((group) => group.id === id).name}</h2>{/snippet}

<div class="place">
  <div class="book" bind:this={book}>
    <div class="page left">
      <h1>How I like it</h1>
      <p class="how">Click a marked word to change it.</p>

      <section style:--tone={tone.songs}>
        {@render head("songs", squirrel)}
        <p>When I paste a link, I want {@render word("mode", "songs")}, {@render word("audio_format", "songs")}. Videos come in {@render word("video_quality", "songs")}.</p>
        <p>Fresh downloads land in {@render open("places", last(app.settings.output_dir))}, and my music lives in {@render open("places", last(app.settings.music_dir) || "no folder yet")}. Each playlist gets {@render word("playlist_folders", "songs")}.</p>
        <p class="foot">{@render small("names", "Folder and file names")}</p>
      </section>

      <section style:--tone={tone.along}>
        {@render head("along", wisp())}
        <p>Each song brings {@render word("lyrics", "along")}. Playlist folders get {@render word("covers", "along")} and {@render word("playlist_files", "along")}.</p>
        {#if app.settings.lyrics && app.lyrics?.songs}<p class="foot">{app.lyrics.have.toLocaleString("en")} of {app.lyrics.songs.toLocaleString("en")} songs have lyrics{app.lyrics.busy ? ", looking for more" : ""}.</p>{/if}
      </section>
    </div>

    <div class="page right">
      <section style:--tone={tone.spotify}>
        {@render head("spotify", owl)}
        <p>{#if status?.spotify_logged_in}I'm connected {@render open("spotify", status.spotify_login_ends ? `until ${day(status.spotify_login_ends)}` : "right now")}.{:else}I'm {@render open("spotify", "not connected yet")}.{/if} Lists of all my playlists are {@render word("keep_song_lists", "spotify")}.</p>
      </section>

      <section style:--tone={tone.youtube}>
        {@render head("youtube", fox)}
        <p>Get {@render word("max_parallel_downloads", "youtube")} at the same time. After 100 songs in an hour, {@render word("easy_on_youtube", "youtube")}. When a video needs a login, borrow it from {@render open("youtube", LENDERS[app.settings.youtube_login || ""])}.</p>
      </section>

      <section style:--tone={tone.app}>
        {@render head("app", mascot)}
        <p>{#if app.update?.can_update}{@render open("updates", "A new version is ready")}.{:else}This is {@render open("updates", `version ${status?.version?.number ?? ""}`)}.{/if} New engines come {@render word("renew_engine", "app")}, and everything should feel {@render word("reduce_motion", "app")}.</p>
        <p class="foot">{@render small("engine", "The engine's diary")}{@render small("checks", bad.length ? `${bad[0].name} is missing!` : "What the app needs")}</p>
      </section>
    </div>

    {#if tag}
      {@const choice = CHOICES[tag.id]}
      {#key tag.id}
        <div class="tag" class:up={tag.up} style:--tone={tag.tone} style:left="{tag.left}px" style:top={tag.up ? null : `${tag.top}px`} style:bottom={tag.up ? `${tag.top}px` : null} role="group" aria-label={choice.title}>
          {#each choice.options as [value, name, means] (value)}
            <button aria-pressed={choice.now() === value} onclick={() => pick(choice, value)}><i></i><span><b>{name}</b>{means}</span></button>
          {/each}
          <p>{choice.line}</p>
          {#if choice.more}<details><summary>Tell me more</summary>{#each choice.more as text (text)}<p>{text}</p>{/each}</details>{/if}
        </div>
      {/key}
    {/if}
  </div>

  {#if slip}
    <div class="over" role="presentation" onclick={(event) => event.target === event.currentTarget && (slip = "")}>
      <div class="slip" style:--tone={tone[SLIPS[slip][1]]} role="dialog" aria-label={SLIPS[slip][0]}>
        <header><h2>{SLIPS[slip][0]}</h2><button class="shut" aria-label="Close" onclick={() => (slip = "")}>✕</button></header>
        <div class="rows">{#each SLIPS[slip][2] as what (what)}<Detail {what} start />{/each}</div>
      </div>
    </div>
  {/if}
</div>

<style>
  .place { position: absolute; inset: 0; --paper: #f7edd3; --ink-pen: #33241f; --soft-pen: #7d675a;
    --words: var(--ink-pen); --quiet: #6d584c; --hole: #ebddba; --lift: #e2d0a4; --line: rgba(80, 50, 30, .16); --drop: #b79f73; --yes: #23743a; --no: #b3352b; --on-tone: #2a1512; }
  .book { position: absolute; left: 34px; right: 34px; top: 62px; bottom: 36px; display: grid; grid-template-columns: 1fr 1fr; color: var(--ink-pen); filter: drop-shadow(0 8px 0 rgba(4, 14, 9, .6)); }
  .page { padding: 22px 30px 20px 34px; min-width: 0; overflow-y: auto; background: var(--paper);
    background-image: radial-gradient(rgba(120, 84, 48, .2) 1px, transparent 1.4px); background-size: 15px 15px; }
  .left { border-radius: 14px 0 0 14px; box-shadow: inset -26px 0 26px -18px rgba(90, 58, 32, .38), -5px 5px 0 #7c2d34; }
  .right { border-radius: 0 14px 14px 0; box-shadow: inset 26px 0 26px -18px rgba(90, 58, 32, .38), 5px 5px 0 #7c2d34; padding-left: 38px; }
  h1 { font: 400 42px/1 var(--font-display); letter-spacing: .4px; }
  .how { color: var(--soft-pen); font-weight: 600; font-size: 15px; margin-bottom: 16px; }
  section + section { margin-top: 22px; }
  .right section:first-child { margin-top: 4px; }
  h2 { font: 400 29px/1 var(--font-display); display: flex; align-items: center; gap: 9px; margin-bottom: 5px; }
  h2 img { width: 32px; height: 32px; filter: drop-shadow(1px 0 0 #6d4a3a) drop-shadow(-1px 0 0 #6d4a3a) drop-shadow(0 1px 0 #6d4a3a); }
  .page p { font-size: 18px; line-height: 1.86; font-weight: 600; }
  .page::-webkit-scrollbar-thumb, .slip::-webkit-scrollbar-thumb { background: #d3bd8c; border-color: transparent; background-clip: padding-box; }
  .page .how, .page .foot { font-size: 14px; line-height: 1.5; }
  .foot { color: var(--soft-pen); display: flex; gap: 18px; margin-top: 5px; }

  /* a marked word: a stroke of a felt pen in the group's colour */
  .word { display: inline; border: 0; padding: 1px 5px 2px; margin: 0 -1px; cursor: pointer; font: inherit; font-weight: 800; color: var(--ink-pen); text-align: left; border-radius: 3px 7px 4px 8px; -webkit-box-decoration-break: clone; box-decoration-break: clone;
    background: linear-gradient(176deg, transparent 8%, color-mix(in srgb, var(--tone) 72%, var(--paper)) 10% 92%, transparent 94%); }
  .word:hover, .word.now { background: linear-gradient(176deg, transparent 2%, var(--tone) 4% 96%, transparent 98%); }
  .word span { animation: write 420ms steps(9); }
  @keyframes write { from { clip-path: inset(0 100% 0 0); } to { clip-path: inset(0); } }
  .small { border: 0; background: none; padding: 0; cursor: pointer; font: inherit; font-weight: 700; color: var(--soft-pen); text-decoration: underline 2px color-mix(in srgb, var(--tone) 80%, transparent); text-underline-offset: 4px; }
  .small:hover { color: var(--ink-pen); }

  .tag { position: absolute; z-index: 3; width: 290px; padding: 8px; background: #fffaf0; border-radius: 10px; box-shadow: 0 0 0 3px var(--tone), 0 8px 0 rgba(60, 36, 20, .28); animation: drop 240ms var(--spring); transform-origin: 40px 0; }
  .tag.up { transform-origin: 40px 100%; }
  @keyframes drop { from { transform: scale(.8) rotate(-2deg); opacity: 0; } }
  .tag button { display: flex; gap: 10px; align-items: center; width: 100%; text-align: left; border: 0; background: none; padding: 6px 9px 7px; border-radius: 7px; cursor: pointer; }
  .tag button:hover { background: color-mix(in srgb, var(--tone) 26%, transparent); }
  .tag button i { flex: none; width: 17px; height: 17px; border: 3px solid var(--ink-pen); border-radius: 5px; }
  .tag button[aria-pressed="true"] i { background: var(--tone); box-shadow: inset 0 0 0 2px #fffaf0; }
  .tag span { font-size: 13.500px; line-height: 1.3; color: var(--quiet); display: grid; } .tag b { font-size: 16px; color: var(--ink-pen); }
  .tag p, .tag summary { font-size: 13px; line-height: 1.4; font-weight: 600; color: var(--quiet); padding: 5px 9px 3px; }
  .tag > p { border-top: 2px dashed var(--line); margin-top: 5px; padding-top: 7px; }
  .tag summary { cursor: pointer; font-weight: 800; color: var(--ink-pen); }

  .over { position: absolute; inset: 0; z-index: 10; display: grid; place-items: center; background: rgba(3, 16, 10, .55); animation: dim 160ms; }
  @keyframes dim { from { opacity: 0; } }
  .slip { width: min(660px, calc(100% - 60px)); max-height: calc(100% - 60px); overflow-y: auto; padding: 20px 28px 22px; background: #fffaf0; color: var(--ink-pen); border-radius: 12px; box-shadow: 0 0 0 3px var(--tone), 0 10px 0 rgba(4, 14, 9, .5); animation: slide 320ms cubic-bezier(.2, 1.1, .4, 1); }
  @keyframes slide { from { transform: translateY(50px) rotate(2deg); opacity: 0; } }
  .slip header { display: flex; align-items: center; justify-content: space-between; } .slip h2 { font-size: 34px; margin: 0; }
  .shut { border: 0; width: 34px; height: 32px; border-radius: 8px; background: var(--hole); cursor: pointer; font-weight: 800; color: var(--ink-pen); } .shut:hover { background: var(--tone); }
  @media (max-width: 1000px) { .book { left: 18px; right: 18px; } .page { padding: 18px 20px 16px 22px; } .right { padding-left: 26px; } .page p { font-size: 16.500px; line-height: 1.8; } h1 { font-size: 36px; } }
</style>
