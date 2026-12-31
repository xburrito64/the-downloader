<script>
  // To the phone: send what is not there yet. Shows exactly what would be sent first, because the app cannot take it back.
  import { untrack } from "svelte";
  import "./folders.css";
  import { api } from "./api.js";
  import { app, attempt, countPhone } from "./state.svelte.js";
  import { plural } from "./format.js";

  let found = $state.raw(null);     // { phones, phone, shelves, count }
  let pick = $state({});            // folders that are to be sent
  let busy = $state(false);
  let seen = $state(app.sending.state === "sending");   // show how the sending goes, not the list

  async function look(phone = "") {
    const answer = await attempt(() => api.phoneMissing(phone));
    if (!answer) return close();
    found = answer;
    // What the phone already has is kept up to date. A folder it does not have is most likely not wanted there.
    pick = Object.fromEntries(answer.shelves.map((shelf) => [shelf.title, !shelf.new && Boolean(shelf.count || shelf.becomes || shelf.order || shelf.words || shelf.cover)]));
  }
  $effect(() => { untrack(() => look()); });

  const open = $derived((found?.shelves ?? []).filter((shelf) => shelf.count || shelf.becomes || shelf.order || shelf.words || shelf.cover));
  const whole = $derived((found?.shelves ?? []).filter((shelf) => !shelf.count && !shelf.late && !shelf.becomes && !shelf.order && !shelf.words && !shelf.cover).length);
  const late = $derived(sending ? 0 : found?.late ?? 0);
  const chosen = $derived(open.filter((shelf) => pick[shelf.title]));
  const count = $derived(chosen.reduce((sum, shelf) => sum + shelf.count, 0));
  const cloud = $derived(chosen.reduce((sum, shelf) => sum + shelf.cloud, 0));
  const now = $derived(app.sending);
  const sending = $derived(now.state === "sending");
  const rest = $derived(now.total - now.sent - now.late - now.stayed.length);
  const all = $derived(seen && now.state === "done" && !now.problem && !now.late && rest === 0 && !now.stayed.length && (now.sent > 0 || now.renamed.length > 0 || now.listed > 0 || now.covers > 0 || now.words[0] > 0));
  const singing = $derived(now.words[1] > 0 && now.sent >= now.total);   // the songs are there, the lyrics follow

  let closer = $state();
  $effect(() => closer?.focus());   // so Enter closes it too

  function close() {
    app.phoneOpen = false;
  }

  async function go() {
    busy = true;
    const answer = await attempt(() => api.phoneSend(found.phone, chosen.map((shelf) => shelf.title)));
    busy = false;
    if (answer) seen = true;
  }

  async function more() {
    found = null;
    seen = false;
    await look();
    countPhone();
  }
</script>

{#snippet waiting(number)}
  <p class="for"><b>{plural(number, "song")} {number === 1 ? "is" : "are"} still on the way.</b> Windows has {number === 1 ? "it" : "them"} and hands {number === 1 ? "it" : "them"} over once the phone answers. Turn its screen on if this takes long.</p>
{/snippet}

<svelte:window onkeydown={(event) => event.key === "Escape" && close()} />

<div class="backdrop folders" class:done={seen} role="presentation" onclick={(event) => event.target === event.currentTarget && close()}>
  <div class="panel" role="dialog" aria-modal="true" aria-labelledby="phone-title">
    {#if all}
    <div class="all" role="status">
      <svg class="stamp" viewBox="0 0 21 21" shape-rendering="crispEdges" aria-hidden="true">
        <path fill="var(--edge)" d="M6 1h9v1h2v1h1v1h1v2h1v10h-1v2h-1v1h-1v1h-2v1H6v-1H4v-1H3v-1H2v-2H1V6h1V4h1V3h1V2h2z"/>
        <path fill="var(--good)" d="M6 1h9v1h2v1h1v1h1v2h1v8h-1v2h-1v1h-1v1h-2v1H6v-1H4v-1H3v-1H2v-2H1V6h1V4h1V3h1V2h2z"/>
        <path fill="var(--edge)" d="M14 6h2v1h1v2h-1v1h-1v1h-1v1h-1v1h-1v1h-1v1H9v-1H8v-1H7v-1H6v-1H5V9h1V8h2v1h1v1h1v1h1v-1h1V9h1V8h1z"/>
      </svg>
      <h2 id="phone-title">All done!</h2>
      <p class="for">{#if now.sent}{now.sent === 1 ? "The song is" : `All ${now.sent} songs are`} on <b>{now.phone}</b> now.{:else}<b>{now.phone}</b> is up to date.{/if}</p>
      {#each now.renamed as folder (folder.is)}<small>{folder.was} is now called <b>{folder.is}</b></small>{/each}
      {#each now.kept as name (name)}<small>The phone kept the old name <b>{name}</b>. You can change it on the phone.</small>{/each}
      {#if now.words[0]}<small>{now.sent ? "With lyrics for" : "Lyrics came for"} {plural(now.words[0], "song")}. In Samsung Music, tap the <b>bottom left corner of the cover</b>.</small>{/if}
      {#if now.covers}<small>{now.covers === 1 ? "The playlist's cover is there too." : `${now.covers} playlist covers are there too.`}</small>{/if}
      {#if now.listed}<small>{now.listed === 1 ? "The playlist file is" : `${now.listed} playlist files are`} there too. In Samsung Music: <b>Settings, Manage playlists, Import playlists</b>.</small>{/if}
      <button class="big" bind:this={closer} onclick={close}>Close</button>
      <button class="again" onclick={more}>Send another folder</button>
    </div>
    {:else}
    <div class="top">
      <div>
        <h2 id="phone-title">{!seen ? "To the phone" : sending ? "Sending" : now.problem ? "The phone went quiet" : now.sent && !rest ? "On your phone" : now.sent || now.words[0] ? "Stopped" : "Nothing was sent"}</h2>
        <p class="for">
          {#if seen && singing}Lyrics for {now.words[0]} of {plural(now.words[1], "song")} have arrived on <b>{now.phone}</b>.
          {:else if seen}{now.sent} of {plural(now.total, "song")} {now.sent === 1 ? "has" : "have"} arrived on <b>{now.phone}</b>.
          {:else if found?.phone}What your music folder has and is not on <b>{found.phone}</b> yet.{/if}
        </p>
      </div>
      <button class="key" onclick={close}>Close</button>
    </div>

    {#if seen}
      {#if singing}<div class="bar" role="progressbar" aria-valuenow={now.words[0]} aria-valuemin="0" aria-valuemax={now.words[1]} aria-label="Lyrics that have arrived"><i style:width="{now.words[0] / now.words[1] * 100}%"></i></div>
      {:else if now.total}<div class="bar" role="progressbar" aria-valuenow={now.sent} aria-valuemin="0" aria-valuemax={now.total} aria-label="Songs that have arrived"><i style:width="{now.total ? (now.sent / now.total) * 100 : 0}%"></i></div>{/if}
      {#if !sending && now.late}
        {@render waiting(now.late)}
      {/if}
      {#if !sending && now.problem && rest > 0}
        <p class="for">{plural(rest, "song")} {rest === 1 ? "was" : "were"} not sent. Wake the phone up, then send the rest.</p>
      {/if}
      {#if now.stayed.length}
        <p class="for"><b>{plural(now.stayed.length, "song")} could not be sent:</b></p>
        <ul class="stayed">
          {#each now.stayed as song, i (i)}<li><b>{song.title}</b> {song.why}</li>{/each}
        </ul>
      {/if}
      {#each now.renamed as folder (folder.is)}<p class="for">{folder.was} is now called <b>{folder.is}</b>.</p>{/each}
      {#each now.kept as name (name)}<p class="for">The phone kept the old name <b>{name}</b>. You can change it on the phone.</p>{/each}
      <div class="end">
        <span class="for name">{sending ? now.title || "Waiting for the last ones to arrive" : ""}</span>
        {#if sending}<button class="key" onclick={() => attempt(api.phoneStop)}>Stop</button>
        {:else}<button class="key" onclick={more}>{rest > 0 ? "Send the rest" : now.late ? "Look again" : "Send more"}</button>{/if}
      </div>
    {:else if !found}
      <p class="for">Looking</p>
    {:else if !found.phone}
      <p class="for">No phone is connected. Turn it on and check that it shows up on the left in the Explorer, then open this again.</p>
    {:else if !open.length}
      {#if late}{@render waiting(late)}{:else}<p class="for">Everything in your music folder is on the phone.</p>{/if}
    {:else}
      {#if found.phones.length > 1}
        <span class="seg" role="group" aria-label="Which phone">
          {#each found.phones as phone (phone)}<button aria-pressed={phone === found.phone} onclick={() => look(phone)}>{phone}</button>{/each}
        </span>
      {/if}
      <ul>
        {#each open as shelf (shelf.title)}
          <li>
            <button class="shelf" class:off={!pick[shelf.title]} aria-pressed={Boolean(pick[shelf.title])} onclick={() => (pick[shelf.title] = !pick[shelf.title])}>
              <i class="tick"></i>
              <span class="what"><b>{shelf.title}</b><small>{shelf.count ? plural(shelf.count, "song") + (shelf.new ? "" : " to send") + (shelf.words ? `, lyrics for ${shelf.words}` : "") : shelf.words ? `Lyrics for ${plural(shelf.words, "song")}` : shelf.cover ? "The cover" : shelf.order ? "The playlist file" : "No new songs"}</small></span>
              <svg class="arrow" viewBox="0 0 32 20" aria-label="goes to"><path d="M0 8h20V2h4v4h4v2h4v4h-4v2h-4v4h-4v-6H0z"/></svg>
              <span class="what"><b>{shelf.to}</b><small class:new={shelf.new}>{shelf.new ? "New folder" : `${shelf.there} already there`}{#if shelf.becomes}, <b class="new">becomes {shelf.becomes.slice(shelf.becomes.lastIndexOf("["))}</b>{/if}</small></span>
            </button>
          </li>
        {/each}
      </ul>
      {#if late}{@render waiting(late)}{/if}
      {#if whole}<p class="for">{plural(whole, "folder")} {whole === 1 ? "is" : "are"} complete on the phone.</p>{/if}
      <div class="end">
        <span class="for">{cloud ? `${cloud} of them ${cloud === 1 ? "comes" : "come"} out of the cloud first, so this takes longer. ` : ""}{!chosen.length ? "Pick the folders that should go there." : count ? "The app can't delete anything on the phone, so look before you send." : chosen.some((shelf) => shelf.words) ? "Only the lyrics go there. The songs stay as they are." : chosen.some((shelf) => shelf.cover) ? "Only the cover goes there. The songs stay as they are." : chosen.some((shelf) => shelf.order) ? "Only the playlist file goes there. The songs stay as they are." : "Only the month in the name changes. The songs stay as they are."}</span>
        <button class="big" onclick={go} disabled={!chosen.length || busy}>{busy ? "Starting" : count || !chosen.length ? `Send ${count || ""}` : "Update"}</button>
      </div>
    {/if}
    {/if}
  </div>
</div>
