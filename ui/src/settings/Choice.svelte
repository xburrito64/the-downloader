<script>
  // One either/or setting: a title, the one thing worth knowing, and the options. The rest unfolds on "?".
  import { CHOICES } from "./desk.svelte.js";
  let { id } = $props();
  const choice = $derived(CHOICES[id]);
  let open = $state(false);
</script>

<div class="row">
  <div class="what">
    <h3>{choice.title}{#if choice.more}<button class="ask" aria-expanded={open} aria-label="More about {choice.title}" onclick={() => (open = !open)}>?</button>{/if}</h3>
    <p>{choice.line}</p>
  </div>
  <div class="pick" role="group" aria-label={choice.title}>
    {#each choice.options as [value, name, means] (value)}
      <button aria-pressed={choice.now() === value} title={means} onclick={() => choice.now() !== value && choice.choose(value)}>{name}</button>
    {/each}
  </div>
  {#if open}<div class="more">{#each choice.more as text (text)}<p>{text}</p>{/each}</div>{/if}
</div>
