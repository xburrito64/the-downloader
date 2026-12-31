<script>
  // Version 1: a village of mushroom houses at night. Each group lives in one; a click walks up to it.
  import { untrack } from "svelte";
  import { GROUPS, doing } from "./desk.svelte.js";
  import { HOUSE, house, ledge } from "./art.js";
  import Rows from "./Rows.svelte";

  let { memory } = $props();
  let open = $state(untrack(() => memory.group));
  const at = $derived(GROUPS.findIndex((group) => group.id === open));
  const group = $derived(GROUPS[at]);
  let panel = $state();

  function go(id) {
    memory.group = open = id;
    if (panel) panel.scrollTop = 0;
  }
  function keys(event) {
    if (!open || event.target.closest?.("input")) return;
    if (event.key === "Escape") go("");
  }
  const w = HOUSE.w * 3, h = HOUSE.h * 3;
</script>

<svelte:window onkeydown={keys} />

<div class="place" class:inside={open}>
  <div class="stars" aria-hidden="true"></div>
  <header>
    {#if open}<button class="back" onclick={() => go("")}><i></i>The village</button>{/if}
    <h1>{open ? group.name : "Settings"}</h1>
    <p>{open ? group.about : "Everybody here looks after something."}</p>
  </header>

  <div class="street" style:--n={GROUPS.length}>
    {#each GROUPS as one, i (one.id)}
      {@const now = doing(one.id)}
      <button class="home" class:here={open === one.id} style:--i={i} style:--tone={one.tone} style:--w="{w}px" style:--h="{h}px"
        aria-label="{one.name}: {now.text}" aria-pressed={open === one.id} onclick={() => go(open === one.id ? "" : one.id)}>
        <span class="shine" class:dark={now.dark}></span>
        <img class="ledge" src={ledge()} alt="" draggable="false">
        <img src={house(one.id, !now.dark)} alt="" draggable="false">
        {#if one.id === "youtube"}<span class="smoke"><i></i><i></i><i></i></span>{/if}
        {#if now.loud}<b class="call">!</b>{/if}
        <span class="sign"><b>{one.name}</b><em class:loud={now.loud}>{now.text}</em></span>
      </button>
    {/each}
  </div>

  {#if open}
    {#key open}<section class="room" bind:this={panel} style:--tone={group.tone}><Rows {group} /></section>{/key}
  {/if}
</div>

<style>
  .place { position: absolute; inset: 0; overflow: hidden; --words: #f4f1ff; --quiet: #b9bfec; --hole: #080a26; --lift: #2f3778; --line: rgba(150, 160, 240, .17); --drop: #05061a; }
  .stars { position: absolute; inset: 0; background: linear-gradient(to bottom, rgba(9, 10, 42, .82), rgba(14, 14, 58, .5) 60%, rgba(12, 14, 50, .35)); }
  header { position: absolute; left: 30px; right: 30px; top: 20px; display: flex; align-items: baseline; gap: 16px; }
  h1 { font: 400 42px/1 var(--font-display); letter-spacing: .5px; }
  header p { color: var(--quiet); }
  .back { align-self: center; display: flex; align-items: center; gap: 9px; border: 0; cursor: pointer; border-radius: var(--r-s); background: var(--lift); padding: 7px 14px 8px 12px; font-weight: 800; font-size: 14px; box-shadow: 0 3px 0 var(--drop); }
  .back:hover { background: #3c4694; }
  .back i { width: 8px; height: 8px; border: solid var(--ink); border-width: 0 0 3px 3px; transform: rotate(45deg); }

  /* The street: the houses stand on the forest's path. Inside, they shrink to a row above the room, and the one that is open steps forward. */
  .street { position: absolute; left: 24px; right: 24px; top: 0; bottom: 0; pointer-events: none; }
  .home { --x: calc((100% / var(--n)) * (var(--i) + .5)); pointer-events: auto; position: absolute; left: var(--x); bottom: 58px; width: var(--w); height: var(--h); margin-left: calc(var(--w) / -2); padding: 0; border: 0; background: none; cursor: pointer;
    transform-origin: 50% 100%; transition: transform 560ms cubic-bezier(.3, 1.2, .5, 1), left 560ms cubic-bezier(.4, 0, .2, 1), bottom 560ms cubic-bezier(.4, 0, .2, 1), filter 300ms; }
  .home:nth-child(even) { bottom: 72px; }
  .home img { position: relative; width: 100%; height: 100%; display: block; image-rendering: pixelated; transform-origin: 50% 100%; transition: transform 380ms var(--spring); }
  .home:hover img { transform: scale(1.05, .96) translateY(1px); }
  .home:active img { transform: scale(1.1, .88); transition-duration: 80ms; }
  .shine { position: absolute; left: -22%; right: -22%; bottom: -10%; height: 78%; background: radial-gradient(closest-side, color-mix(in srgb, var(--tone) 50%, transparent), transparent); opacity: .6; transition: opacity 240ms; }
  .home:hover .shine { opacity: 1; } .shine.dark { opacity: .12; }
  .sign { position: absolute; left: 50%; bottom: calc(100% + 8px); transform: translateX(-50%); display: grid; justify-items: center; white-space: nowrap; transition: opacity 200ms; }
  .sign b { font: 400 27px/1.05 var(--font-display); letter-spacing: .3px; color: var(--tone); text-shadow: 0 2px 0 #0a0b26; }
  .sign em { font-style: normal; font-size: 13.500px; font-weight: 700; color: #d8dbf8; text-shadow: 0 1px 0 #0a0b26, 0 0 6px #0a0b26; }
  .sign em.loud { color: #1a0d12; background: var(--tone); border-radius: 6px; padding: 0 8px; text-shadow: none; margin-top: 2px; }
  .call { position: absolute; right: 14%; top: 12%; width: 26px; height: 26px; border-radius: 8px; background: var(--ink); color: #1a0d12; font: 400 24px/26px var(--font-display); animation: nod 1.8s ease-in-out infinite; }
  @keyframes nod { 0%, 70%, 100% { transform: none; } 80% { transform: translateY(-6px) rotate(-6deg); } 90% { transform: translateY(-2px) rotate(5deg); } }
  .smoke i { position: absolute; left: 77%; top: 14%; width: 9px; height: 9px; background: #cdd2f2; opacity: 0; animation: puff 5s linear infinite; }
  .smoke i:nth-child(2) { animation-delay: 1.7s; } .smoke i:nth-child(3) { animation-delay: 3.4s; }
  @keyframes puff { 0% { opacity: 0; transform: none; } 12% { opacity: .5; } 100% { opacity: 0; transform: translate(16px, -54px) scale(1.7); } }

  .home .ledge { position: absolute; left: 0; top: calc(100% - 9px); height: auto; opacity: 0; transition: opacity 300ms; }
  .inside .home .ledge { opacity: 1; }
  .inside .home { transform: scale(.44); bottom: calc(58px + (4 - var(--i)) * 92px); left: 62px; }
  .inside .home .sign, .inside .home .call { opacity: 0; }
  .inside .home:not(.here) { filter: saturate(.75) brightness(.72); }
  .inside .home:not(.here):hover { filter: none; }
  .inside .home.here { transform: scale(.62); left: 74px; z-index: 1; }
  .room { position: absolute; left: 172px; right: 26px; top: 84px; max-height: calc(100% - 118px); overflow-y: auto; padding: 18px 26px 16px; background: rgba(16, 18, 62, .93); border-radius: var(--r-l); box-shadow: inset 0 0 0 2px rgba(150, 160, 240, .22), inset 6px 0 0 var(--tone), 0 6px 0 var(--drop); animation: enter 420ms cubic-bezier(.2, .9, .3, 1); }
  .room::-webkit-scrollbar-thumb { background: color-mix(in srgb, var(--tone) 65%, #1a1c4e); border-color: transparent; background-clip: padding-box; }
  @keyframes enter { from { opacity: 0; transform: translateX(-26px) scale(.97); } }
  @media (max-height: 660px) { .inside .home { bottom: calc(40px + (4 - var(--i)) * 82px); transform: scale(.38); } }
</style>
