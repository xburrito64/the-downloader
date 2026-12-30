<script>
  // The little phone, 14 by 23 art pixels. level: how full its screen is, 0 to 13. face: awake, shut or glad.
  let { level = 0, face = "awake", scale = 2, light = "var(--accent)" } = $props();
</script>

<svg viewBox="0 0 14 23" width={14 * scale} height={23 * scale} shape-rendering="crispEdges" aria-hidden="true">
  <path fill="var(--edge)" d="M1 0h12v1h1v21h-1v1H1v-1H0V1h1z"/>
  <path fill="var(--ink-soft)" d="M2 1h10v1h1v19h-1v1H2v-1H1V2h1z"/>
  <path fill="var(--edge)" d="M2 4h10v15H2z"/>
  <path fill="var(--edge)" d="M6 2h2v1H6zM6 20h2v1H6z"/>
  <rect class="level" x="3" y={18 - level} width="8" height={level} fill={light}/>
  {#if face === "glad"}<path fill="var(--accent-ink)" d="M4 10h2v1H4zM3 11h1v1H3zM6 11h1v1H6zM8 10h2v1H8zM7 11h1v1H7zM10 11h1v1h-1zM5 14h1v1H5zM8 14h1v1H8zM6 15h2v1H6z"/>
  {:else if face === "shut"}<path fill="var(--ink)" d="M4 11h2v1H4zM8 11h2v1H8z"/>
  {:else}<path fill={level > 6 ? "var(--accent-ink)" : "var(--ink)"} d="M4 9h2v3H4zM8 9h2v3H8z"/>{/if}
</svg>

<style>
  svg { display: block; }
  .level { transition: y 300ms, height 300ms; }
</style>
