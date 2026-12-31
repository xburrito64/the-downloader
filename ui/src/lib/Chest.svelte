<script>
  // The chest between the roots: a song list of every playlist, kept on this PC. For each one that is written, its
  // lantern flares and a firefly flies from it into the chest.
  import { onMount } from "svelte";
  import { chest } from "./lanternArt.js";
  import { api } from "./api.js";
  import { plural } from "./format.js";
  import { app, attempt } from "./state.svelte.js";

  let { saved } = $props();   // called with the playlist whose list was just written, and where the chest is

  const kept = $derived(app.lists.kept ?? { on: false, busy: false, files: 0, songs: 0 });
  let box = $state();
  let busy = $state(false);
  let last = "";
  $effect(() => {
    const id = kept.busy ? kept.last : "";
    if (id && id !== last && box) saved(id, box);
    last = id;
  });

  export async function start() {
    busy = true;
    const now = await attempt(api.listsKeep);
    if (now) {
      app.lists.kept = now;
      app.settings.keep_song_lists = true;
    }
    busy = false;
  }
  const many = (number) => number.toLocaleString("en-US");
</script>

<div class="chest" class:open={kept.busy}>
  <span class="box" bind:this={box}><i class="shine"></i><img src={chest(kept.busy)} alt="" draggable="false"></span>
  <div class="say" aria-live="polite">
    {#if kept.busy}
      <b>{kept.done} of {plural(kept.total, "playlist")} saved</b>
      <small>{many(kept.songs)} songs so far. You can go on using the app.</small>
      <span class="bar"><i style:width="{kept.total ? kept.done / kept.total * 100 : 0}%"></i></span>
    {:else if kept.on && kept.files}
      <b>{kept.problem && kept.total > kept.files ? `${kept.files} of ${plural(kept.total, "playlist")} saved` : `${plural(kept.files, "playlist")} kept safe`}</b>
      <small>{kept.songs ? `${many(kept.songs)} songs. ` : ""}As song lists in your {app.settings?.music_dir ? "music" : "download"} folder.{kept.problem ? "" : " They are brought up to date whenever the app looks for new songs."}</small>
      {#if kept.problem}<small class="bad">It stopped on the way: {kept.problem}</small>{:else if kept.missed}<small class="bad">{plural(kept.missed, "playlist")} could not be read this time.</small>{/if}
      {#if kept.hollow?.length}<small>{kept.hollow.length === 1 ? `“${kept.hollow[0]}” has` : `${kept.hollow.length} playlists have`} nothing to save: the songs in it are not on Spotify any more.</small>{/if}
      <span class="do"><button class="link" onclick={() => attempt(api.listsShow)}>Show them</button>{#if kept.problem || kept.missed}<button class="link" disabled={busy} onclick={start}>Go on</button>{/if}</span>
    {:else}
      <b>Keep your playlists safe</b>
      <small>They only live on Spotify. The chest keeps a song list of every one on this PC, so you still have them if Spotify ever shuts the app out.</small>
      {#if kept.on && kept.problem}<small class="bad">{kept.problem}</small>{/if}
      <button class="key" disabled={busy} onclick={start}>Save all my playlists</button>
    {/if}
  </div>
</div>

<style>
  .chest { position: relative; z-index: 2; display: grid; grid-template-columns: 90px minmax(0, 1fr); gap: 16px; align-items: center; width: min(430px, 100%); margin-bottom: 26px; }
  .box { position: relative; width: 90px; height: 84px; transform-origin: 50% 100%; }
  .box img { position: relative; width: 90px; height: 84px; display: block; }
  .shine { position: absolute; left: 50%; top: 46%; width: 240px; height: 240px; margin: -120px; border-radius: 50%; opacity: 0; transition: opacity 500ms; pointer-events: none;
    background: radial-gradient(closest-side, rgba(255, 226, 150, .6), rgba(240, 178, 84, .22) 50%, rgba(232, 169, 74, 0)); }
  .open .shine { opacity: 1; }
  .box:global(.gulp) { animation: gulp 260ms ease-out; }
  @keyframes gulp { 35% { transform: scale(1.1, .9); } 70% { transform: scale(.97, 1.04); } }
  .say { display: grid; gap: 3px; justify-items: start; min-width: 0; text-shadow: 0 0 8px #0c1330, 0 2px 0 #0c1330; }
  b { font-weight: 800; font-size: 17px; }
  small { font-size: 13px; line-height: 1.35; color: var(--night); }
  .bad { color: var(--rose); }
  .key { margin-top: 6px; }
  .do { display: flex; gap: 14px; }
  .link { border: 0; background: none; cursor: pointer; padding: 1px 0; font-weight: 700; font-size: 13px; color: var(--sky); border-radius: 5px; }
  .link:hover { text-decoration: underline; }
  .bar { width: 100%; height: 9px; margin-top: 5px; background: #070a20; border-radius: 3px; overflow: hidden; }
  .bar i { display: block; height: 100%; background: #ffd98a; transition: width 300ms; }
  :global(.calm) .box { animation: none !important; }
</style>
