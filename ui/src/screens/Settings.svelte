<script>
  // Settings are a village at night: each of the five groups lives in a mushroom house. A click walks in, the house hops
  // to the left and its settings open beside it; the signpost leads to the others.
  import "../settings/rows.css";
  import { api } from "../lib/api.js";
  import { app } from "../lib/state.svelte.js";
  import { GROUPS, doing } from "../settings/desk.svelte.js";
  import { HOUSE, ROWS, footing, house, paintGround } from "../settings/art.js";
  import { mix } from "../lib/lanternArt.js";
  import Rows from "../settings/Rows.svelte";

  let open = $state(""), mover = $state("");   // mover: the house that hops from the street to the front or back
  let place = $state(), panel = $state();
  let view = $state({ w: 0, h: 0, left: 0, under: 0, wide: 0 });
  const at = $derived(GROUPS.findIndex((group) => group.id === open));
  const group = $derived(GROUPS[at]);
  $effect(() => { api.lyrics().then((now) => (app.lyrics = now), () => {}); });

  $effect(() => {
    const look = () => { const box = place.getBoundingClientRect(); view = { w: box.width, h: box.height, left: box.left, under: innerHeight - box.bottom, wide: innerWidth }; };
    const watch = new ResizeObserver(look);
    watch.observe(place);
    addEventListener("resize", look);
    return () => { watch.disconnect(); removeEventListener("resize", look); };
  });

  function go(id) {
    mover = !open ? id : !id ? open : "";
    open = id;
    if (panel) panel.scrollTop = 0;
  }
  function keys(event) {
    if (open && event.key === "Escape" && !event.target.closest?.("input")) go("");
  }

  // ---- where everything stands. The forest picture hangs centred at the window's bottom; its art columns are counted from its left edge.
  const origin = $derived(Math.floor((view.wide - 1920) / 2) - view.left);
  const column = (x) => Math.round((x - origin) / 3);
  const eighth = (k) => Math.floor(k * 8) / 8;

  /** The street: the houses grow with the window, and stay near each other when it is very wide. */
  const street = $derived.by(() => {
    const room = view.w - 36, k = eighth(Math.max(.875, Math.min(room / 5 / 172, view.h / 560, 2.25)));
    const step = Math.min(room / 5, 250 * k), start = (view.w - step * 5) / 2;
    return { k, step, spots: GROUPS.map((one, i) => stand(one.id, start + step * (i + .5), k, i % 2 === 1)) };
  });
  /** Inside: the whole page keeps to a width that is good to read, in the middle of a very wide window. */
  const inner = $derived.by(() => {
    const k = eighth(Math.max(1, Math.min((view.h - 320) / 260, view.w / 980, 1.5)));
    const side = Math.max(0, (view.w - 1380) / 2), wide = HOUSE.w * 3 * k;
    return { k, side, room: side + wide + 46, spot: stand(open || mover || "songs", side + 22 + wide / 2, k, false) };
  });
  function stand(id, x, k, back) {
    const w = Math.round(HOUSE.w * k), h = Math.round(HOUSE.h * k), col = column(x), foot = footing(col, Math.round(15 * k), back);
    return { id, x: col, k, foot, w: w * 3, h: h * 3, left: origin + 3 * (col - Math.floor(w / 2)), bottom: 3 * (foot - 1) - view.under };
  }
  const hang = $derived(Math.max(88, view.h - inner.spot.bottom - inner.spot.h - 196 - 60 * (inner.k - 1)));   // the boards hang over the house

  // In a tall window the title and the panel come down to the signpost, as far as a long panel still has room.
  const drop = $derived(Math.round(Math.max(0, Math.min(hang - 200, view.h - 164 - 640))));
  const boards = $derived(Math.min(hang, drop + 190));
  const pole = $derived({ x: column(inner.side + 36), foot: footing(column(inner.side + 36), 3, true) });

  // ---- the ground is painted again whenever somebody stands somewhere else
  let under = $state(), over = $state();
  /** The night that lies over the forest, as in .night below, so that new grass is as blue as the old. */
  function tint(row) {
    const y = 1 - (3 * (400 - row) - view.under) / view.h, t = y < .6 ? y / .6 : (y - .6) / .4;
    return y < .6 ? ["#0c0c32", .82 - .32 * t] : [mix("#0e0e3a", "#0c0e32", Math.min(1, t)), .5 - .15 * Math.min(1, t)];
  }
  const from = $derived(Math.floor(-origin / 3)), cols = $derived(Math.ceil(view.w / 3) + 2);
  $effect(() => {
    if (!under || !view.w) return;
    for (const canvas of [under, over]) { canvas.width = cols; canvas.height = ROWS; }
    const houses = (open ? [inner.spot] : street.spots).map((spot) => ({ ...spot, lit: !doing(spot.id).dark }));
    const gap = street.step / 3 - HOUSE.w * street.k, lamps = [];
    if (!open) for (let i = 0; i < 4; i++) if (gap > (i ? 9 : 14)) lamps.push([Math.round((street.spots[i].x + street.spots[i + 1].x) / 2) + (i % 2 ? 2 : 4), ...(i % 2 ? ["#8fdcf0", "143, 220, 240"] : ["#c9a4ff", "190, 150, 255"])]);
    paintGround(under, over, from, houses, lamps, open ? [pole.x, 400 - pole.foot] : null, street.k, tint);
  });
</script>

<svelte:window onkeydown={keys} />

<div class="place" class:inside={open} bind:this={place} style:--side="{open ? inner.side : 0}px" style:--drop-by="{open ? drop : 0}px">
  <div class="night" aria-hidden="true"></div>
  <header>
    {#if open}<button class="back" onclick={() => go("")}><i></i>The village</button>{/if}
    <h1>{open ? group.name : "Settings"}</h1>
    <p>{open ? group.about : "Everybody here looks after something."}</p>
  </header>

  {#if view.w}
    {#if open}
      <nav class="post" aria-label="Settings" style:left="{origin + 3 * pole.x - 9}px" style:top="{boards}px" style:bottom="{3 * (pole.foot - 1) - view.under}px" style:--wide="{inner.spot.w - 12}px">
        {#each GROUPS as one (one.id)}
          <button style:--tone={one.tone} aria-current={open === one.id ? "page" : null} onclick={() => go(one.id)}>{one.name}{#if doing(one.id).loud}<b>!</b>{/if}</button>
        {/each}
      </nav>
    {/if}
    {#key open}
      <canvas class="ground" bind:this={under} style:left="{origin + 3 * from}px" style:bottom="{-view.under}px" style:width="{cols * 3}px" style:height="{ROWS * 3}px" aria-hidden="true"></canvas>
      <canvas class="ground over" bind:this={over} style:left="{origin + 3 * from}px" style:bottom="{-view.under}px" style:width="{cols * 3}px" style:height="{ROWS * 3}px" aria-hidden="true"></canvas>
    {/key}

    {#each GROUPS as one, i (one.id)}
      {@const now = doing(one.id)}
      {@const spot = open ? { ...inner.spot, id: one.id } : street.spots[i]}
      <button class="home" class:here={open === one.id} class:gone={open && open !== one.id} class:hops={mover === one.id} tabindex={open ? -1 : 0} aria-hidden={open ? "true" : null}
        style:--tone={one.tone} style:--k={spot.k} style:left="{spot.left}px" style:bottom="{spot.bottom}px" style:width="{spot.w}px" style:height="{spot.h}px"
        aria-label="{one.name}: {now.text}" onclick={() => go(open ? "" : one.id)}>
        <span class="shine" class:dark={now.dark}></span>
        <span class="body"><img src={house(one.id, !now.dark, spot.k)} alt="" draggable="false"></span>
        {#if one.id === "youtube"}<span class="smoke"><i></i><i></i><i></i></span>{/if}
        {#if now.loud}<b class="call">!</b>{/if}
        <span class="sign"><b>{one.name}</b><em class:loud={now.loud}>{now.text}</em></span>
      </button>
    {/each}
  {/if}

  {#if open}
    {#key open}<section class="room" bind:this={panel} style:--tone={group.tone} style:left="{inner.room}px"><Rows {group} /></section>{/key}
  {/if}
</div>

<style>
  .place { position: absolute; inset: 0; overflow: hidden; --words: #f4f1ff; --quiet: #b9bfec; --hole: #080a26; --lift: #2f3778; --line: rgba(150, 160, 240, .17); --drop: #05061a; }
  .night { position: absolute; inset: 0; background: linear-gradient(to bottom, rgba(9, 10, 42, .82), rgba(14, 14, 58, .5) 60%, rgba(12, 14, 50, .35)); }
  header { position: absolute; left: calc(30px + var(--side)); right: 30px; top: calc(20px + var(--drop-by)); display: flex; align-items: baseline; gap: 16px; }
  h1 { font: 400 42px/1 var(--font-display); letter-spacing: .5px; }
  header p { color: var(--quiet); }
  .back { align-self: center; display: flex; align-items: center; gap: 9px; border: 0; cursor: pointer; border-radius: var(--r-s); background: var(--lift); padding: 7px 14px 8px 12px; font-weight: 800; font-size: 14px; box-shadow: 0 3px 0 var(--drop); }
  .back:hover { background: #3c4694; }
  .back i { width: 8px; height: 8px; border: solid var(--ink); border-width: 0 0 3px 3px; transform: rotate(45deg); }

  .ground { position: absolute; image-rendering: pixelated; pointer-events: none; animation: settle 260ms ease-out 200ms both; }
  .ground.over { z-index: 2; }
  @keyframes settle { from { opacity: 0; } }

  /* A house stands on the spot it is given. Whoever is not needed ducks into the ground like a mushroom, and grows out of it again. */
  .home { position: absolute; z-index: 1; padding: 0; border: 0; background: none; cursor: pointer; transform-origin: 50% 100%; transition: transform 420ms cubic-bezier(.3, 1.35, .5, 1); }
  .home.hops { transition: left 520ms cubic-bezier(.4, 0, .3, 1), bottom 520ms cubic-bezier(.4, 0, .3, 1), width 520ms, height 520ms; }
  .home.gone { transform: scale(.5, 0); pointer-events: none; transition: transform 200ms ease-in, left 0s 220ms, bottom 0s 220ms, width 0s 220ms, height 0s 220ms; }
  .inside .home.here:not(.hops) { transition-delay: 160ms; }
  .body { display: block; width: 100%; height: 100%; transform-origin: 50% 100%; }
  .hops .body { animation: hop 560ms cubic-bezier(.3, .7, .4, 1); }
  .inside .hops .body { animation-name: hop-in; }
  @keyframes hop { 14% { transform: scale(1.1, .86); } 48% { transform: translateY(-64px) scale(.95, 1.07); } 80% { transform: scale(1.1, .88); } 91% { transform: scale(.97, 1.03); } }
  @keyframes hop-in { 14% { transform: scale(1.1, .86); } 48% { transform: translateY(-64px) scale(.95, 1.07); } 80% { transform: scale(1.1, .88); } 91% { transform: scale(.97, 1.03); } }
  .home img { position: relative; width: 100%; height: 100%; display: block; image-rendering: pixelated; transform-origin: 50% 100%; transition: transform 380ms var(--spring); }
  .home:hover img { transform: scale(1.04, .965); }
  .home:active img { transform: scale(1.1, .88); transition-duration: 80ms; }
  .shine { position: absolute; left: -12%; right: -12%; bottom: -8%; height: 76%; background: radial-gradient(closest-side, rgba(255, 196, 110, .5), transparent); opacity: .3; transition: opacity 240ms; }
  .home:hover .shine { opacity: .8; } .shine.dark { opacity: 0; }

  .sign { position: absolute; left: 50%; bottom: calc(100% + 8px); transform: translateX(-50%); display: grid; justify-items: center; white-space: nowrap; transition: opacity 200ms 120ms; --grow: calc(.7 + .3 * var(--k)); }
  .sign b { font: 400 calc(27px * var(--grow)) / 1.05 var(--font-display); letter-spacing: .3px; color: var(--tone); text-shadow: 0 2px 0 #0a0b26; }
  .sign em { font-style: normal; font-size: calc(13.500px * var(--grow)); font-weight: 700; color: #d8dbf8; text-shadow: 0 1px 0 #0a0b26, 0 0 6px #0a0b26; }
  .sign em.loud { color: #1a0d12; background: var(--tone); border-radius: 6px; padding: 0 8px; text-shadow: none; margin-top: 2px; }
  .inside .sign, .inside .call { opacity: 0; transition-delay: 0s; transition-duration: 80ms; }
  .call { position: absolute; right: 14%; top: 12%; width: 26px; height: 26px; border-radius: 8px; background: var(--ink); color: #1a0d12; font: 400 24px/26px var(--font-display); animation: nod 1.8s ease-in-out infinite; }
  @keyframes nod { 0%, 70%, 100% { transform: none; } 80% { transform: translateY(-6px) rotate(-6deg); } 90% { transform: translateY(-2px) rotate(5deg); } }
  .smoke i { position: absolute; left: 77%; top: 14%; width: 9px; height: 9px; background: #cdd2f2; opacity: 0; animation: puff 5s linear infinite; }
  .smoke i:nth-child(2) { animation-delay: 1.7s; } .smoke i:nth-child(3) { animation-delay: 3.4s; }
  @keyframes puff { 0% { opacity: 0; transform: none; } 12% { opacity: .5; } 100% { opacity: 0; transform: translate(16px, -54px) scale(1.7); } }

  /* Without motion the smoke stands still over the chimney */
  :global(.calm) .smoke i { animation: none; opacity: .5; transform: translate(3px, -12px); }
  :global(.calm) .smoke i:nth-child(2) { opacity: .36; transform: translate(9px, -30px) scale(1.34); }
  :global(.calm) .smoke i:nth-child(3) { opacity: .2; transform: translate(6px, -51px) scale(1.67); }

  /* The signpost, rammed into the ground behind the house */
  .post { position: absolute; display: grid; align-content: start; gap: 5px; width: var(--wide); animation: settle 240ms ease-out 260ms both; }
  .post::before { content: ""; position: absolute; left: 9px; top: -12px; bottom: 0; width: 9px; background: linear-gradient(to right, #7b6a86 0 3px, #574a6c 3px 6px, #352d52 6px); }
  .post button { position: relative; display: flex; align-items: center; justify-content: space-between; gap: 8px; border: 0; cursor: pointer; text-align: left; height: 33px; padding: 0 20px 2px 12px; margin-right: 10px; font: 400 21px/1 var(--font-display); letter-spacing: .3px; color: var(--tone); background: #1b1e52; box-shadow: inset 6px 0 0 var(--tone), inset 0 -3px 0 #10123a; transition: margin 260ms var(--spring), background 120ms;
    clip-path: polygon(0 0, calc(100% - 12px) 0, calc(100% - 12px) 6px, calc(100% - 6px) 6px, calc(100% - 6px) 12px, 100% 12px, 100% 21px, calc(100% - 6px) 21px, calc(100% - 6px) 27px, calc(100% - 12px) 27px, calc(100% - 12px) 100%, 0 100%); }
  .post button:hover { background: #2a2e70; margin-right: 4px; }
  .post button[aria-current] { background: var(--tone); color: #1a0d12; margin-right: -6px; box-shadow: inset 0 -3px 0 rgba(20, 8, 40, .3); }
  .post b { font: inherit; animation: nod 1.8s ease-in-out infinite; }

  /* The panel ends above the path, so the ground stays free */
  .room { position: absolute; right: calc(26px + var(--side)); top: calc(84px + var(--drop-by)); max-height: calc(100% - 164px - var(--drop-by)); overflow-y: auto; padding: 18px 26px 16px; background: rgba(16, 18, 62, .93); border-radius: var(--r-l); box-shadow: inset 0 0 0 2px rgba(150, 160, 240, .22), inset 6px 0 0 var(--tone), 0 6px 0 var(--drop); animation: enter 420ms cubic-bezier(.2, .9, .3, 1); }
  .room::-webkit-scrollbar-thumb { background: color-mix(in srgb, var(--tone) 65%, #1a1c4e); border-color: transparent; background-clip: padding-box; }
  @keyframes enter { from { opacity: 0; transform: translateX(-26px) scale(.97); } }
  :global(.calm) .home, :global(.calm) .sign { transition-delay: 0s !important; } :global(.calm) .ground, :global(.calm) .post { animation-delay: 0s !important; }
</style>
