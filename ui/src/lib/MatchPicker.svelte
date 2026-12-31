<script>
  // Pick another YouTube Music recording for a Spotify song, when the automatic match was wrong or found nothing.
  import { onMount } from "svelte";
  import Cover from "./Cover.svelte";
  import Hear from "./Hear.svelte";
  import { api, soundOf } from "./api.js";
  import { app, attempt, notify } from "./state.svelte.js";
  import { duration } from "./format.js";

  let { job } = $props();
  let found = $state.raw(null);
  let problem = $state("");
  let busy = $state(false);
  let query = $state("");
  let searched = $state(""); // what the list shows: "" = the app's own suggestions
  let asked = 0; // only the newest answer counts when searches overlap

  function look(text) {
    const ask = ++asked;
    hush();
    found = null;
    problem = "";
    searched = text;
    api.matches(job.id, text).then(
      (list) => ask === asked && (found = list),
      (error) => ask === asked && (problem = error.message),
    );
  }

  onMount(() => {
    look("");
    return () => {
      asked++;
      clearTimeout(resting);
      hush();
      api.hearStop().catch(() => {});
    };
  });

  // ---- hearing one before picking it
  let sound;                              // the one player of this window
  let heard = $state(null);               // { id, state: "fetching" | "playing" | "paused", at, long, problem }
  const spots = {};                       // where each one was left, for going back and forth between two
  const part = $derived(app.hearing?.id === heard?.id ? app.hearing?.part ?? 0 : 0);

  function hush() {
    if (heard) spots[heard.id] = heard.at;
    sound?.pause();
    sound?.removeAttribute("src");
    heard = null;
  }

  // It begins to load when the mouse rests on "Listen": by the click, part of the wait is over.
  let ahead = null;                       // { id, answer }
  let resting;
  function rest(candidate) {
    clearTimeout(resting);
    const id = candidate.video_id;
    if (heard?.state === "fetching" || heard?.id === id || ahead?.id === id) return;
    resting = setTimeout(() => load(id).catch(() => {}), 120);
  }
  function load(id) {
    if (ahead?.id === id) return ahead.answer;
    const mine = { id, answer: api.hear(id) };
    ahead = mine;
    const over = () => ahead === mine && (ahead = null);
    mine.answer.then(over, over);
    return mine.answer;
  }

  async function hear(candidate) {
    clearTimeout(resting);
    const id = candidate.video_id;
    if (heard?.id === id && !heard.problem) {
      if (heard.state === "playing") sound.pause();
      else if (heard.state === "paused") sound.play().catch(() => {});
      else hush();                        // it was still coming
      return;
    }
    hush();
    if (ahead?.id !== id) app.hearing = null;
    heard = { id, state: "fetching", at: 0, long: 0, problem: "" };
    try {
      const answer = await load(id);
      if (!answer.ready || heard?.id !== id || heard.state !== "fetching") return;
      sound.src = soundOf(id);
      sound.volume = 0.8;
      sound.currentTime = spots[id] ?? 0;
      await sound.play();
    } catch (error) {
      if (heard?.id === id && error.name !== "AbortError") heard = { ...heard, state: "paused", problem: error.name === "NotSupportedError" ? "This one can't be played here." : error.message };
    }
  }

  function jump(to) {
    sound.currentTime = heard.at = to;
    if (heard.state === "paused") sound.play().catch(() => {});
  }
  const inBrowser = (candidate) => {
    sound?.pause();
    api.listen(candidate.video_id, candidate.kind).catch((error) => notify(error.message, "problem"));
  };

  function submit(event) {
    event.preventDefault();
    look(query.trim());
  }

  const isLink = (text) => /youtube\.com\/|youtu\.be\//i.test(text);
  const isSoundCloud = (text) => /soundcloud\.com\//i.test(text);
  const pasted = $derived(isLink(searched) || isSoundCloud(searched));   // then it is what was asked for, however well it fits
  const kinds = { song: "Song", video: "Video", youtube: "YouTube video", soundcloud: "SoundCloud" };

  function close() {
    app.matchFor = null;
  }

  async function use(candidate) {
    busy = true;
    const done = await attempt(() => api.rematch(job.id, candidate.video_id));
    busy = false;
    if (!done) return;
    notify(`Downloading "${job.title}" again from the recording you picked.`, "good");
    close();
  }

  function keys(event) {
    if (event.key === "Escape") close();
  }
</script>

<svelte:window onkeydown={keys} />

<audio bind:this={sound} preload="auto"
  onplay={() => heard && (heard.state = "playing")}
  onpause={() => heard?.state === "playing" && (heard.state = "paused")}
  onended={() => { if (heard) { heard.state = "paused"; heard.at = spots[heard.id] = 0; sound.currentTime = 0; } }}
  ontimeupdate={() => heard && heard.state !== "fetching" && (heard.at = sound.currentTime)}
  ondurationchange={() => heard && Number.isFinite(sound.duration) && (heard.long = sound.duration)}></audio>

<div class="backdrop" role="presentation" onclick={(event) => event.target === event.currentTarget && close()}>
  <div class="panel" role="dialog" aria-modal="true" aria-labelledby="match-title">
    <div class="top">
      <div>
        <h2 id="match-title">Pick another match</h2>
        <p class="for"><b>{job.title}</b> by {job.artist || "unknown artist"}{job.duration_seconds ? `, ${duration(job.duration_seconds)} long` : ""}{job.status === "done" ? ". The file you have now is replaced." : "."}</p>
      </div>
      <button class="key" onclick={close}>Close</button>
    </div>

    <form class="search" onsubmit={submit}>
      <input class="well" type="search" bind:value={query} spellcheck="false" autocomplete="off"
        placeholder="Search YouTube Music, or paste a YouTube or SoundCloud link" aria-label="Search YouTube Music or paste a link">
      <button class="key" type="submit">Search</button>
      {#if searched}<button class="key" type="button" onclick={() => { query = ""; look(""); }}>Suggestions</button>{/if}
    </form>

    {#if problem}
      <p class="problem">{problem}</p>
    {:else if !found}
      <p class="note">{isSoundCloud(searched) ? "Reading the SoundCloud link" : isLink(searched) ? "Reading the YouTube link" : "Searching YouTube Music"}</p>
    {:else if !found.length}
      <p class="note">{searched ? (isLink(searched) ? "There is no video at this link." : "Nothing found for this search. Try other words, or paste a link from YouTube.")
        : "YouTube Music has nothing under this title and artist. Search above with other words, or paste a link."}</p>
    {:else}
      <ul>
        {#each found as candidate (candidate.video_id)}
          {@const on = heard?.id === candidate.video_id ? heard : null}
          <li class:on>
            <div class="art"><Cover url={candidate.cover_url || `https://i.ytimg.com/vi/${candidate.video_id}/mqdefault.jpg`} label={candidate.title} wide />
              {#if on?.state === "playing"}
                <div class="dance" aria-hidden="true">{#each [0, 1, 2, 3] as i (i)}<svg viewBox="0 0 7 7" width="21" height="21" shape-rendering="crispEdges" style="animation-delay:{-i * 210}ms">
                  <path fill="#ff7eb6" d="M2 0h3v1h1v1h1v2H0V2h1V1h1z"/><path fill="#fff1dc" d="M2 1h1v1H2zM5 2h1v1H5zM2 4h3v3H2z"/><path fill="#0a0c2c" d="M2 5h1v1H2zM4 5h1v1H4z"/></svg>{/each}</div>
              {/if}
            </div>
            <div class="text">
              <h4 title={candidate.title}>{candidate.title}</h4>
              <p>{candidate.artist || "Unknown artist"} · {duration(candidate.duration_seconds)} · {kinds[candidate.kind] || "Video"}</p>
              <p class="fit" class:low={!pasted && candidate.score < 0.6}>{pasted ? "From your link" : `${Math.round(candidate.score * 100)}% fit`}{candidate.chosen ? " · picked before" : ""}</p>
            </div>
            <button class="key" onpointerenter={() => rest(candidate)} onpointerleave={() => clearTimeout(resting)} onclick={() => hear(candidate)}>{on && !on.problem ? { fetching: "Stop", playing: "Pause", paused: "Go on" }[on.state] : "Listen"}</button>
            <button class="key use" onclick={() => use(candidate)} disabled={busy}>Use this</button>
            {#if on}<Hear one={{ ...on, part }} long={candidate.duration_seconds} {jump} browser={() => inBrowser(candidate)} />{/if}
          </li>
        {/each}
      </ul>
      <p class="note small">{pasted ? "" : "Fit is how well the title, artist and length agree with Spotify. "}Not here? Search above, or paste a link to any video on YouTube, or to a track on SoundCloud. Only its sound is saved, with the title and cover the song has here.</p>
    {/if}
  </div>
</div>

<style>
  .backdrop { position: fixed; inset: 0; z-index: 8; background: rgba(2, 15, 8, .7); display: grid; grid-template-rows: minmax(0, 1fr); place-items: center; padding: 24px; }
  .panel {
    width: min(760px, 100%); max-height: 100%; display: flex; flex-direction: column; gap: 14px; padding: 20px 22px;
    background: var(--base); border-radius: var(--r-l); box-shadow: 0 0 0 3px var(--raised), 0 8px 0 var(--edge);
  }
  .search { display: flex; gap: 8px; }
  .search input { flex: 1; min-width: 0; padding: 10px 14px; border-radius: var(--r-m); font-size: 15px; }
  .top { display: flex; gap: 14px; align-items: flex-start; justify-content: space-between; }
  h2 { font: 400 34px/1 var(--font-display); }
  .for { color: var(--ink-soft); margin-top: 4px; }
  .for b { color: var(--ink); }
  ul { list-style: none; margin: 0; padding: 0 6px 6px 0; display: grid; gap: 10px; overflow-y: auto; min-height: 0; }
  li { display: grid; grid-template-columns: 100px minmax(0, 1fr) auto auto; gap: 12px; align-items: center; background: var(--raised); border-radius: var(--r-m); padding: 7px 12px 7px 7px; box-shadow: 0 4px 0 var(--edge); }
  li .key:not(.use) { min-width: 76px; }
  .art { position: relative; }
  .dance { position: absolute; inset: auto 0 0; display: flex; justify-content: space-evenly; align-items: flex-end; height: 34px; overflow: hidden; background: linear-gradient(transparent, rgba(4, 8, 30, .75)); }
  .dance svg { animation: hop .84s steps(4) infinite alternate; }
  @keyframes hop { from { transform: translateY(0); } to { transform: translateY(-9px); } }
  :global(.calm) .dance svg { animation: none; }
  @media (prefers-reduced-motion: reduce) { .dance svg { animation: none; } }
  .text { min-width: 0; }
  h4 { font: 800 15px/1.25 var(--font-body); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  .text p { font-size: 13px; color: var(--ink-soft); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  .fit { font-weight: 800; color: var(--good) !important; }
  .fit.low { color: var(--ink-soft) !important; }
  .use { background: var(--accent); color: var(--accent-ink); }
  .note { color: var(--ink-soft); }
  .small { font-size: 13px; }
</style>
