<script>
  // While songs are sent, a little phone stands on the forest path. For each song that arrives, a mushroom tosses a
  // record into it, and its screen fills up. When the real phone goes quiet, this one falls asleep.
  import PixelPhone from "./PixelPhone.svelte";
  import { app } from "./state.svelte.js";

  let { floor, bottom } = $props();
  const now = $derived(app.sending);
  const filled = $derived(now.total ? Math.round((now.sent / now.total) * 13) : now.renamed.length ? 13 : 0);
  const colours = ["var(--accent)", "var(--sky)", "var(--good)", "var(--handle)"];

  let here = $state(false);
  let phone = $state();
  let records = $state([]);
  let counted = 0;

  // It stays a moment after the last song, so its happy face is seen.
  $effect(() => {
    if (now.state === "sending") { here = true; return; }
    if (!here) return;
    const timer = setTimeout(() => (here = false), now.problem ? 9000 : 5000);
    return () => clearTimeout(timer);
  });

  function play(element, name, ms) {
    element.classList.remove(name);
    void element.offsetWidth;
    element.classList.add(name);
    setTimeout(() => element.classList.remove(name), ms);
  }

  $effect(() => {
    const sent = now.sent;
    const fresh = sent > counted;
    counted = sent;
    if (!fresh || !phone || !floor || app.settings?.reduce_motion) return;
    const target = phone.getBoundingClientRect();
    const walkers = [...floor.querySelectorAll(".mush")];
    const thrower = walkers[Math.floor(Math.random() * walkers.length)];
    const from = thrower?.getBoundingClientRect();
    if (thrower) play(thrower, "hopping", 600);
    const dx = Math.round(from ? from.left + 6 - target.left - 4 : -target.left);   // with no mushroom about, it rolls in from the left
    const dy = Math.round(from ? from.top - 12 - target.top : 20);
    records.push({ id: sent, dx, dy, high: Math.min(dy, 0) - 46, colour: colours[sent % 4] });
    if (records.length > 6) records.shift();
    setTimeout(() => {
      records = records.filter((record) => record.id !== sent);
      if (phone) play(phone, "gulp", 260);
    }, 760);
  });
</script>

{#if here}
  <div class="phone" bind:this={phone} style:bottom="{bottom}px" class:asleep={now.state === "done" && now.problem} class:happy={now.state === "done" && !now.problem && (now.sent || now.renamed.length)}>
    <PixelPhone level={filled} face={now.state !== "done" ? "awake" : now.problem ? "shut" : now.sent || now.renamed.length ? "glad" : "awake"} />
    <b class="z">z</b>
    {#each records as record (record.id)}
      <span class="toss" style:--dx="{record.dx}px"><svg class="record" style:--dy="{record.dy}px" style:--high="{record.high}px" viewBox="0 0 10 10" width="20" height="20" fill={record.colour}><path d="M0 0h10v10H0z"/><path fill="var(--edge)" d="M3 2h4v1h1v4H7v1H3V7H2V3h1z"/><path d="M4 4h2v2H4z"/><path fill="var(--ink)" d="M0 0h10v1H0z"/></svg></span>
    {/each}
  </div>
{/if}

<style>
  .phone { position: absolute; right: 13%; width: 28px; height: 46px; animation: rise 520ms cubic-bezier(.3, 1.4, .5, 1); transform-origin: 50% 100%; }
  @keyframes rise { from { transform: translateY(40px) scaleY(.3); opacity: 0; } }
  .phone:global(.gulp) { animation: gulp 260ms ease-out; }
  @keyframes gulp { 35% { transform: scale(1.16, .88); } 70% { transform: scale(.95, 1.06); } }
  .phone.happy { animation: hooray 640ms cubic-bezier(.3, .7, .4, 1) 800ms 2; }   /* once the last record is in */
  @keyframes hooray { 18% { transform: scale(1.12, .86); } 48% { transform: translateY(-16px) rotate(6deg); } 78% { transform: scale(1.08, .92); } }
  .z { position: absolute; left: 26px; bottom: 34px; font: 400 20px/1 var(--font-display); color: var(--ink); opacity: 0; }
  .asleep .z { animation: doze 2.1s ease-out infinite; }
  @keyframes doze { 0% { transform: scale(.5); opacity: 0; } 20% { opacity: .95; } 100% { transform: translate(4px, -26px) scale(1.15); opacity: 0; } }
  /* The record's way is a real throw: steady sideways, up and then faster and faster down. */
  .toss { position: absolute; left: 4px; top: 0; animation: across 760ms linear both; }
  .record { animation: over 760ms both; }
  @keyframes across { from { transform: translateX(var(--dx)); } to { transform: none; } }
  @keyframes over {
    0% { transform: translateY(var(--dy)) rotate(0); animation-timing-function: cubic-bezier(.2, .6, .5, 1); }
    50% { transform: translateY(var(--high)) rotate(180deg); animation-timing-function: cubic-bezier(.5, 0, .8, .4); }
    92% { transform: translateY(2px) rotate(345deg) scale(.7); opacity: 1; }
    100% { transform: translateY(10px) rotate(360deg) scale(.3); opacity: 0; }
  }
  :global(.calm) .phone, :global(.calm) .asleep .z { animation: none; }
</style>
