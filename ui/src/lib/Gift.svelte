<script>
  // A present, in layers: what goes into it stands between its back (z-index 1) and its front (3).
  import { boxBack, boxFront, boxLid, bow, ribbonAcross, ribbonUp } from "./giftArt.js";

  // closed: the lid is on. tied: how far the ribbon is around it, 0 to 1. done: with its bow. words: on the tag.
  let { paper = "toadstool", closed = false, tied = 0, done = false, words = "" } = $props();
  const across = $derived(Math.min(1, tied * 2));
  const up = $derived(Math.max(0, tied * 2 - 1));
</script>

<div class="gift" class:closed class:done>
  <img class="back" src={boxBack(paper)} alt="" draggable="false">
  <img class="front" src={boxFront(paper)} alt="" draggable="false">
  <img class="across" src={ribbonAcross(paper)} alt="" draggable="false" style:clip-path="inset(0 {100 - across * 100}% 0 0)">
  <img class="lid" src={boxLid(paper)} alt="" draggable="false">
  <img class="up" src={ribbonUp(paper)} alt="" draggable="false" style:clip-path="inset({100 - up * 100}% 0 0 0)">
  <img class="bow" src={bow(paper)} alt="" draggable="false">
  {#if words}<span class="tag"><i></i>{words}</span>{/if}
</div>

<style>
  .gift { position: relative; width: 264px; height: 210px; transform-origin: 50% 100%; }
  img { position: absolute; left: 0; display: block; }
  .back { top: 0; width: 264px; height: 48px; z-index: 1; }
  .front { top: 42px; width: 264px; height: 168px; z-index: 3; }
  .across { top: 114px; width: 264px; height: 36px; z-index: 3; transition: clip-path 300ms linear; }
  .lid { top: 0; width: 264px; height: 54px; z-index: 4; opacity: 0; transform: translateY(-150px) rotate(-7deg); transition: transform 460ms cubic-bezier(.5, 0, .7, 1.4), opacity 160ms; }
  .closed .lid { opacity: 1; transform: none; }
  .up { left: 108px; top: 0; width: 48px; height: 216px; z-index: 4; transition: clip-path 300ms linear; }
  .bow { left: 66px; top: -66px; width: 132px; height: 84px; z-index: 5; transform: scale(0); transform-origin: 50% 90%; transition: transform 420ms var(--spring); }
  .done .bow { transform: none; }
  .tag { position: absolute; z-index: 6; left: 158px; top: 74px; max-width: 150px; padding: 5px 12px 6px 22px; background: #fff3dc; color: #3a0a22; font: 400 22px/1 var(--font-display);
    clip-path: polygon(12px 0, 100% 0, 100% 100%, 12px 100%, 0 50%); transform: rotate(7deg); transform-origin: 0 50%; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; animation: hang 500ms var(--spring); }
  .tag i { position: absolute; left: 9px; top: 50%; width: 5px; height: 5px; margin-top: -3px; background: #7d4a2a; }
  @keyframes hang { from { transform: rotate(60deg) scale(.4); } }
</style>
