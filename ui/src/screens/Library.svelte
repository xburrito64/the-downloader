<script>
  import { api, windowApi } from "../lib/api.js";
  import { app, attempt, countPhone, notify, saveSettings } from "../lib/state.svelte.js";
  import JobRow from "../lib/JobRow.svelte";
  import VirtualGrid from "../lib/VirtualGrid.svelte";

  const PAGE = 60;
  let search = $state("");
  let only = $state(app.libraryOnly);            // "" = everything, "failed" = what didn't download, "gone" = files that are gone
  let failed = $state(app.libraryOnly ? 1 : 0);   // until it was counted; how many in the whole Library didn't download
  let gone = $state(0);             // how many files are neither where they were saved, nor in the music folder, nor on the phone
  app.libraryOnly = "";
  let entries = $state([]);
  let complete = $state(false);   // true once the last page has been loaded
  let loading = false;
  let loaded = $state(false);
  let request = 0;                // answers to an older search are thrown away

  async function load(reset) {
    if (loading && !reset) return;
    if (!reset && complete) return;
    const mine = ++request;
    loading = true;
    const page = await attempt(() => api.history(search.trim(), reset ? 0 : entries.length, PAGE, only));
    if (mine !== request) return;
    loading = false;
    loaded = true;
    if (!page) return;
    entries = reset ? page : [...entries, ...page];
    complete = page.length < PAGE;
  }

  // The notice counts the whole Library, not only the part loaded so far.
  async function countFailed() {
    const answer = await api.failedCount().catch(() => null);
    if (answer) ({ count: failed, gone } = answer);
  }
  $effect(() => {
    app.historyVersion;
    countFailed();
  });
  $effect(() => { if ((only === "failed" && !failed) || (only === "gone" && !gone)) only = ""; });

  let fetching = $state(false);
  async function getAllAgain() {
    fetching = true;
    let started = 0;
    const all = (await attempt(() => api.history("", 0, 500, "gone"))) ?? [];
    for (const job of all) if (await attempt(() => api.job(job.id, "again"))) started++;
    fetching = false;
    if (started) notify(`Getting ${started === 1 ? "1 song" : `${started} songs`} again. They are in the queue.`, "good");
  }

  // Files that are gone from the download folder were most likely moved. The app only has to know where to.
  async function chooseMusic() {
    const folder = await windowApi()?.choose_folder();
    if (folder && (await attempt(() => saveSettings({ music_dir: folder })))) notify("Looking through your music folder.", "good");
  }

  // The phone comes and goes while the app is open.
  $effect(() => { countPhone(); });

  // Reload when the search text settles, and whenever a download finishes.
  let timer = 0;
  $effect(() => {
    search;
    only;
    app.historyVersion;
    clearTimeout(timer);
    timer = setTimeout(() => load(true), 220);
    return () => clearTimeout(timer);
  });

  async function forget(job) {
    const done = await attempt(() => api.forget(job.id));
    if (done) entries = entries.filter((entry) => entry.id !== job.id);
    if (done) countFailed();
  }
</script>

<div class="screen" class:open={loaded && !entries.length}>
  <div class="head">
    <h1>Library</h1>
    {#if app.putAway?.count}<button class="key put" onclick={() => (app.putAwayOpen = true)}
      title="Move finished songs into your music folder">Put away {app.putAway.count}</button>{/if}
    {#if app.sending.state === "sending"}<button class="key" onclick={() => (app.phoneOpen = true)}>Sending {app.sending.sent} of {app.sending.total}</button>
    {:else if app.phone?.phones.length}<button class="key" class:put={app.phone.count} onclick={() => (app.phoneOpen = true)}
      title="Send songs from your music folder to {app.phone.phone}">To the phone {app.phone.count || ""}</button>{/if}
    <input class="well find" type="search" placeholder="Search title or artist" aria-label="Search the library" spellcheck="false" bind:value={search}>
  </div>

  {#if failed}
    <div class="problems" role="status">
      <b>{failed === 1 ? "1 didn't download" : `${failed} didn't download`}</b>
      <span class="seg" role="group" aria-label="Which downloads to show">
        <button aria-pressed={only !== "failed"} onclick={() => (only = "")}>All</button>
        <button aria-pressed={only === "failed"} onclick={() => (only = "failed")}>Only these</button>
      </span>
    </div>
  {/if}
  {#if gone}
    <div class="problems gone" role="status">
      <span class="what">
        <b>{gone === 1 ? "1 file is gone" : `${gone} files are gone`}</b>
        <small>{app.settings.music_dir ? "Not in the download folder, your music folder or on your phone." : "Did you move them? Show the app your music folder, and it finds them there."}</small>
      </span>
      <span class="seg" role="group" aria-label="Which files to show">
        <button aria-pressed={only !== "gone"} onclick={() => (only = "")}>All</button>
        <button aria-pressed={only === "gone"} onclick={() => (only = "gone")}>Only these</button>
      </span>
      {#if !app.settings.music_dir && windowApi()}<button class="key" onclick={chooseMusic}>Choose music folder</button>{/if}
      {#if only === "gone"}<button class="key" onclick={getAllAgain} disabled={fetching}>{fetching ? "Starting" : "Get all again"}</button>{/if}
    </div>
  {/if}

  {#if entries.length}
    <VirtualGrid items={entries} itemHeight={84} gap={10} onnearend={() => load(false)}>
      {#snippet cell(job)}
        <JobRow {job} onforget={forget} />
      {/snippet}
    </VirtualGrid>
  {:else if loaded}
    <p class="empty">
      {#if search.trim()}
        <strong>Nothing matches.</strong>
        {only === "gone" ? `None of the files that are gone has "${search.trim()}" in its title or artist.` : only === "failed" ? `None of the ones that didn't download has "${search.trim()}" in its title or artist.`
          : `No download has "${search.trim()}" in its title or artist.`}
      {:else}
        <strong>Nothing here yet.</strong>
        Everything you download is listed here, newest first.
      {/if}
    </p>
  {/if}
</div>

<svelte:window onfocus={countPhone} />

<style>
  .find { width: 300px; }
  /* The same notice as in the Queue, for everything in the Library. */
  .problems { display: flex; flex-wrap: wrap; align-items: center; gap: 8px 14px; margin-right: 10px; padding: 8px 10px 8px 16px;
    background: var(--edge); border-radius: var(--r-m); box-shadow: inset 4px 0 0 var(--rose); }
  .problems b { color: var(--rose); font: 400 24px/1 var(--font-display); margin-right: auto; }
  .problems .key { background: var(--raised); }
  /* A file that is gone may well be meant to be, so it is said calmly. */
  .gone { box-shadow: inset 4px 0 0 var(--sky); }
  .gone b { color: var(--sky); display: block; }
  .what { margin-right: auto; }
  .what small { font-size: 14px; color: var(--ink-soft); }
  .put { background: var(--accent); color: var(--accent-ink); }
</style>
