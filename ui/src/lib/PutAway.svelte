<script>
  // Put away: move finished songs from the download folder into the music folder. Shows where each folder goes first.
  import { untrack } from "svelte";
  import "./folders.css";
  import { api } from "./api.js";
  import { app, attempt, countPutAway } from "./state.svelte.js";
  import { plural } from "./format.js";

  let groups = $state.raw(null);
  let skip = $state({});            // folders that are to stay
  let busy = $state(false);
  let result = $state.raw(null);    // { moved, stayed } after it is done
  let back = $state(false);         // it was taken back

  $effect(() => {
    untrack(() => attempt(api.putAwayWaiting).then((answer) => (answer ? (groups = answer.groups.filter((group) => group.count || group.stuck)) : close())));
  });
  const chosen = $derived((groups ?? []).filter((group) => !skip[group.id]));
  const stuck = $derived((groups ?? []).reduce((sum, group) => sum + group.stuck, 0));
  const count = $derived(chosen.reduce((sum, group) => sum + group.count, 0));

  function close() {
    app.putAwayOpen = false;
  }

  function toPhone() {
    close();
    app.phoneOpen = true;
  }

  async function go() {
    busy = true;
    const answer = await attempt(() => api.putAway(chosen.map((group) => group.id)));
    busy = false;
    if (!answer) return;
    result = answer;
    if (answer.moved) app.carrying++;
    countPutAway();
  }

  async function undo() {
    busy = true;
    const answer = await attempt(api.putAwayUndo);
    busy = false;
    if (!answer) return;
    result = answer;
    back = true;
    countPutAway();
  }
</script>

<svelte:window onkeydown={(event) => event.key === "Escape" && close()} />

<div class="backdrop folders" class:done={result} role="presentation" onclick={(event) => event.target === event.currentTarget && close()}>
  <div class="panel" role="dialog" aria-modal="true" aria-labelledby="away-title">
    <div class="top">
      <div>
        <h2 id="away-title">{!result ? "Put away" : back ? "Back where they were" : result.moved ? (result.stayed.length ? "Put away" : "All put away") : "Nothing was moved"}</h2>
        <p class="for">
          {#if !result}From the download folder into <b title={app.settings.music_dir}>{app.settings.music_dir.split(/[\\/]/).pop()}</b>, your music folder.
          {:else if result.moved}{plural(result.moved, "song")} {result.moved === 1 ? "is" : "are"} {back ? "in the download folder again" : "in your music folder now"}.{/if}
        </p>
      </div>
      <button class="key" onclick={close}>Close</button>
    </div>

    {#if result}
      {#if result.renamed?.length && !back}
        <ul class="stayed">
          {#each result.renamed as folder (folder.is)}<li>{folder.was} is now called <b>{folder.is}</b></li>{/each}
        </ul>
      {/if}
      {#if result.stayed.length}
        <p class="for"><b>{plural(result.stayed.length, "song")} stayed where {result.stayed.length === 1 ? "it is" : "they are"}:</b></p>
        <ul class="stayed">
          {#each result.stayed as song, i (i)}<li><b>{song.title}</b> {song.why}</li>{/each}
        </ul>
      {/if}
      {#if result.moved && !back}
        <div class="end">
          <span class="for">Not what you wanted?</span>
          <button class="key" onclick={undo} disabled={busy}>Take them back</button>
          {#if app.phone?.phones.length}<button class="key go" onclick={toPhone} disabled={busy}>To the phone</button>{/if}
        </div>
      {/if}
    {:else if !groups}
      <p class="for">Looking</p>
    {:else if !groups.length}
      <p class="for">Nothing is waiting. Everything is where it belongs.</p>
    {:else}
      <ul>
        {#each groups as group (group.id)}
          <li>
            <button class="shelf" class:off={skip[group.id]} aria-pressed={!skip[group.id]} onclick={() => (skip[group.id] = !skip[group.id])}>
              <i class="tick"></i>
              <span class="what"><b>{group.title}</b><small>{plural(group.count, "song")}{#if group.stuck}, {group.stuck} stay{group.stuck === 1 ? "s" : ""}{/if}</small></span>
              <svg class="arrow" viewBox="0 0 32 20" aria-label="goes to"><path d="M0 8h20V2h4v4h4v2h4v4h-4v2h-4v4h-4v-6H0z"/></svg>
              <span class="what"><b>{group.to}</b><small class:new={group.new || group.becomes} title={group.becomes || null}>{group.new ? "New folder" : group.becomes ? `Becomes ${group.becomes.slice(group.becomes.lastIndexOf("["))}` : "Already there"}</small></span>
            </button>
          </li>
        {/each}
      </ul>
      <div class="end">
        <span class="for">{stuck ? `${stuck === 1 ? "1 song stays" : `${stuck} songs stay`}: your music folder has another file with that name.` : "Nothing in your music folder is ever replaced."}</span>
        <button class="big" onclick={go} disabled={!count || busy}>{busy ? "Moving" : `Put away ${count || ""}`}</button>
      </div>
    {/if}
  </div>
</div>
