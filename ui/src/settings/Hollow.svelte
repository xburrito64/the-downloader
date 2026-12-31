<script>
  // Version 2: a hollow tree by day, cut open. An animal lives in each room; the light goes on where you are.
  import { untrack } from "svelte";
  import squirrel from "../art/squirrel.png";
  import owl from "../art/owl.png";
  import fox from "../art/fox.png";
  import mascot from "../art/mascot.png";
  import { GROUPS, doing } from "./desk.svelte.js";
  import { bark, furniture, wisp } from "./art.js";
  import Rows from "./Rows.svelte";

  let { memory } = $props();
  const WHO = {
    songs: [squirrel, "I put everything where it belongs."], along: [wisp(), "A song needs company."], spotify: [owl, "I keep an eye on your playlists."],
    youtube: [fox, "Quick, but never greedy."], app: [mascot, "I look after all of us."],
  };
  let open = $state(untrack(() => memory.group || "songs"));
  let hops = $state(0);
  const at = $derived(GROUPS.findIndex((group) => group.id === open));
  const group = $derived(GROUPS[at]);

  function go(id) {
    memory.group = open = id;
    hops++;
  }
  function keys(event, i) {
    const step = { ArrowDown: 1, ArrowUp: -1 }[event.key];
    if (!step) return;
    event.preventDefault();
    const next = GROUPS[(i + step + GROUPS.length) % GROUPS.length].id;
    go(next);
    document.getElementById(`room-${next}`)?.focus();
  }
</script>

<div class="place" style:--tone={group.tone} style:--at={at}>
  <div class="trunk" style:background-image="url({bark()})">
    {#each GROUPS as one, i (one.id)}
      {@const now = doing(one.id)}
      <button id="room-{one.id}" class="den" class:lit={open === one.id} style:--tone={one.tone} aria-pressed={open === one.id} onclick={() => go(one.id)} onkeydown={(event) => keys(event, i)}>
        <span class="hole">
          <img class="things" src={furniture(one.id)} alt="" draggable="false">
          {#key open === one.id && hops}<img class="who" class:hop={open === one.id && hops} src={WHO[one.id][0]} alt="" draggable="false">{/key}
          <i class="gloom"></i>
        </span>
        <span class="name">{one.name}{#if now.loud}<b>!</b>{/if}</span>
      </button>
    {/each}
  </div>
  <div class="beam" aria-hidden="true"></div>

  <section class="room">
    {#key open}
      <header>
        <h1>{group.name}</h1>
        <p class="says">{WHO[open][1]}</p>
      </header>
      <div class="list"><Rows {group} /></div>
    {/key}
  </section>
</div>

<style>
  .place { position: absolute; inset: 0; overflow: hidden; --words: #fbf5e6; --quiet: color-mix(in srgb, var(--tone) 32%, #d5dcd2); --hole: #080a12; --lift: color-mix(in srgb, var(--tone) 24%, #1f2233); --line: color-mix(in srgb, var(--tone) 22%, transparent); --drop: #050b08; }
  .trunk { position: absolute; left: 22px; top: 0; bottom: 0; width: 246px; display: flex; flex-direction: column; gap: 2px; padding: 20px 18px 34px; background-size: 246px 720px; image-rendering: pixelated; box-shadow: 0 0 0 3px #1c0f10, 12px 0 0 -3px rgba(2, 10, 8, .35); }
  .trunk::after { content: ""; position: absolute; left: -26px; right: -26px; bottom: 0; height: 46px; background: linear-gradient(to right, #8d5535, #44271f); clip-path: polygon(9% 0, 91% 0, 94% 45%, 100% 100%, 0 100%, 6% 45%); z-index: -1; }
  .den { flex: 1; min-height: 0; max-height: 128px; border: 0; padding: 0; background: none; cursor: pointer; display: grid; grid-template-rows: minmax(0, 1fr) auto; border-radius: 26px; }
  .hole { position: relative; overflow: hidden; border-radius: 34px 40px 22px 26px / 40px 34px 18px 16px; background: linear-gradient(to bottom, #3a2420, #21140f 82%, #170d0b 82%); box-shadow: 0 0 0 3px #1c0f10, 0 0 0 6px #b9754a, inset 0 6px 0 rgba(0, 0, 0, .35); transition: background 200ms; }
  .lit .hole { background: linear-gradient(to bottom, color-mix(in srgb, var(--tone) 74%, #fff), color-mix(in srgb, var(--tone) 62%, #7a4a2a) 82%, #5c3520 82%); box-shadow: 0 0 0 3px #1c0f10, 0 0 0 6px var(--tone), 0 0 34px 4px color-mix(in srgb, var(--tone) 60%, transparent), inset 0 5px 0 rgba(255, 255, 255, .25); }
  .things { position: absolute; left: 50%; bottom: 6px; width: 198px; height: 90px; margin-left: -99px; image-rendering: pixelated; }
  .who { position: absolute; left: 50%; bottom: 3px; width: 64px; height: 64px; margin-left: -34px; transform-origin: 50% 100%; }
  .gloom { position: absolute; inset: 0; background: rgba(14, 8, 14, .58); transition: opacity 200ms; }
  .lit .gloom { opacity: 0; } .den:hover .gloom { opacity: .45; } .den.lit:hover .gloom { opacity: 0; }
  .den:hover .who { transform: translateY(-3px); }
  .hop { animation: up 620ms cubic-bezier(.3, .7, .4, 1); }
  @keyframes up { 16% { transform: scale(1.12, .84); } 44% { transform: translateY(-14px) scale(.92, 1.1); } 70% { transform: scale(1.1, .88); } 100% { transform: none; } }
  .name { justify-self: center; margin-top: 7px; padding: 0 10px 1px; font: 400 20px/1.05 var(--font-display); letter-spacing: .3px; color: #f8efd8; text-shadow: 0 2px 0 #1c0f10, 2px 0 0 #1c0f10, -2px 0 0 #1c0f10, 0 -2px 0 #1c0f10; }
  .lit .name { color: color-mix(in srgb, var(--tone) 75%, #fff); }
  .name b { display: inline-block; margin-left: 7px; width: 18px; border-radius: 5px; background: var(--ink); color: #1a0d12; text-shadow: none; font-weight: 400; }

  /* a pointer on the page's edge, beside the room that is open */
  .beam { position: absolute; z-index: 1; left: 283px; width: 24px; height: 40px; margin-top: -20px; top: calc(20px + (100% - 54px) * (var(--at) + .4) / 5); background: var(--tone); clip-path: polygon(0 50%, 100% 0, 100% 100%); transition: top 420ms cubic-bezier(.3, 1.3, .4, 1), background 200ms; }
  .room { position: absolute; left: 304px; right: 24px; top: 24px; max-height: calc(100% - 58px); min-height: calc(20px + (100% - 54px) * (var(--at) + .62) / 5); display: flex; flex-direction: column; border-radius: 6px var(--r-l) var(--r-l) 6px; overflow: hidden; background: color-mix(in srgb, var(--tone) 7%, rgba(17, 20, 30, .98)); box-shadow: inset 6px 0 0 var(--tone), 0 6px 0 var(--drop); transition: background 200ms, min-height 300ms; }
  header { padding: 20px 28px 15px; background: var(--tone); color: #1a0d12; animation: in 300ms ease-out; padding-right: 330px; }
  h1 { font: 400 42px/1 var(--font-display); letter-spacing: .5px; }
  .says { font-weight: 700; font-size: 15px; opacity: .8; }
  .list { overflow-y: auto; min-height: 0; padding: 14px 28px 20px; animation: in 300ms ease-out; }
  .list::-webkit-scrollbar-thumb { background: color-mix(in srgb, var(--tone) 65%, #17141c); border-color: transparent; background-clip: padding-box; }
  @keyframes in { from { opacity: 0; transform: translateX(-14px); } }
  @media (max-width: 1000px) { .trunk { left: 12px; width: 206px; padding-inline: 12px; } .things { margin-left: -99px; } .beam { left: 227px; } .room { left: 248px; right: 16px; } }
</style>
