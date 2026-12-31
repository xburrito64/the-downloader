<script>
  // Making a present of a playlist: who it is for, a few words, the paper. While the songs are copied, the ribbon goes
  // around the box; how far it is, is how far the copying is (presents.py). What moves on the left is in CloseUp.
  import { littleGift, PAPER_NAMES } from "./giftArt.js";
  import { onMount } from "svelte";
  import { api } from "./api.js";
  import { plural } from "./format.js";
  import { app, attempt } from "./state.svelte.js";

  let { id, card, words = $bindable(), onclose } = $props();
  let look = $state.raw(null);
  let problem = $state("");
  let busy = $state(false);
  let first = $state();

  const mine = $derived(app.wrapping.id === id ? app.wrapping : null);
  const stage = $derived(mine?.state === "wrapping" ? "wrapping" : mine?.state === "done" && words.made === mine.folder ? "done" : "asking");
  const other = $derived(app.wrapping.state === "wrapping" && !mine);
  const size = (bytes) => (bytes > 995e6 ? `${(bytes / 1e9).toFixed(1)} GB` : `${Math.max(1, Math.round(bytes / 1e6))} MB`);

  onMount(async () => {
    try {
      look = await api.present(id);
      words.from ||= look.from;
      if (stage === "asking") first?.focus({ preventScroll: true });
    } catch (error) {
      problem = error.message;
    }
  });
  $effect(() => {
    if (mine?.state === "wrapping") words.made = "coming";
    if (mine?.state === "done" && words.made === "coming") words.made = mine.folder;
    if (mine?.state === "stopped" && words.made === "coming") { words.made = ""; problem = mine.problem; }
  });

  async function wrap() {
    busy = true;
    problem = "";
    try {
      app.wrapping = await api.presentWrap({ id, to: words.to.trim(), from: words.from.trim(), message: words.message.trim(), paper: words.paper, format: words.format });
    } catch (error) {
      problem = error.message;
    }
    busy = false;
  }
  const show = (what) => attempt(() => api.presentOpen(mine.folder, what));
  function again() {
    words.made = "";
    words.to = words.message = "";
  }
</script>

{#if stage === "wrapping"}
  <h2>Wrapping</h2>
  <p class="meta">{card.title}{mine.to ? `, for ${mine.to}` : ""}</p>
  <p class="lead" aria-live="polite">{mine.done} of {plural(mine.total, "song")}</p>
  <p class="aside">The ribbon goes around as the songs come in. You can go on using the app meanwhile.</p>
  <div class="act"><button class="key" onclick={() => attempt(api.presentStop)}>Stop</button></div>
{:else if stage === "done"}
  <h2>It's wrapped!</h2>
  <p class="meta">{card.title}{mine.to ? `, for ${mine.to}` : ""}. {plural(mine.total - mine.failed.length, "song")}, {size(mine.size)}</p>
  <p class="lead">Give the whole folder away</p>
  <p class="aside">On a USB stick, for example. It works on any computer, without this app: “Open me” is the present, “Song list” is for printing, and the songs lie in it for the phone or the car.</p>
  {#if mine.failed.length}<p class="problem">{plural(mine.failed.length, "song")} couldn't come along: {mine.failed.slice(0, 3).map((one) => one.title).join(", ")}{mine.failed.length > 3 ? " and more" : ""}. {mine.failed[0].why}</p>{/if}
  <div class="act row"><button class="big" onclick={() => show("page")}>See it open</button></div>
  <div class="row"><button class="key" onclick={() => show("folder")}>Show the folder</button><button class="key" onclick={() => show("list")}>Print the song list</button></div>
  <p class="aside low">It lies under your tree until you move the folder away.</p>
  <div class="row"><button class="link" onclick={again}>Wrap it for somebody else too</button><button class="link" onclick={() => { again(); onclose(); }}>Done</button></div>
{:else}
  <h2>A present</h2>
  <p class="meta">{card.title}{look ? `, ${plural(look.songs, "song")}` : ""}{look && look.all > look.songs ? `. ${look.all - look.songs === 1 ? "1 song is" : `${look.all - look.songs} songs are`} not on this PC, so not in it.` : ""}</p>
  <div class="who">
    <label>For<input class="well" bind:value={words.to} bind:this={first} maxlength="40" placeholder="Their name" autocomplete="off" spellcheck="false"></label>
    <label>From<input class="well" bind:value={words.from} maxlength="40" placeholder="Your name" autocomplete="off" spellcheck="false"></label>
  </div>
  <label>A few words<textarea class="well" bind:value={words.message} maxlength="1000" rows="3" placeholder="They read this when it opens"></textarea></label>
  <div class="papers" role="group" aria-label="Wrapping paper">
    {#each Object.entries(PAPER_NAMES) as [name, title] (name)}
      <button aria-pressed={words.paper === name} {title} aria-label={title} onclick={() => (words.paper = name)}><img src={littleGift(name)} alt="" draggable="false"></button>
    {/each}
  </div>
  <div class="kind">
    <div class="seg" role="group" aria-label="The songs as">
      <button aria-pressed={words.format === "mp3"} onclick={() => (words.format = "mp3")}>mp3</button>
      <button aria-pressed={words.format === "original"} onclick={() => (words.format = "original")}>Original</button>
    </div>
    <small>{words.format === "mp3" ? "Plays everywhere, also in old cars." : "Exactly your files. Older players may not know them."}{look ? ` About ${size(words.format === "mp3" ? look.size_mp3 : look.size)}.` : ""}</small>
  </div>
  {#if look?.cloud}<p class="aside">{plural(look.cloud, "song")} of it {look.cloud === 1 ? "is" : "are"} only in the cloud and come down first. That can take a while.</p>{/if}
  {#if problem}<p class="problem" role="alert">{problem}</p>{/if}
  <div class="act row"><button class="big" disabled={busy || other || !look?.songs} onclick={wrap}>{other ? "One at a time" : "Wrap it"}</button><button class="link" onclick={onclose}>Never mind</button></div>
{/if}

<style>
  h2 { font: 400 40px/1.05 var(--font-display); padding-right: 70px; }
  .meta, .aside, small, label { color: var(--night); }
  .meta, .aside { font-size: 14px; }
  .lead { font-weight: 800; margin: 14px 0 4px; }
  .who { display: grid; grid-template-columns: 1fr 1fr; gap: 12px; margin: 12px 0 8px; }
  label { font-size: 13px; font-weight: 700; display: grid; gap: 3px; }
  .well { padding: 8px 12px; background: rgba(8, 9, 38, .85); border-color: #343c7c; font-size: 16px; }
  textarea { font: 600 15px/1.4 var(--font-body); color: var(--ink); resize: none; user-select: text; }
  .papers { display: flex; gap: 10px; margin: 12px 0 10px; }
  .papers button { border: 3px solid transparent; background: rgba(201, 205, 240, .1); border-radius: 12px; padding: 5px 7px 7px; cursor: pointer; transition: transform var(--quick); }
  .papers button:hover { transform: translateY(-2px); }
  .papers button[aria-pressed="true"] { border-color: var(--accent); background: rgba(201, 205, 240, .18); }
  .papers img { width: 60px; height: 60px; display: block; }
  .kind { display: flex; gap: 12px; align-items: center; }
  .kind .seg { flex: none; background: #0a0c2c; }
  .kind .seg button { padding: 5px 12px; font-size: 14px; }
  .kind .seg [aria-pressed="true"] { background: #343c7c; }
  .kind small { font-size: 13px; line-height: 1.3; }
  .act { margin-top: 14px; flex: none; }
  .act .big { min-width: 170px; padding: 10px 20px 12px; font-size: 26px; }
  .row { display: flex; gap: 14px; align-items: center; padding-bottom: 8px; flex: none; }
  .low { margin-top: 8px; }
  .link { border: 0; background: none; cursor: pointer; padding: 1px 0; font-weight: 700; font-size: 14px; color: var(--sky); }
  .link:hover { text-decoration: underline; }
  @media (max-height: 720px) { h2 { font-size: 34px; } .papers { margin: 8px 0; } .papers img { width: 48px; height: 48px; } .who { margin: 8px 0 6px; } }
</style>
