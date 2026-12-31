<script>
  // Plays the playlist in the PC's own player, in its order. The lantern sings along: a few notes rise out of it.
  import { api } from "./api.js";
  import { app, attempt } from "./state.svelte.js";

  let { id, lantern } = $props();
  let busy = $state(false);

  // Three notes, as rows of pixels.
  const NOTES = [
    ["..XX.", "..X.X", "..X..", "..X..", "XXX..", "XXX.."],
    [".XXXX", ".X..X", ".X..X", ".X..X", "XX.XX", "XX.XX"],
    ["..X..", "..X..", "..X..", "..X..", "XXX..", "XXX.."],
  ];
  const COLOURS = ["#f4ffb0", "#ffd98a", "#ff8fc0", "#9fd8ff"];

  function sing() {
    const box = lantern();
    if (!box || app.settings.reduce_motion || matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    for (let i = 0; i < 9; i++) {
      const note = document.createElement("canvas");
      note.width = 5;
      note.height = 6;
      const pen = note.getContext("2d");
      pen.fillStyle = COLOURS[i % COLOURS.length];
      NOTES[i % 3].forEach((row, y) => [...row].forEach((dot, x) => dot === "X" && pen.fillRect(x, y, 1, 1)));
      note.style.cssText = `position:absolute;left:${24 + (i * 53) % 140}px;top:130px;width:25px;height:30px;image-rendering:pixelated;pointer-events:none;opacity:0;z-index:3`;
      box.append(note);
      const side = i % 2 ? 1 : -1;
      note.animate([
        { transform: "translate(0, 0) scale(.6)", opacity: 0 },
        { transform: `translate(${side * 14}px, -50px) rotate(${side * 12}deg)`, opacity: 1, offset: 0.25 },
        { transform: `translate(${side * -10}px, -120px) rotate(${side * -10}deg)`, opacity: 1, offset: 0.65 },
        { transform: `translate(${side * 22}px, -190px) rotate(${side * 14}deg)`, opacity: 0 },
      ], { duration: 2100, delay: i * 170, easing: "ease-out" }).finished.catch(() => {}).then(() => note.remove());
    }
    box.animate([{ transform: "rotate(0)" }, { transform: "rotate(2.4deg)" }, { transform: "rotate(-2.2deg)" }, { transform: "rotate(1.2deg)" }, { transform: "rotate(0)" }], { duration: 2400, easing: "ease-in-out" });
  }

  async function play() {
    busy = true;
    if (await attempt(() => api.playlistPlay(id))) sing();
    busy = false;
  }
</script>

<button class="key play" disabled={busy} onclick={play} title="Plays it in your player, in the playlist's order">
  <svg viewBox="0 0 8 9" width="14" height="16" shape-rendering="crispEdges" aria-hidden="true"><path fill="currentColor" d="M0 0h2v1h2v1h2v1h1v1h1v1H7v1H6v1H4v1H2v1H0z"/></svg>
  {busy ? "Opening" : "Play"}
</button>

<style>
  .play { display: inline-flex; align-items: center; gap: 9px; align-self: flex-start; margin-top: 12px; flex: none; }
</style>
