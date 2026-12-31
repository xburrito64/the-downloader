<script>
  // Under a possible match while it is heard: how far it is, with a bar to jump along.
  import { duration } from "./format.js";

  let { one, long, jump, browser } = $props();   // one: { state, part, at, long, problem }
  const whole = $derived(one.long || long || 0);

  function press(event) {
    const box = event.currentTarget.getBoundingClientRect();
    jump(Math.max(0, Math.min(1, (event.clientX - box.left) / box.width)) * whole);
  }
  function keys(event) {
    const by = { ArrowRight: 10, ArrowLeft: -10 }[event.key];
    if (!by) return;
    event.preventDefault();
    jump(Math.max(0, Math.min(whole, one.at + by)));
  }
</script>

<div class="hear">
  {#if one.problem}
    <p class="problem">{one.problem}</p>
  {:else if one.state === "fetching"}
    <span class="time">{one.part ? "Coming" : "Looking"}</span>
    <div class="bar"><i class="line"><b class="got" style="width:{one.part * 100}%"></b></i></div>
    <span class="time"></span>
  {:else}
    <span class="time">{duration(Math.floor(one.at)) || "0:00"}</span>
    <div class="bar live" role="slider" tabindex="0" aria-label="Where in the song" aria-valuemin="0" aria-valuemax={Math.round(whole)} aria-valuenow={Math.round(one.at)}
      onpointerdown={press} onkeydown={keys}>
      <i class="line"><b style="width:{whole ? Math.min(100, one.at / whole * 100) : 0}%"></b></i>
    </div>
    <span class="time">{duration(Math.round(whole))}</span>
  {/if}
  <button class="link" onclick={browser}>In the browser</button>
</div>

<style>
  .hear { grid-column: 1 / -1; display: flex; align-items: center; gap: 10px; padding: 0 0 3px 5px; min-width: 0; }
  .time { font-size: 13px; font-weight: 700; color: var(--ink-soft); font-variant-numeric: tabular-nums; min-width: 36px; }
  .bar { flex: 1; min-width: 0; padding: 9px 0; border-radius: var(--r-s, 6px); }
  .live { cursor: pointer; touch-action: none; }
  .line { display: block; height: 6px; background: var(--edge); }
  .line b { display: block; height: 100%; background: var(--accent); position: relative; }
  .line .got { background: var(--good); transition: width .15s linear; }
  .live b::after { content: ""; position: absolute; right: -5px; top: -4px; width: 10px; height: 14px; background: var(--ink); }
  .problem { flex: 1; font-size: 13px; margin: 0; }
  .link { flex: none; border: 0; background: none; cursor: pointer; padding: 4px; font-weight: 700; font-size: 13px; color: var(--ink-soft); }
  .link:hover { text-decoration: underline; color: var(--ink); }
</style>
