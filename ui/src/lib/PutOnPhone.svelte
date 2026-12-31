<script>
  // Under a lantern: the phone, and the button that puts this playlist on it. Each song that arrives is a firefly
  // that flies from the lantern into the phone, and its screen fills up.
  import { onMount } from "svelte";
  import PixelPhone from "./PixelPhone.svelte";
  import { api } from "./api.js";
  import { plural } from "./format.js";
  import { app, attempt } from "./state.svelte.js";

  let { id, card, fly, lantern } = $props();

  let found = $state.raw(null);       // { known, songs, phones }: what each connected phone has of it
  let which = $state("");
  let busy = $state(false);
  let looking = $state(false);
  let cell = $state();

  async function look() {
    looking = true;
    found = await api.playlistPhone(id).catch(() => found);
    looking = false;
  }
  onMount(look);

  const phone = $derived(found?.phones.find((one) => one.phone === which) ?? found?.phones[0]);
  const mine = $derived(app.phoneFor[id]);          // where this playlist was sent to since the app opened
  const round = $derived(mine && mine.phone === app.sending.phone ? app.sending.folders?.[mine.to] : null);
  const sending = $derived(app.sending.state === "sending" && round && round[0] < round[1] ? round : null);
  const words = $derived(app.sending.state === "sending" && !sending && mine?.phone === app.sending.phone && app.sending.words[0] < app.sending.words[1] ? app.sending.words : null);
  const elsewhere = $derived(app.sending.state === "sending" && phone && app.sending.phone !== phone.phone);
  const quiet = $derived(Boolean(round && app.sending.state === "done" && app.sending.problem && (phone?.count || phone?.late)));
  const stayed = $derived(round && app.sending.state === "done" ? app.sending.stayed : []);
  const whole = $derived(Boolean(phone && !phone.count && !phone.late && !phone.becomes && !phone.order && !phone.words && !phone.cover && phone.there));
  const face = $derived(sending || words ? "awake" : !phone || quiet ? "shut" : whole ? "glad" : "awake");
  const level = $derived.by(() => {
    if (sending) return Math.round(13 * sending[0] / sending[1]);
    if (!phone) return 0;
    const all = phone.there + phone.count;
    return all ? Math.round(13 * phone.there / all) : 0;
  });

  // Look again when songs came in, and when the sending is over.
  let first = true;
  $effect(() => {
    card.have; card.waiting; app.sending.state;
    if (first) { first = false; return; }
    const timer = setTimeout(look, 400);
    return () => clearTimeout(timer);
  });

  let counted = -1;
  $effect(() => {
    const now = round?.[0] ?? 0;
    const more = counted >= 0 && now > counted;
    counted = now;
    if (!more || !cell || !lantern()) return;
    const middle = (element) => {
      const box = element.getBoundingClientRect();
      return { x: box.left + box.width / 2, y: box.top + box.height / 2 };
    };
    fly(middle(lantern()), middle(cell)).then(() => {
      if (!cell) return;
      cell.classList.remove("gulp");
      void cell.offsetWidth;
      cell.classList.add("gulp");
    });
  });

  async function send() {
    busy = true;
    const to = phone.to;
    app.phoneFor[id] = { phone: phone.phone, to };
    const now = await attempt(() => api.playlistToPhone(id, phone.phone));
    if (now && app.sending.state !== "sending") app.sending = now;
    busy = false;
    if (!now) look();
  }
</script>

{#if found?.known && found.songs}
  <div class="handy">
    <span class="cell" class:glad={whole} bind:this={cell}><PixelPhone {level} {face} scale={3} light="#ffd98a" />{#if face === "shut"}<b class="z">z</b>{/if}</span>
    <div class="say" aria-live="polite">
      {#if sending}
        <b>Going to your phone</b>
        <small>{sending[0]} of {plural(sending[1], "song")} arrived</small>
        <button class="link" onclick={() => attempt(api.phoneStop)}>Stop</button>
      {:else if words}
        <b>Now the lyrics</b>
        <small>{words[0]} of {words[1]} arrived</small>
        <button class="link" onclick={() => attempt(api.phoneStop)}>Stop</button>
      {:else if !phone}
        <b>Your phone is not connected</b>
        <small>Turn it on. It should show up on the left in the Explorer.</small>
        <button class="link" disabled={looking} onclick={look}>{looking ? "Looking" : "Look again"}</button>
      {:else}
        {#if found.phones.length > 1}
          <span class="pick" role="group" aria-label="Which phone">
            {#each found.phones as one (one.phone)}<button class="link" class:on={one === phone} aria-pressed={one === phone} onclick={() => (which = one.phone)}>{one.phone}</button>{/each}
          </span>
        {/if}
        {#if quiet}<b>Your phone went quiet</b>{/if}
        {#if phone.count || phone.becomes || phone.order || phone.words || phone.cover}
          <button class="key" disabled={busy || elsewhere} onclick={send}>{busy ? "Starting" : !phone.count ? (phone.words ? "Send the lyrics" : phone.becomes ? "Update the month" : phone.cover ? "Send the cover" : "Send the playlist file") : quiet ? "Send the rest" : "Put on my phone"}</button>
          <small>
            {#if !phone.count && phone.words}The songs are there. Lyrics for {plural(phone.words, "song")} are new.
            {:else if !phone.count && !phone.becomes && phone.cover}The songs are there. The playlist's cover is new.
            {:else if !phone.count && !phone.becomes}The songs are there. The file tells the phone their order.
            {:else if !phone.count}{phone.to} becomes {phone.becomes.slice(phone.becomes.lastIndexOf("["))}.
            {:else if phone.new}{plural(phone.count, "song")}, into a new folder: <em>{phone.to}</em>
            {:else}{phone.there ? `${phone.count} more ${phone.count === 1 ? "song" : "songs"}` : plural(phone.count, "song")}, into <em>{phone.to}</em>{/if}
            {#if phone.cloud}<br>{phone.cloud === phone.count ? "They come" : `${phone.cloud} of them ${phone.cloud === 1 ? "comes" : "come"}`} out of the cloud first, so it takes longer.{/if}
          </small>
        {:else if whole}
          <b>On your phone</b>
          <small>{phone.there === 1 ? "The song is" : `All ${phone.there} songs are`} in <em>{phone.to}</em></small>
          {#if mine && app.sending.listed}<small>Its playlist file too. In Samsung Music: Settings, Manage playlists, Import playlists.</small>{/if}
        {/if}
        {#if phone.late && !phone.count && !phone.becomes && !phone.order && !phone.words && !phone.cover}
          <b>Almost there</b>
          <small>{plural(phone.late, "song")} {phone.late === 1 ? "is" : "are"} still on the way. Turn the phone's screen on if it takes long.</small>
          <button class="link" disabled={looking} onclick={look}>{looking ? "Looking" : "Look again"}</button>
        {:else if phone.late}<small>{plural(phone.late, "song")} {phone.late === 1 ? "is" : "are"} still on the way. Turn the phone's screen on if it takes long.</small>{/if}
        {#if stayed.length}<small title={stayed.map((song) => `${song.title}: ${song.why}`).join("\n")}>{plural(stayed.length, "song")} could not be sent. {stayed[0].why}</small>{/if}
      {/if}
    </div>
  </div>
{/if}

<style>
  .handy { display: grid; grid-template-columns: 42px minmax(0, 1fr); gap: 14px; align-items: center; width: 100%; max-width: 290px; animation: rise 460ms cubic-bezier(.3, 1.4, .5, 1); }
  @keyframes rise { from { transform: translateY(26px); opacity: 0; } }
  .cell { position: relative; width: 42px; height: 69px; transform-origin: 50% 100%; }
  .cell:global(.gulp) { animation: gulp 260ms ease-out; }
  @keyframes gulp { 35% { transform: scale(1.16, .88); } 70% { transform: scale(.95, 1.06); } }
  .cell.glad { animation: hooray 640ms cubic-bezier(.3, .7, .4, 1) 300ms; }
  @keyframes hooray { 18% { transform: scale(1.12, .86); } 48% { transform: translateY(-14px) rotate(6deg); } 78% { transform: scale(1.08, .92); } }
  .z { position: absolute; left: 40px; top: -14px; font: 400 20px/1 var(--font-display); color: var(--night); }
  .say { display: grid; gap: 3px; justify-items: start; min-width: 0; }
  b { font-weight: 800; }
  small { font-size: 13px; line-height: 1.3; color: var(--night); overflow-wrap: anywhere; }
  em { font-style: normal; font-weight: 800; color: var(--ink); }
  .key { margin-bottom: 5px; }
  .link { border: 0; background: none; cursor: pointer; padding: 1px 0; font-weight: 700; font-size: 13px; color: var(--sky); border-radius: 5px; }
  .link:hover { text-decoration: underline; }
  .pick { display: flex; flex-wrap: wrap; gap: 2px 12px; }
  .pick .link:not(.on) { color: var(--night); }
  :global(.calm) .handy, :global(.calm) .cell { animation: none !important; }
</style>
