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
    pick = Object.fromEntries(answer.shelves.map((shelf) => [shelf.title, !shelf.new && shelf.count > 0]));
  }
  $effect(() => { untrack(() => look()); });

  const open = $derived((found?.shelves ?? []).filter((shelf) => shelf.count));
  const whole = $derived((found?.shelves ?? []).filter((shelf) => !shelf.count && !shelf.late).length);
  const late = $derived(sending ? 0 : found?.late ?? 0);
  const chosen = $derived(open.filter((shelf) => pick[shelf.title]));
  const count = $derived(chosen.reduce((sum, shelf) => sum + shelf.count, 0));
  const cloud = $derived(chosen.reduce((sum, shelf) => sum + shelf.cloud, 0));
  const now = $derived(app.sending);
  const sending = $derived(now.state === "sending");
  const rest = $derived(now.total - now.sent - now.late - now.stayed.length);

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
    <div class="top">
      <div>
        <h2 id="phone-title">{!seen ? "To the phone" : sending ? "Sending" : now.problem ? "The phone went quiet" : now.sent && !rest ? "On your phone" : now.sent ? "Stopped" : "Nothing was sent"}</h2>
        <p class="for">
          {#if seen}{now.sent} of {plural(now.total, "song")} {now.sent === 1 ? "has" : "have"} arrived on <b>{now.phone}</b>.
          {:else if found?.phone}Songs from your music folder that are not on <b>{found.phone}</b> yet.{/if}
        </p>
      </div>
      <button class="key" onclick={close}>Close</button>
    </div>

    {#if seen}
      <div class="bar" role="progressbar" aria-valuenow={now.sent} aria-valuemin="0" aria-valuemax={now.total} aria-label="Songs that have arrived"><i style:width="{now.total ? (now.sent / now.total) * 100 : 0}%"></i></div>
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
              <span class="what"><b>{shelf.title}</b><small>{plural(shelf.count, "song")}{shelf.new ? "" : " to send"}</small></span>
              <svg class="arrow" viewBox="0 0 32 20" aria-label="goes to"><path d="M0 8h20V2h4v4h4v2h4v4h-4v2h-4v4h-4v-6H0z"/></svg>
              <span class="what"><b>{shelf.to}</b><small class:new={shelf.new}>{shelf.new ? "New folder" : `${shelf.there} already there`}</small></span>
            </button>
          </li>
        {/each}
      </ul>
      {#if late}{@render waiting(late)}{/if}
      {#if whole}<p class="for">{plural(whole, "folder")} {whole === 1 ? "is" : "are"} complete on the phone.</p>{/if}
      <div class="end">
        <span class="for">{cloud ? `${cloud} of them ${cloud === 1 ? "comes" : "come"} out of the cloud first, so this takes longer. ` : ""}The app can't delete anything on the phone, so look before you send.</span>
        <button class="big" onclick={go} disabled={!count || busy}>{busy ? "Starting" : `Send ${count || ""}`}</button>
      </div>
    {/if}
  </div>
</div>
