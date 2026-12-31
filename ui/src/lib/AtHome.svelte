<script>
  // Where the songs of a playlist are: in its folder in the music folder, or still in the download folder. From here
  // they can be put away at once; each one that goes home is a firefly that flies into the lantern.
  import { api } from "./api.js";
  import { plural } from "./format.js";
  import { app, attempt, countPutAway } from "./state.svelte.js";

  let { id, place, fly, lantern, changed } = $props();
  let busy = $state(false);
  let which = $state(false);
  let result = $state.raw(null);   // what the last putting away did
  let button = $state();

  const middle = (element) => {
    const box = element.getBoundingClientRect();
    return { x: box.left + box.width / 2, y: box.top + box.height / 2 };
  };
  async function put() {
    busy = true;
    const from = button && middle(button);
    const answer = await attempt(() => api.putAway([place.shelf]));
    busy = false;
    if (!answer) return;
    result = answer;
    which = false;
    if (answer.moved) {
      app.carrying++;
      const to = lantern();
      if (from && to) for (let i = 0; i < Math.min(7, answer.moved); i++) setTimeout(() => fly(from, middle(to), 900), i * 130);
    }
    countPutAway();
    changed();
  }
  async function back() {
    busy = true;
    const answer = await attempt(api.putAwayUndo);
    busy = false;
    if (!answer) return;
    result = null;
    countPutAway();
    changed();
  }
</script>

<div class="home" class:all={!place.waiting && !place.phone} aria-live="polite">
  <svg viewBox="0 0 11 10" width="22" height="20" shape-rendering="crispEdges" aria-hidden="true">
    <path fill="currentColor" d="M5 0h1v1h1v1h1v1h1v1h1v1h1v1H9v4H2V6H0V5h1V4h1V3h1V2h1V1h1z"/><path fill={place.waiting ? "#0a0c2c" : "#ffd98a"} d="M4 6h3v4H4z"/></svg>
  <div>
    {#if place.waiting}
      <b>{place.waiting === 1 ? "1 song is" : `${place.waiting} songs are`} still in the download folder</b>
      <small>{place.home ? `${place.home} ${place.home === 1 ? "is" : "are"} home, in ${place.folder}.` : `Home would be ${place.folder}${place.new ? ", a new folder" : ""}.`}
        <button class="link" onclick={() => (which = !which)}>{which ? "Hide them" : "Which ones?"}</button></small>
      {#if which}<ul>{#each place.songs as song, i (i)}<li>{song}</li>{/each}</ul>{/if}
      {#if place.ready}<button class="key" bind:this={button} disabled={busy} onclick={put}>{busy ? "Moving" : `Put away ${place.ready}`}</button>{/if}
      {#if place.stuck}<small>{place.stuck === 1 ? "1 can't go" : `${place.stuck} can't go`}: its folder already has another file with that name.</small>{/if}
      {#if result?.stayed.length}<small>{result.stayed[0].title}: {result.stayed[0].why}</small>{/if}
    {:else}
      <b>{place.home === 1 ? "The song is" : `All ${place.home} songs are`} where {place.home === 1 ? "it belongs" : "they belong"}</b>
      <small>In {place.folder}. <button class="link" onclick={() => attempt(() => api.playlistShow(id))}>Show it</button>
        {#if result?.moved}<button class="link" disabled={busy} onclick={back}>Take the {result.moved === 1 ? "last one" : `last ${result.moved}`} back</button>{/if}</small>
    {/if}
    {#if place.lyrics}<small>{place.lyrics >= place.home + place.waiting ? "All of them have lyrics." : `${place.lyrics} of them ${place.lyrics === 1 ? "has" : "have"} lyrics.`}</small>{/if}
    {#if place.phone}<small>{plural(place.phone, "song")} {place.phone === 1 ? "is" : "are"} only on your phone.</small>{/if}
  </div>
</div>

<style>
  .home { display: grid; grid-template-columns: 22px minmax(0, 1fr); gap: 12px; margin-top: 12px; flex: none; color: #ffd98a; }
  .all { color: var(--good); }
  svg { margin-top: 2px; }
  b { font-weight: 800; font-size: 15px; color: var(--ink); display: block; line-height: 1.35; }
  small { font-size: 13px; color: var(--night); display: block; line-height: 1.45; }
  ul { list-style: none; margin: 4px 0; padding: 0; max-height: 96px; overflow-y: auto; font-size: 13px; color: var(--ink); }
  li { white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  .key { margin: 7px 0 6px; }
  .link { border: 0; background: none; cursor: pointer; padding: 0 4px; font-weight: 700; font-size: 13px; color: var(--sky); }
  .link:hover { text-decoration: underline; }
</style>
