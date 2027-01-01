<script>
  // One lantern up close, with what is new in its playlist beside it.
  import { onDestroy, onMount } from "svelte";
  import Cover from "./Cover.svelte";
  import PlayIt from "./PlayIt.svelte";
  import PutOnPhone from "./PutOnPhone.svelte";
  import AtHome from "./AtHome.svelte";
  import Gift from "./Gift.svelte";
  import Wrap from "./Wrap.svelte";
  import { heart, lantern } from "./lanternArt.js";
  import { api } from "./api.js";
  import { duration, plural } from "./format.js";
  import { app, attempt, giftDrafts, login, notify } from "./state.svelte.js";
  import { KINDS, packed } from "./songlist.js";

  let { id, card = null, get, risen, fly, onclose } = $props();

  const add = $derived(id === "add");
  let one = $state.raw(null);         // everything about it, once it was read
  let problem = $state("");
  let off = $state({});               // new songs that are not wanted
  let back = $state({});              // songs left out before that are wanted after all
  let showAside = $state(false);
  let link = $state("");
  let busy = $state(false);
  let swing = $state();

  // A present: the box stands under the lantern, the lantern goes down into it, the lid comes on, the ribbon around it.
  // svelte-ignore state_referenced_locally
  let giving = $state(app.wrapping.id === id && app.wrapping.state === "wrapping");
  // svelte-ignore state_referenced_locally
  let words = $state({ to: "", from: "", message: "", paper: "toadstool", format: "mp3", ...giftDrafts[id], made: "" });
  onDestroy(() => (giftDrafts[id] = words.made && words.made !== "coming" ? { from: words.from } : $state.snapshot(words)));   // nothing typed gets lost
  const round = $derived(giving && app.wrapping.id === id && (app.wrapping.state === "wrapping" || (app.wrapping.state === "done" && words.made === app.wrapping.folder)) ? app.wrapping : null);
  const inside = $derived(Boolean(round));   // apart from round, which is a new one with every song: the timers would never end
  const finished = $derived(round?.state === "done");
  let sunk = $state(false);     // the lantern is in the box
  let lid = $state(false);
  let bowed = $state(false);
  const later = (ms, then) => { const timer = setTimeout(then, app.settings?.reduce_motion ? 0 : ms); return () => clearTimeout(timer); };
  $effect(() => {
    if (inside) { sunk = true; return later(900, () => (lid = true)); }
    lid = false;
    return later(260, () => (sunk = false));
  });
  $effect(() => {
    if (finished && lid) return later(700, () => (bowed = true));
    bowed = false;
  });
  const tied = $derived(!lid || !round ? 0 : round.state === "done" ? 1 : round.done / Math.max(1, round.total));

  async function read() {
    if (add) return;
    try {
      one = await api.playlist(id);
      problem = "";
    } catch (error) {
      problem = error.message;
    }
  }
  onMount(read);
  // While its songs come in, or after Spotify allowed Liked Songs, look again.
  let first = true;
  $effect(() => {
    card?.have; card?.coming; card?.new; card?.waiting; app.lists.may_liked;
    if (first) { first = false; return; }
    const timer = setTimeout(read, 350);
    return () => clearTimeout(timer);
  });

  const cold = $derived(add || !card?.up);
  // Spotify allows two playlists with one name. Both find the same folder, so only one of them hangs by itself (tree.py).
  const plain = (title) => title.trim().toLowerCase();
  const twin = $derived(!add && card?.provider === "spotify" && !card.liked
    && app.lists.lists.find((other) => other.id !== card.id && other.provider === "spotify" && !other.liked && plain(other.title) === plain(card.title)) || null);
  const lit = $derived(cold ? 0 : one?.coming ? 0.42 + 0.58 * one.have / Math.max(1, one.have + one.coming) : one?.songs.length ? 0.42 : 1);
  const chosen = $derived(one ? [...one.songs.filter((song) => !off[song.id]), ...one.aside.filter((song) => back[song.id])] : []);
  const from = $derived(card?.provider === "youtube" ? "YouTube" : card?.provider === "list" ? "Song list" : "Spotify");
  const nice = (date) => new Date(date + "T12:00:00").toLocaleDateString("en-US", { month: "short", day: "numeric", ...(date.slice(0, 4) === String(new Date().getFullYear()) ? {} : { year: "numeric" }) });

  async function take() {
    busy = true;
    const wasCold = cold;
    const leaving = !chosen.length;
    const result = await get([id], chosen.map((song) => song.id));
    busy = false;
    if (!result) return;
    if (leaving) notify("Left out. They are not new any more, but you can still get them here.");
    off = {};
    back = {};
    showAside = false;
    if (wasCold && result.queued) risen(id);
    else await read();
  }
  async function hang(up) {
    busy = true;
    const done = await attempt(() => api.playlistsHang(id, up));
    busy = false;
    if (!done) return;
    if (up) return risen(id);
    notify("Taken off the tree. Your songs stay where they are.");
    onclose(true);
  }
  async function moveIn() {
    if (!link.trim() || busy) return;
    busy = true;
    problem = "";
    try {
      const card = await api.playlistsAdd(link.trim());
      risen(card.id);
    } catch (error) {
      problem = error.message;
    }
    busy = false;
  }
  async function loadFile(event) {
    const file = event.currentTarget.files[0];
    event.currentTarget.value = "";
    if (!file || busy) return;
    busy = true;
    problem = "";
    try {
      const card = await api.listLoad(await packed(file));
      if (card.already) notify(`${card.title} hangs in your tree already.`);
      risen(card.id);
    } catch (error) {
      problem = error.message;
    }
    busy = false;
  }
  function all(value) {
    off = value ? {} : Object.fromEntries(one.songs.map((song) => [song.id, true]));
  }
</script>

{#snippet rows(songs, state = null, inverted = false)}
  <ul class="songs" style:min-height={state ? `${Math.min(130, songs.length * 48)}px` : null}>
    {#each songs as song (song.id)}
      {@const on = state ? Boolean(state[song.id]) === inverted : true}
      <li>
        <svelte:element this={state ? "button" : "div"} class="row" class:off={!on} aria-pressed={state ? on : null}
          onclick={state ? () => (state[song.id] = !state[song.id]) : null} role={state ? null : "presentation"}>
          <i class={state ? "light" : "dot"}></i>
          <span class="t"><b>{song.title}</b><small>{song.artist}</small></span>
          <small>{duration(song.seconds)}</small>
        </svelte:element>
      </li>
    {/each}
  </ul>
{/snippet}

<div class="near" role="presentation" onclick={(event) => event.target === event.currentTarget && onclose()}>
  <div class="side">
  <div class="one" class:giving class:sunk class:loose={lid} role="presentation" style:--lit={lit}>
    <div class="swing" class:cold bind:this={swing}>
      <i class="glow"></i>
      <img class="art" src={lantern(cold)} alt="" draggable="false">
      {#if add}<b class="plus">+</b>{:else if card}
        <span class="pic">{#if card.liked}<img src={heart()} alt="" draggable="false">{:else}<Cover url={card.cover_url} label={card.title} />{/if}</span>
      {/if}
    </div>
  </div>
  {#if giving}<div class="stand" class:bowed><Gift paper={round?.paper || words.paper} closed={lid} {tied} done={bowed} words={(round ? round.to : words.to.trim()) && `For ${round ? round.to : words.to.trim()}`} /></div>
  {:else if card?.up && !add}<PutOnPhone {id} {card} {fly} lantern={() => swing} />{/if}
  </div>

  <div class="what" class:giving>
    {#if giving}
      <Wrap {id} {card} bind:words onclose={() => (giving = false)} />
    {:else if add}
      <h2>Room for one more</h2>
      <p class="meta">Your own Spotify playlists are here by themselves. A YouTube playlist moves in with its link.</p>
      <input class="well" aria-label="Link to a YouTube playlist" placeholder="Paste a YouTube playlist link" spellcheck="false" autocomplete="off"
        bind:value={link} onkeydown={(event) => event.key === "Enter" && moveIn()}>
      {#if problem}<p class="problem" role="alert">{problem}</p>{/if}
      <div class="act"><button class="big" disabled={busy || !link.trim()} onclick={moveIn}>{busy ? "Reading" : "Move it in"}</button></div>
      <p class="meta or">Or bring a playlist as a song list. Those from the chest work, and lists of other apps too.</p>
      <label class="key file" class:busy>Open a song list<input type="file" accept={KINDS} disabled={busy} onchange={loadFile}></label>
    {:else if card}
      <h2>{card.title}</h2>
      <p class="meta">{from}{one?.locked || !one && card.liked && !card.total ? "" : ", "}{one?.locked || !one && card.liked && !card.total ? "" : cold ? (card.total ? one?.have ? `${plural(card.total, "song")}, ${one.have === card.total ? "all" : one.have} on this PC already` : `${plural(card.total, "song")}, not on this PC yet` : "empty") : one ? `${plural(one.have, "song")} here` : ""}</p>

      {#if card.up && one?.playable}
        <div class="keys"><PlayIt {id} lantern={() => swing} />
          <button class="key give" onclick={() => (giving = true)} title="Wrap it up for somebody: the songs, the cover and a song list to print">
            <svg viewBox="0 0 10 10" width="16" height="16" shape-rendering="crispEdges" aria-hidden="true"><path fill="currentColor" d="M1 0h3v1h2V0h3v2H8v1h2v2H6V3H4v2H0V3h2V2H1zM1 6h3v4H1zM6 6h3v4H6z"/></svg>Make a present</button></div>
      {/if}
      {#if one?.place}<AtHome {id} place={one.place} {fly} lantern={() => swing} changed={read} />{/if}

      {#if problem}
        <p class="problem" role="alert">{problem}</p>
        <div class="act">
          {#if /log in/i.test(problem)}<button class="big" onclick={login}>Log in to Spotify</button>{:else}<button class="big" onclick={read}>Try again</button>{/if}
        </div>
      {:else if !one}
        <p class="lead">Reading it on {from}</p>
      {:else if one.locked}
        <p class="lead">Liked Songs need one new login</p>
        <p class="aside">Your login so far only covers playlists. Log in once more in your browser, and your Liked Songs are here like any other playlist. The new login then lasts six months.</p>
        <div class="act"><button class="big" disabled={app.status?.spotify_login_state === "waiting"} onclick={login}>{app.status?.spotify_login_state === "waiting" ? "Waiting for the browser" : "Log in to Spotify"}</button></div>
      {:else}
        {#if one.coming}
          <p class="lead">{one.coming} on the way</p>
          {#if !one.songs.length}{@render rows(one.next)}{/if}
        {/if}
        {#if one.songs.length}
          <p class="lead">
            {#if cold}{plural(one.songs.length, "song")} to get{:else}{one.songs.length} new{one.since ? ` since ${nice(one.since)}` : ""}{/if}
            {#if one.songs.length > 2}
              {#if one.songs.some((song) => !off[song.id])}<button class="link" onclick={() => all(false)}>Pick none</button>{:else}<button class="link" onclick={() => all(true)}>Pick all</button>{/if}
            {/if}
          </p>
          {@render rows(one.songs, off, false)}
        {:else if !one.coming}
          {#if one.have}<p class="lead">{one.aside.length || one.failed ? "Nothing new here." : "You have all of it."}</p><p class="aside">Came in last</p>{@render rows(one.last)}
          {:else}<p class="lead">There is nothing to get here.</p>{/if}
        {/if}
        {#if showAside && one.aside.length}
          <p class="lead">Left out by you</p>
          {@render rows(one.aside, back, true)}
        {/if}
        {#if one.songs.length || (showAside && one.aside.length)}
          <div class="act">
            <button class="big" disabled={busy || (!chosen.length && !one.songs.length)} onclick={take}>
              {chosen.length ? (chosen.length > 1 && chosen.length === one.songs.length && cold ? `Get all ${chosen.length}` : `Get ${chosen.length}`) : one.songs.length ? "Leave these out" : "Pick a song"}
            </button>
          </div>
        {/if}

        <div class="more">
          {#if twin?.up && !card.up}<p>Spotify has two playlists with this name. The other one, with {plural(twin.total, "song")}, hangs in the tree.</p>
          {:else if twin && !twin.up && card.up}<p>Spotify has a second playlist with this name, with {plural(twin.total, "song")}. It waits under the roots.</p>{/if}
          {#if one.failed}<p>{plural(one.failed, "song")} couldn't be downloaded. <button class="link" onclick={() => { app.libraryOnly = "failed"; app.screen = "library"; }}>See them in the Library</button></p>{/if}
          {#if one.aside.length && !showAside}<p>{plural(one.aside.length, "song")} left out by you. <button class="link" onclick={() => (showAside = true)}>Show</button></p>{/if}
          {#if one.gone}<p>{plural(one.gone, "song")} left this playlist on {from}. {one.gone === 1 ? "Your file stays." : "Your files stay."}</p>{/if}
          {#if one.left_out.length}<p title={one.left_out.map((entry) => entry.title || entry.why).join("\n")}>{one.left_out.length === 1 ? "1 entry can't" : `${one.left_out.length} entries can't`} be downloaded, such as podcasts or files of your own.</p>{/if}
          {#if card.up}<button class="link quiet" disabled={busy} onclick={() => hang(false)}>Take it off the tree</button>
          {:else if one.total}<button class="link quiet" disabled={busy} onclick={() => hang(true)}>Only hang it in the tree</button>{/if}
        </div>
      {/if}
    {/if}
  </div>
  <button class="key back" onclick={() => onclose()}>Back</button>
</div>

<style>
  .near { position: absolute; inset: 0; z-index: 6; background: rgba(7, 8, 34, .94); display: grid; grid-template-columns: minmax(230px, 330px) minmax(0, 420px); grid-template-rows: minmax(0, 1fr); gap: 34px;
    justify-content: center; padding: 0 28px; animation: fade 240ms; }
  @keyframes fade { from { opacity: 0; } }
  .side { display: grid; justify-items: center; align-content: start; gap: 22px; pointer-events: none; min-height: 0; }
  .side > :global(*) { pointer-events: auto; }
  .one { position: relative; width: 204px; margin-top: 90px; height: 264px; }
  .one::before { content: ""; position: absolute; left: 100px; top: -697px; height: 700px; width: 4px; background: #6b4a34; }
  .swing { position: relative; width: 204px; height: 264px; transform-origin: 50% -90px; animation: lower 620ms cubic-bezier(.3, 1.2, .5, 1); }
  @keyframes lower { from { transform: translateY(-300px) rotate(4deg); } }
  .one { transition: transform 900ms cubic-bezier(.5, 0, .4, 1); z-index: 2; transform-origin: 50% 0; }
  .one .glow { transition: opacity 700ms; }
  .sunk { transform: translateY(312px) scale(.72); }
  .sunk .glow { opacity: 0; }
  .one::before { transition: transform 700ms cubic-bezier(.5, 0, .7, 1); }
  .loose::before { transform: translateY(-720px); }   /* the rope lets go, and is pulled up */
  .stand { margin-top: 14px; animation: set 520ms var(--spring); }
  .stand.bowed { animation: glad 620ms cubic-bezier(.3, .7, .4, 1); }
  @keyframes set { from { transform: translateY(120px); opacity: 0; } }
  @keyframes glad { 18% { transform: scale(1.06, .9); } 48% { transform: translateY(-16px) scale(.97, 1.05); } 76% { transform: scale(1.04, .94); } }
  .keys { display: flex; flex-wrap: wrap; gap: 0 12px; flex: none; margin-bottom: 4px; }
  .give { display: inline-flex; align-items: center; gap: 9px; margin-top: 12px; }
  .art { position: absolute; inset: 0; width: 204px; height: 264px; }
  .pic { position: absolute; left: 24px; top: 66px; width: 156px; height: 156px; --r-s: 0px; filter: brightness(calc(.62 + .42 * var(--lit))) saturate(calc(.7 + .35 * var(--lit))); transition: filter 500ms; }
  .pic img { width: 100%; height: 100%; display: block; }
  .cold .pic { filter: grayscale(.85) brightness(.6); }
  .glow { position: absolute; left: 50%; top: 56%; width: 560px; height: 560px; margin: -280px; border-radius: 50%; pointer-events: none; opacity: var(--lit); transition: opacity 500ms;
    background: radial-gradient(closest-side, rgba(255, 217, 138, .95), rgba(240, 178, 84, .42) 48%, rgba(232, 169, 74, 0)); }
  .plus { position: absolute; left: 0; right: 0; top: 96px; font: 400 96px/1 var(--font-display); color: var(--accent); text-align: center; }

  .what { position: relative; padding: 84px 8px 30px 0; display: flex; flex-direction: column; min-height: 0; overflow-y: auto; }
  h2 { font: 400 40px/1.05 var(--font-display); overflow-wrap: anywhere; padding-right: 70px; }
  .meta, small, .aside, .more { color: var(--night); }
  .meta { font-size: 14px; margin-top: 2px; }
  .lead { font-weight: 800; margin: 14px 0 6px; }
  .aside { font-size: 14px; }
  .songs { list-style: none; margin: 0; padding: 0; }
  .songs:has(button) { flex: 0 1 auto; overflow-y: auto; scrollbar-gutter: stable; }
  .songs::-webkit-scrollbar-thumb, .what::-webkit-scrollbar-thumb { background: rgba(201, 205, 240, .3); border: 3px solid transparent; background-clip: padding-box; }
  .row { width: 100%; border: 0; background: none; text-align: left; display: grid; grid-template-columns: 20px minmax(0, 1fr) auto; gap: 10px; align-items: center; padding: 6px; border-radius: 7px; }
  button.row { cursor: pointer; }
  button.row:hover { background: rgba(201, 205, 240, .12); }
  .t { min-width: 0; display: grid; line-height: 1.25; }
  .t b, .t small { white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  .t b { font-weight: 800; font-size: 15px; }
  small { font-size: 13px; }
  .off .t, .off > small { opacity: .5; }
  .light { width: 10px; height: 10px; justify-self: center; background: #f4ffb0; box-shadow: 0 0 12px 5px rgba(214, 255, 122, .55); transition: background 160ms, box-shadow 160ms; }
  .off .light { background: #4b4f86; box-shadow: none; }
  .dot { width: 6px; height: 6px; background: #e8a94a; justify-self: center; }
  .act { margin-top: 14px; flex: none; padding-bottom: 8px; }
  .act .big { min-width: 210px; padding: 10px 20px 12px; font-size: 26px; }
  .well { margin-top: 12px; flex: none; }
  .or { margin-top: 18px; }
  .file { margin-top: 10px; justify-self: start; align-self: flex-start; cursor: pointer; position: relative; }
  .file input { position: absolute; inset: 0; opacity: 0; width: 100%; cursor: pointer; }
  .file:focus-within { outline: 3px solid var(--sky); outline-offset: 2px; }
  .problem { margin-top: 12px; }
  .more { font-size: 13px; margin-top: 12px; display: grid; gap: 4px; justify-items: start; flex: none; }
  .link { border: 0; background: none; cursor: pointer; padding: 1px 4px; font-weight: 700; font-size: 13px; color: var(--sky); border-radius: 5px; }
  .link:hover { text-decoration: underline; }
  .quiet { color: var(--night); padding-left: 0; margin-top: 4px; }
  .back { position: absolute; right: 24px; top: 20px; }
  @media (max-height: 690px) { .one.giving { margin-top: 32px; } .stand { margin-top: 0; } .sunk { transform: translateY(298px) scale(.72); } }
  @media (max-height: 720px) { .what { padding-top: 56px; } .one { margin-top: 60px; } .lead { margin: 8px 0 3px; } .row { padding-block: 4px; } h2 { font-size: 34px; } }
</style>
