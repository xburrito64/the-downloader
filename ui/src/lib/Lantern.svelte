<script>
  // One playlist: in the tree as a lantern on a string, or small and unlit under the roots.
  import { onMount } from "svelte";
  import Cover from "./Cover.svelte";
  import { heart, lantern } from "./lanternArt.js";
  import { plural } from "./format.js";
  import { app } from "./state.svelte.js";

  let { card, spot = null, wide = 140, who = "", late = 0, small = false, onclick } = $props();

  const add = $derived(card.id === "add");
  const cold = $derived(add || !card.up);
  const flies = $derived(cold ? 0 : Math.min(12, card.new + card.coming));
  const lit = $derived(cold ? 0 : !card.read ? 0.2 : card.coming ? 0.42 + 0.58 * card.have / Math.max(1, card.have + card.coming + card.new) : card.new ? 0.42 : 1);
  // On its way to the phone: how far. Otherwise a small phone says that all of it is there.
  const sent = $derived.by(() => {
    const to = app.phoneFor[card.id];
    const round = to && app.sending.state === "sending" && app.sending.phone === to.phone ? app.sending.folders?.[to.to] : null;
    return round && round[0] < round[1] ? round : null;
  });
  const many = $derived(sent ? `${sent[0]} of ${sent[1]} sent` : add ? "From a link or a list" : cold || !card.read ? plural(card.total, "song") : card.waiting && !card.coming ? `${card.waiting} to put away` : plural(card.have, "song"));

  // The lanterns light up one after the other when the page opens.
  let burning = $state(false);
  onMount(() => {
    const timer = setTimeout(() => (burning = true), small ? 0 : 200 + Math.min(late, 30) * 55);
    return () => clearTimeout(timer);
  });

  /** A firefly keeps to its lantern: somewhere on a ring around it, a little further each time. */
  function firefly(element, number) {
    let angle = number * 2.4;
    const settle = () => {
      const far = 54 + Math.random() * 26;
      element.style.transform = `translate(${Math.round(Math.cos(angle) * far)}px, ${Math.round(Math.sin(angle) * far * 0.85)}px)`;
    };
    const wander = () => { angle += 0.5 + Math.random() * 1.8; settle(); };
    settle();
    element.addEventListener("wander", wander);
  }
</script>

{#if small}
  <button class="small" data-id={card.id} title={card.title} {onclick}>
    <span class="hold"><img class="art" src={lantern(true)} alt="" draggable="false">
      <span class="pic">{#if card.liked}<img src={heart()} alt="" draggable="false">{:else}<Cover url={card.cover_url} label={card.title} />{/if}</span></span>
    <span class="words"><b>{card.title}</b><small>{card.total ? plural(card.total, "song") : card.liked ? "Needs a new login" : "Empty"}</small></span>
  </button>
{:else}
  <button class="lantern" class:new={!cold && card.new > 0} class:cold data-id={card.id} title={card.title.length > 16 ? card.title : null} {onclick}
    style:left="{spot.left}px" style:top="{spot.top}px" style:--line="{spot.line + 8}px" style:--wide="{wide}px" style:--lit={burning ? lit : 0}>
    <i class="string"></i>
    <span class="who" style:bottom="calc(100% + {spot.line + 3}px)"><img src={who} alt="" draggable="false"></span>
    <span class="swing">
      <i class="glow"></i>
      <img class="art" src={lantern(cold)} alt="" draggable="false">
      {#if add}<b class="plus">+</b>{:else}
        <span class="pic">{#if card.liked}<img src={heart()} alt="" draggable="false">{:else}<Cover url={card.cover_url} label={card.title} />{/if}</span>
      {/if}
      <i class="tag">{(!cold && (card.coming || card.new)) || ""}</i>
      {#each { length: flies } as _, i (i)}<i class="fly" use:firefly={i}></i>{/each}
    </span>
    <span class="name">{card.title}</span>
    <span class="many" class:out={!sent && !cold && card.waiting && !card.coming}>{#if sent || (card.phone && !cold)}<svg viewBox="0 0 6 10" width="9" height="15" shape-rendering="crispEdges" role="img" aria-label="On your phone"><title>{sent ? "Going to your phone" : "All of it is on your phone"}</title><path fill="var(--night)" d="M1 0h4v1h1v8H5v1H1V9H0V1h1z"/><path fill="var(--deep)" d="M1 1h4v7H1z"/><rect fill="#ffd98a" x="1" width="4" y={sent ? 8 - Math.round(7 * sent[0] / sent[1]) : 1} height={sent ? Math.round(7 * sent[0] / sent[1]) : 7}/></svg>{/if}{many}</span>
  </button>
{/if}

<style>
  button { border: 0; background: none; padding: 0; cursor: pointer; text-align: inherit; }
  .lantern { position: absolute; width: 146px; margin-left: -73px; display: grid; justify-items: center; border-radius: 14px; z-index: 2; transition: left 700ms ease-in-out, top 700ms ease-in-out; }
  .swing { position: relative; width: 102px; height: 132px; transform-origin: 50% 0; }
  .lantern:hover .swing { animation: swing 1200ms ease-in-out; }
  @keyframes swing { 20% { transform: rotate(5deg); } 50% { transform: rotate(-3.5deg); } 78% { transform: rotate(1.5deg); } 100% { transform: none; } }
  .swing .art { position: absolute; inset: 0; width: 102px; height: 132px; }
  .glow { position: absolute; left: 50%; top: 56%; width: 270px; height: 270px; margin: -135px; border-radius: 50%; pointer-events: none; opacity: var(--lit); transition: opacity 500ms;
    background: radial-gradient(closest-side, rgba(255, 217, 138, .95), rgba(240, 178, 84, .42) 48%, rgba(232, 169, 74, 0)); }
  .pic { position: absolute; display: block; --r-s: 0px; }
  .pic img { width: 100%; height: 100%; display: block; }
  .swing .pic { left: 12px; top: 33px; width: 78px; height: 78px; filter: brightness(calc(.62 + .42 * var(--lit))) saturate(calc(.7 + .35 * var(--lit))); transition: filter 500ms; }
  .cold .pic { filter: grayscale(1) brightness(.5); }
  .cold:hover .pic { filter: grayscale(.3) brightness(.85); }
  .tag { position: absolute; right: -6px; top: 16px; font: 400 24px/24px var(--font-display); min-width: 26px; padding: 0 7px 2px; text-align: center;
    background: var(--accent); color: var(--accent-ink); border-radius: 6px; box-shadow: 0 3px 0 var(--edge); transition: transform 300ms var(--spring); }
  .tag:empty { transform: scale(0); }
  .name, .many { position: relative; z-index: 3; }
  .name { max-width: var(--wide); font: 800 14px/1.25 var(--font-body); margin-top: 3px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; text-shadow: 0 2px 0 var(--deep), 0 0 8px var(--deep); }
  .many svg { display: inline-block; vertical-align: -3px; margin-right: 5px; }
  .many { font-size: 12px; font-weight: 600; color: var(--night); line-height: 1.2; text-shadow: 0 1px 0 var(--deep), 0 0 6px var(--deep); }
  .out { color: #ffd98a; }
  .fly { position: absolute; left: 50%; top: 56%; width: 6px; height: 6px; margin: -3px; background: #f4ffb0; box-shadow: 0 0 9px 4px rgba(214, 255, 122, .55); pointer-events: none; transition: transform 1500ms ease-in-out; z-index: 2; }
  .plus { position: absolute; left: 0; right: 0; top: 48px; font: 400 48px/1 var(--font-display); color: var(--accent); text-align: center; }
  .string { position: absolute; left: 50%; bottom: calc(100% - 6px); width: 3px; margin-left: -1px; height: var(--line); background: #c79a63; box-shadow: 0 0 0 1px #1b1210; }
  .who { position: absolute; right: 4px; width: 48px; height: 48px; transform-origin: 50% 100%; transform: scale(0); transition: transform 420ms var(--spring); z-index: 2; }
  .who img { width: 48px; height: 48px; display: block; }
  .new .who { transform: none; }

  .small { display: grid; grid-template-columns: 51px minmax(0, 1fr); gap: 10px; align-items: center; padding: 6px 8px; border-radius: 12px; content-visibility: auto; contain-intrinsic-height: 78px; image-rendering: auto; }
  .small:hover { background: rgba(201, 205, 240, .1); }
  .hold { position: relative; width: 51px; height: 66px; transform-origin: 50% 0; }
  .hold .art { width: 51px; height: 66px; display: block; }
  .hold .pic { left: 6px; top: 16.5px; width: 39px; height: 39px; filter: grayscale(1) brightness(.62); transition: filter 200ms; }
  .small:hover .pic { filter: none; }
  .small:hover .hold { animation: swing 1200ms ease-in-out; }
  .words { min-width: 0; display: grid; line-height: 1.3; }
  .words b { font-weight: 800; font-size: 14px; display: -webkit-box; -webkit-line-clamp: 2; line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden; overflow-wrap: anywhere; }
  .words small { font-size: 12px; font-weight: 600; color: var(--night); }
</style>
