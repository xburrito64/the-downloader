<script>
  // Three versions to choose from. The switch in the corner and the two that are not chosen go away afterwards.
  import "../settings/rows.css";
  import { api } from "../lib/api.js";
  import { app } from "../lib/state.svelte.js";
  import Old from "../settings/Old.svelte";
  import Village from "../settings/Village.svelte";
  import Hollow from "../settings/Hollow.svelte";
  import Notebook from "../settings/Notebook.svelte";

  let version = $state(localStorage.getItem("settings version") || "1");
  const memory = $state({ group: "" });
  function show(next) {
    version = next;
    memory.group = "";
    localStorage.setItem("settings version", next);
  }
  $effect(() => { api.lyrics().then((now) => (app.lyrics = now), () => {}); });
</script>

{#if version === "1"}<Village {memory} />{:else if version === "2"}<Hollow {memory} />{:else if version === "3"}<Notebook />{:else}<Old />{/if}

<div class="versions" role="group" aria-label="Version">
  {#each [["1", "Village"], ["2", "Tree"], ["3", "Notebook"], ["0", "Today"]] as [id, name] (id)}<button aria-pressed={version === id} onclick={() => show(id)}>{name}</button>{/each}
</div>

<style>
  .versions { position: absolute; z-index: 9; right: 22px; top: 18px; display: flex; gap: 3px; padding: 4px; border-radius: 12px; background: #020f08; box-shadow: 0 0 0 2px rgba(248, 239, 216, .35); }
  .versions button { border: 0; background: none; cursor: pointer; padding: 4px 12px 5px; border-radius: 8px; font-weight: 800; font-size: 13px; color: #cfd6cf; }
  .versions button[aria-pressed="true"] { background: var(--ink); color: #020f08; }
</style>
