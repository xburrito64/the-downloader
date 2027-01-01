<script>
  // All settings of one group, below each other.
  import Choice from "./Choice.svelte";
  import Detail from "./Detail.svelte";
  let { group } = $props();
</script>

<div class="house-rows" style:--tone={group.tone}>
  {#each group.rows as row (row)}{#if row.startsWith("a:")}<Choice id={row.slice(2)} />{:else}<Detail what={row} />{/if}{/each}
</div>
