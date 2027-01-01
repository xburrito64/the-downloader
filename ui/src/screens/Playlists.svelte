<script>
  // My playlists as lanterns in a big tree at dusk. A lantern's light says how much of its playlist is here, and
  // each new song is a firefly around it. Playlists that are not on this PC wait unlit under the roots.
  import { onMount } from "svelte";
  import mascot from "../art/mascot.png";
  import squirrel from "../art/squirrel.png";
  import owl from "../art/owl.png";
  import fox from "../art/fox.png";
  import Lantern from "../lib/Lantern.svelte";
  import CloseUp from "../lib/CloseUp.svelte";
  import Chest from "../lib/Chest.svelte";
  import { littleGift } from "../lib/giftArt.js";
  import * as draw from "../lib/lanternArt.js";
  import { api } from "../lib/api.js";
  import { day, plural } from "../lib/format.js";
  import { addJob, app, attempt, ended, loadLists, loadPresents, login, newSongs, notify, treeMemory } from "../lib/state.svelte.js";

  const calm = document.documentElement.classList.contains("calm") || matchMedia("(prefers-reduced-motion: reduce)").matches;
  const wait = (ms) => new Promise((done) => setTimeout(done, ms));
  const ADD = { id: "add", title: "Room for one more", up: true };
  const creatures = [squirrel, owl, fox];

  let stage = $state();
  let sky = $state();
  let cage = $state();
  let lift = $state();
  let rope = $state();
  let bar = $state();
  let chest = $state();
  let air = $state();
  let width = $state(0);
  let height = $state(0);
  let search = $state(treeMemory.search);
  let searchBox = $state();
  let near = $state("");              // the lantern that is looked at up close
  let bright = $state(false);         // everything is here: the evening gets a little lighter for a while
  let getting = $state(false);

  const big = $derived(width >= 1500 && height >= 800 ? 1.35 : 1);
  const W = $derived(Math.floor(width / big));
  const H = $derived(Math.floor(height / big));

  // ---- which lanterns hang where

  const cards = $derived(app.lists.lists);
  const byId = $derived(new Map(cards.map((card) => [card.id, card])));
  const down = $derived(cards.filter((card) => !card.up));
  const fold = (text) => text.normalize("NFD").replace(/\p{M}/gu, "").toLowerCase();
  const words = $derived(fold(search.trim()));
  const found = $derived.by(() => {
    if (!words) return [];
    const fit = [];
    for (const card of cards) {
      const title = fold(card.title);
      const at = title.indexOf(words);
      if (at >= 0) fit.push({ card, rank: (at === 0 ? 0 : /[^\p{L}\p{N}]/u.test(title[at - 1]) ? 2 : 4) + (card.up ? 0 : 1) });
    }
    return fit.sort((a, b) => a.rank - b.rank).map((entry) => entry.card);
  });
  const MOST = 60;

  // Those with something new hang at the top. The order stays while the page is open, so no lantern jumps away
  // when its last song arrives. Only when the songs were read for the first time is it sorted once more.
  let order = [];
  let early = false;
  const hung = $derived.by(() => {
    const up = cards.filter((card) => card.up);
    if (early && !app.lists.looking) order = [];
    if (!order.length) {
      early = up.some((card) => !card.read);
      order = [...up].sort((a, b) => Boolean(b.new || b.coming) - Boolean(a.new || a.coming)).map((card) => card.id);
    }
    const place = new Map(order.map((id, i) => [id, i]));
    for (const card of up) if (!place.has(card.id)) { place.set(card.id, order.length); order.push(card.id); }
    return up.sort((a, b) => place.get(a.id) - place.get(b.id));
  });
  const shown = $derived(words ? found.slice(0, MOST) : app.lists.loaded && cards.length ? [...hung, ADD] : []);

  const TIER = 238;                   // from one pair of branches to the next
  const tree = $derived.by(() => {
    if (!W || !H) return null;
    const trunk = Math.round(Math.max(144, Math.min(216, W * 0.16)) / 3) * 3;
    const side = (W - trunk) / 2;
    const each = Math.max(1, Math.floor((side - 8) / 132));   // lanterns on one branch
    const pitch = (side - 8) / each;
    const branches = [];
    const spots = [];
    let low = 0;
    const length = Math.ceil((side + 15) / 3);
    for (let i = 0, tier = 0; i < shown.length || tier < 1; tier++) {
      const count = Math.min(shown.length - i, each * 2);
      const left = Math.ceil(count / 2);
      for (const way of [-1, 1]) {
        const own = way < 0 ? left : count - left;
        const top = 140 + tier * TIER + (way > 0 ? 34 : 0);
        branches.push({ key: `${tier} ${way}`, src: draw.branch(length, way, (tier % 6) * 2 + (way > 0 ? 3 : 8)), top: top - 36, width: length * 3,
          left: way < 0 ? side + 15 - length * 3 : side + trunk - 15 });
        for (let k = 0; k < own; k++) {
          const from = way < 0 ? own - 1 - k : k;
          const out = 6 + (from + 0.5) * pitch;
          const line = 10 + ((from + tier) % 2) * 12;   // some hang lower than others
          const y = top + (draw.sag(out / side) + 4) * 3 - 6 + line;
          spots.push({ left: Math.round(way < 0 ? side - out : side + trunk + out), top: y, line });
          low = Math.max(low, y + 175);
        }
      }
      i += count;
    }
    const tall = Math.max(H + (words || !cards.length ? 0 : 60), low + 150);
    const from = Math.round(side / 3);
    return { trunk, side, wide: pitch - 6, branches, spots, tall, ground: { from, to: from + trunk / 3, width: Math.ceil(W / 3) } };
  });
  const deep = $derived(!words && cards.length > 0);

  // ---- the basket climbs along, and the forest behind moves a little less than the tree

  function climbed() {
    if (!sky || !tree) return;
    const most = Math.max(1, tree.tall - H);   // the way down to the grass; further down the basket stays there
    const part = Math.min(1, sky.scrollTop / most);
    cage.style.transform = `translateY(${part * (height - 96 - 92)}px)`;
    lift.style.transform = `translateY(${-Math.max(0, sky.scrollTop - most) * big}px)`;
    const forest = document.querySelector(".forest");
    if (forest) forest.style.backgroundPosition = `50% calc(100% + ${Math.round(Math.max(0, most - sky.scrollTop) * 0.4 / 3) * 3}px)`;
    rope.style.bottom = `${Math.max(0, 40 - Math.max(0, most - sky.scrollTop))}px`;   // down to the grass, once that is in view
    const all = sky.scrollHeight;
    const long = Math.max(36, (height - 16) * H / all);
    bar.hidden = all <= H + 2;
    bar.style.height = `${long}px`;
    bar.style.transform = `translateY(${(height - 16 - long) * sky.scrollTop / Math.max(1, all - H)}px)`;
    treeMemory.scroll = sky.scrollTop;
  }
  $effect(() => { tree; height; deep; down.length; climbed(); });

  let drag = null;
  function grab(event) {
    const far = event.currentTarget === cage ? (tree.tall - H) / Math.max(1, height - 188) : (sky.scrollHeight - H) / Math.max(1, height - 16 - bar.offsetHeight);
    drag = { y: event.clientY, scroll: sky.scrollTop, far };
    event.currentTarget.setPointerCapture(event.pointerId);
  }
  function pull(event) {
    if (drag) sky.scrollTop = drag.scroll + (event.clientY - drag.y) * drag.far;
  }

  function reveal(id) {
    const i = shown.findIndex((card) => card.id === id);
    const spot = tree?.spots[i];
    if (spot && (sky.scrollTop > spot.top - 130 || sky.scrollTop < spot.top + 190 - H))
      sky.scrollTo({ top: spot.top - H / 2 + 60, behavior: calm ? "auto" : "smooth" });
  }

  // ---- small moves

  function replay(element, name, ms) {
    if (!element || calm) return;
    element.classList.remove(name);
    void element.offsetWidth;
    element.classList.add(name);
    setTimeout(() => element.classList.remove(name), ms);
  }
  const hop = (element) => replay(element, "jump", 640);
  const swingOf = (id) => stage?.querySelector(near === id ? ".near .swing" : `[data-id="${CSS.escape(id)}"] .swing`);
  const centre = (element) => {
    const box = element.getBoundingClientRect();
    return { x: box.left + box.width / 2, y: box.top + box.height / 2 };
  };
  const inView = (point) => {
    const box = stage.getBoundingClientRect();
    return point.y > box.top + 40 && point.y < box.bottom - 10;
  };

  /** A firefly's way: a loose curl, not a straight line. */
  let flying = 0;
  async function fly(from, to, ms = 760) {
    if (calm || flying > 7 || !air) return;
    flying++;
    const el = document.createElement("i");
    air.append(el);
    const bend = (Math.random() < 0.5 ? -1 : 1) * (50 + Math.random() * 60);
    const dx = to.x - from.x;
    const dy = to.y - from.y;
    const far = Math.hypot(dx, dy) || 1;
    const steps = [];
    for (let i = 0; i <= 20; i++) {
      const t = i / 20;
      const k = t * t * (3 - 2 * t);
      const off = Math.sin(t * Math.PI) * bend + Math.sin(t * Math.PI * 3) * 12;
      steps.push({ transform: `translate(${from.x + dx * k - dy / far * off - 4}px, ${from.y + dy * k + dx / far * off - 4}px) scale(${1 + Math.sin(t * Math.PI) * 0.5})` });
    }
    await el.animate(steps, { duration: ms, fill: "both" }).finished.catch(() => {});
    el.remove();
    flying--;
  }
  const edge = () => {
    const box = stage.getBoundingClientRect();
    return { x: Math.random() < 0.5 ? box.left - 10 : box.right + 10, y: box.top + box.height * (0.4 + Math.random() * 0.5) };
  };

  // Every now and then a few fireflies find another spot together, or somebody in the tree hops. In between
  // nothing moves at all, so the window has nothing to redraw.
  $effect(() => {
    let timer = 0;
    const act = () => {
      timer = setTimeout(act, 3200 + Math.random() * 3000);
      if (calm || document.documentElement.classList.contains("resting")) return;
      const flies = [...stage.querySelectorAll(".fly")].filter((el) => inView(centre(el)));
      if (flies.length && Math.random() < 0.7) for (let i = 0; i < 4; i++) flies[Math.floor(Math.random() * flies.length)].dispatchEvent(new CustomEvent("wander"));
      else {
        const folk = stage.querySelectorAll(".lantern.new .who img, .watch img");
        hop(folk[Math.floor(Math.random() * folk.length)]);
      }
    };
    timer = setTimeout(act, 1500);
    return () => clearTimeout(timer);
  });

  // ---- a song arrived: its firefly goes into the lantern

  async function arrived(job, id) {
    const card = byId.get(id);
    if (!card) return;
    if (job.status !== "done") {
      card.coming = Math.max(0, card.coming - 1);
      if (job.status === "failed") card.failed++;
      else card.new++;
      return;
    }
    const swing = swingOf(id);
    const flies = swing?.querySelectorAll(".fly") ?? [];
    const from = flies.length ? centre(flies[flies.length - 1]) : stage ? edge() : null;
    card.coming = Math.max(0, card.coming - 1);
    if (swing && inView(centre(swing))) {
      const to = centre(swing);
      await fly(from, { x: to.x, y: to.y + 8 });
      replay(swingOf(id), "flare", 520);
    }
    card.have++;
    if (!card.coming) hop(stage?.querySelector(".cage .me"));
    if (!cards.some((other) => other.coming || other.new)) party();
  }

  async function party() {
    if (calm) return;
    bright = true;
    const lit = [...stage.querySelectorAll(".lantern:not(.cold) .swing")];
    lit.forEach((swing, i) => setTimeout(() => replay(swing, "flare", 520), i * 60));
    stage.querySelectorAll(".watch img, .cage .me").forEach((folk, i) => setTimeout(() => hop(folk), 200 + i * 120));
    await wait(6000);
    bright = false;
  }

  // Looking found something: the new fireflies come flying in from the forest.
  let before = null;
  $effect(() => {
    const now = new Map(cards.map((card) => [card.id, card.read ? card.new : -1]));
    if (before && !words) {
      for (const [id, count] of now) {
        const was = before.get(id);
        if (was === undefined || was < 0 || count <= was) continue;
        const swing = swingOf(id);
        if (!swing || !inView(centre(swing))) continue;
        const to = centre(swing);
        for (let i = 0; i < Math.min(5, count - was); i++) setTimeout(() => fly(edge(), { x: to.x + 40, y: to.y - 20 }, 1100), i * 200);
      }
    }
    before = now;
  });

  onMount(() => {
    api.playlistsFreshen().catch(() => {});   // something may have changed on Spotify meanwhile
    loadLists();
    loadPresents();
    ended.add(arrived);
    if (treeMemory.visited || calm || !tree) sky.scrollTop = treeMemory.scroll;
    else if (cards.length) {   // the first time: the basket pulls you up from the ground, and the lanterns light up
      const start = performance.now();
      const way = tree.tall - H;
      sky.scrollTop = way;
      const ride = (now) => {
        const t = Math.min(1, (now - start) / 1250);
        if (!sky) return;
        sky.scrollTop = way * (1 - t) ** 3;
        if (t < 1) requestAnimationFrame(ride);
      };
      requestAnimationFrame(ride);
    }
    treeMemory.visited = true;
    return () => {
      ended.delete(arrived);
      const forest = document.querySelector(".forest");
      if (forest) forest.style.backgroundPosition = "";
    };
  });
  $effect(() => { treeMemory.search = search; });

  // ---- doing things

  const total = $derived(newSongs());
  const withNew = $derived(cards.filter((card) => card.up && card.new));
  const coming = $derived(cards.reduce((n, card) => n + card.coming, 0));
  const failed = $derived(cards.reduce((n, card) => n + (card.up ? card.failed : 0), 0));
  const away = $derived(cards.reduce((sum, card) => sum + (card.up ? card.waiting : 0), 0));   // still in the download folder
  const ends = $derived(app.lists.login_ends);
  const endsSoon = $derived(ends && ends * 1000 - Date.now() < 14 * 86400_000);
  const wantsLogin = $derived(!app.lists.logged_in || /log in/i.test(app.lists.problem));

  let asked = -1;                     // how much was new when "Look again" was pressed
  $effect(() => {
    if (app.lists.looking || asked < 0) return;
    const more = total - asked;
    asked = -1;
    if (app.lists.problem) return;    // it stands at the top already
    notify(more > 0 ? `Found ${plural(more, "new song")}.` : "Looked. Nothing new since the last time.", more > 0 ? "good" : "info");
  });
  async function look() {
    app.lists.problem = "";
    const before = total;
    const result = await attempt(api.playlistsLook);
    if (result) {
      app.lists.looking = true;
      asked = before;
      hop(stage.querySelector(".cage .me"));
    }
  }

  async function get(ids, songs = undefined) {
    if (getting) return null;
    getting = true;
    const result = await attempt(() => api.playlistsGet(ids, songs));
    getting = false;
    if (!result) return null;
    for (const job of result.jobs) if (job.result === "queued") addJob(job);
    if (result.queued) {
      const copied = result.copied ? ` ${result.copied === 1 ? "1 of them is" : `${result.copied} of them are`} copied from your other folders.` : "";
      notify(`${plural(result.queued, "song")} added to the queue.${copied}`, "good");
    }
    await loadLists();
    return result;
  }

  /** A playlist's song list was written: a firefly takes it from its lantern into the chest. */
  async function saved(id, box) {
    if (calm || !inView(centre(box))) return;
    const lantern = stage.querySelector(`[data-id="${CSS.escape(id)}"] .hold, [data-id="${CSS.escape(id)}"] .swing`);
    const seen = lantern && inView(centre(lantern));
    if (seen) replay(lantern, "flare", 520);
    const top = stage.getBoundingClientRect();
    await fly(seen ? centre(lantern) : { x: top.left + width / 2, y: top.top + 60 }, centre(box), 900);   // else it comes down along the trunk
    replay(box, "gulp", 260);
  }
  function saveAll() {
    sky.scrollTo({ top: tree.tall - H * 0.25, behavior: calm ? "auto" : "smooth" });
    chest.start();
  }

  function open(id) {
    near = id;
  }
  /** It was unlit and is now in the tree: go and see it there. */
  async function risen(id) {
    near = "";
    search = "";
    await loadLists();
    await wait(60);
    reveal(id);
    await wait(500);
    replay(swingOf(id), "flare", 520);
  }

  function keys(event) {
    if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "f" && !near) {
      event.preventDefault();
      searchBox?.focus();
      searchBox?.select();
    } else if (event.key === "Escape") {
      if (near) near = "";
      else if (search) search = "";
    }
  }
  function searched() {
    if (sky) sky.scrollTop = 0;
  }
</script>

<svelte:window onkeydown={keys} />

<div class="screen place" class:bright bind:this={stage} bind:clientWidth={width} bind:clientHeight={height}>
  <div class="sky" bind:this={sky} onscroll={climbed} style:width="{W}px" style:height="{H}px" style:transform={big > 1 ? `scale(${big})` : null}>
    {#if tree}
      <div class="wood" style:height="{tree.tall}px">
        <div class="stem" style:left="{tree.side}px" style:width="{tree.trunk}px" style:background-image="url({draw.trunk(tree.trunk / 3)})"></div>
        {#each tree.branches as branch (branch.key)}
          <img class="branch" src={branch.src} alt="" draggable="false" style:left="{branch.left}px" style:top="{branch.top}px" style:width="{branch.width}px">
        {/each}
        <img class="ground" src={draw.ground(tree.ground.width, tree.ground.from, tree.ground.to, deep)} alt="" draggable="false"
          style:top="{tree.tall - 132}px" style:width="{tree.ground.width * 3}px" style:height="{deep ? 222 : 132}px">
        <!-- the mushrooms that grew for finished downloads stand here too -->
        {#each [12, 27, 74, 90, ...app.sprouts.slice(-14).map((sprout) => sprout.left)] as left, i (i)}
          <div class="watch" style:left="{left > 40 && left < 60 ? left + 22 : left}%" style:bottom="{40 - (i % 3) * 3}px"><img src={mascot} alt="" draggable="false"></div>
        {/each}
        <!-- presents that were wrapped lie under the tree until they are given away -->
        {#each app.presents.slice(0, 6) as present, i (present.folder)}
          <button class="gift" style:left="calc({[37, 62, 32, 67, 21, 80][i]}% - 30px)" style:bottom="{[30, 33, 24, 27, 33, 30][i]}px" title="{present.title}{present.to ? ` for ${present.to}` : ""}. Show its folder"
            onclick={() => attempt(() => api.presentOpen(present.folder, "folder"))}><img src={littleGift(present.paper)} alt="{present.title}{present.to ? ` for ${present.to}` : ""}" draggable="false"></button>
        {/each}
        {#each shown as card, i (card.id)}
          <Lantern {card} spot={tree.spots[i]} wide={tree.wide} who={creatures[i % 3]} late={i} onclick={() => open(card.id)} />
        {/each}
      </div>
      {#if deep}
        <section class="cellar" style:background-image="url({draw.earth()})" aria-label="Playlists that are not on this PC">
          <Chest bind:this={chest} {saved} />
          {#if down.length}
            <h2>{hung.length ? `${down.length} more on Spotify` : `${plural(down.length, "playlist")} on Spotify`}</h2>
            <p>Not on this PC. They hang in the tree once you get them.</p>
          {/if}
          <div class="store">
            {#each down as card (card.id)}
              <Lantern {card} small onclick={() => open(card.id)} />
            {/each}
          </div>
        </section>
      {/if}
    {/if}
  </div>

  <div class="lift" bind:this={lift} style:left="{width / 2 - 30}px" onwheel={(event) => (sky.scrollTop += event.deltaY)}>
    <i class="rope" bind:this={rope}></i>
    <button class="cage" aria-label="Climb up or down" tabindex="-1" bind:this={cage} onpointerdown={grab} onpointermove={pull}
      onpointerup={() => (drag = null)} onpointercancel={() => (drag = null)}>
      <img src={draw.ropes()} alt="" draggable="false"><img class="me" src={mascot} alt="" draggable="false"><img src={draw.tub()} alt="" draggable="false">
    </button>
  </div>

  <div class="bar" bind:this={bar} aria-hidden="true" onpointerdown={grab} onpointermove={pull} onpointerup={() => (drag = null)} onpointercancel={() => (drag = null)}></div>

  <header class="over" class:away={near}>
    <div class="say">
      <h1>{words ? (found.length ? `${found.length} found` : "Nobody there") : total ? plural(total, "new song") : coming ? `${plural(coming, "song")} on the way` : cards.length ? "Nothing new" : "Playlists"}</h1>
      <p aria-live="polite">
        {#if words}
          Looked through {plural(cards.length, "playlist")}{found.length > MOST ? `, the first ${MOST} are shown` : ""}.
        {:else if app.lists.looking}
          {cards.length ? "Looking for new songs." : "Looking for your playlists."}
        {:else if app.lists.problem}
          <b class="bad">{app.lists.problem}</b>
        {:else if endsSoon}
          Your Spotify login ends on {day(ends)}. <button class="link" onclick={login}>Log in again</button>
        {:else if cards.length}
          {total ? `In ${plural(withNew.length, "playlist")}.` : coming ? "They are flying in." : cards.some((card) => card.up && !card.read) ? "Some playlists were not looked through yet." : failed ? `${plural(failed, "song")} couldn't be downloaded.` : hung.length ? (away || !app.settings?.music_dir ? "You have everything in the tree." : "You have everything, and every song is in its folder.") : ""}
        {/if}
        {#if !words && !app.lists.looking && cards.length}
          {#if away && !coming}<button class="link" title="Finished songs that are still in the download folder" onclick={() => (app.putAwayOpen = true)}>Put away {away}</button>{/if}
          {#if failed && !total && !coming && !app.lists.problem && !endsSoon}<button class="link" onclick={() => { app.libraryOnly = "failed"; app.screen = "library"; }}>See which</button>{/if}
          {#if wantsLogin}<button class="link" onclick={login}>Log in to Spotify</button>{:else}<button class="link" onclick={look}>Look again</button>{/if}
          {#if app.lists.kept && !app.lists.kept.on && app.lists.logged_in}<button class="link" onclick={saveAll}>Save my playlists</button>{/if}
        {/if}
      </p>
    </div>
    {#if cards.length > 6}
      <label class="find">
        <svg viewBox="0 0 12 12" aria-hidden="true"><path d="M4 1h3v1h1v1h1v3H8v1h1v1h1v1h1v2H9v-1H8V9H7V8H4V7H3V6H2V3h1V2h1zM4 3v3h3V3z" fill-rule="evenodd"/></svg>
        <input class="well" type="text" placeholder="Find a playlist" aria-label="Find a playlist" spellcheck="false" autocomplete="off"
          bind:value={search} bind:this={searchBox} oninput={searched} onkeydown={(event) => event.key === "Enter" && found.length && open(found[0].id)}>
        {#if search}<button aria-label="Clear" onclick={() => { search = ""; searchBox.focus(); }}><svg viewBox="0 0 12 12"><path d="M2 3.5 3.500 2 6 4.500 8.500 2 10 3.500 7.500 6 10 8.500 8.500 10 6 7.500 3.500 10 2 8.500 4.500 6z"/></svg></button>{/if}
      </label>
    {/if}
    {#if total && !words}
      <button class="big" disabled={getting} onclick={() => get(withNew.map((card) => card.id))}>Get all {total}</button>
    {/if}
  </header>

  {#if words && !found.length}
    <div class="note"><img src={owl} alt="" class="turn" draggable="false"><strong>Who?</strong><p>None of your playlists is called “{search.trim()}”.</p></div>
  {:else if app.lists.loaded && !cards.length && !app.lists.looking}
    <div class="note">
      <img src={owl} alt="" draggable="false">
      {#if !app.settings.spotify_client_id}
        <strong>The tree is still dark</strong><p>Once Spotify is set up, your own playlists hang here as lanterns.</p>
        <button class="big" onclick={() => (app.screen = "settings")}>Open Settings</button>
      {:else if wantsLogin}
        <strong>The tree is still dark</strong><p>Log in to Spotify, and your own playlists hang here as lanterns.</p>
        <button class="big" onclick={login}>Log in to Spotify</button>
      {:else}
        <strong>No playlists yet</strong><p>{app.lists.problem || "Playlists you make on Spotify appear here by themselves."}</p>
        <button class="big" onclick={look}>Look again</button>
      {/if}
    </div>
  {/if}

  {#if near}
    {#key near}
      <CloseUp id={near} card={byId.get(near)} {get} {risen} {fly} onclose={(changed) => { near = ""; if (changed) loadLists(); }} />
    {/key}
  {/if}
  <div class="air" bind:this={air} aria-hidden="true"></div>
</div>

<style>
  .place { position: absolute; inset: 0; padding: 0; overflow: hidden; --night: #c9cdf0; --deep: #0a0b26; }
  .sky { position: absolute; left: 0; top: 0; overflow-y: auto; overflow-x: hidden; transform-origin: 0 0; scrollbar-width: none; }
  .sky::-webkit-scrollbar { display: none; }
  .bar { position: absolute; z-index: 5; right: 1px; top: 8px; width: 12px; border: 3px solid transparent; background: rgba(201, 205, 240, .3) padding-box; border-radius: 6px; touch-action: none; }
  .bar:hover { background-color: rgba(201, 205, 240, .6); }

  .wood { position: relative; }
  .stem { position: absolute; top: 0; bottom: 60px; background: repeat-y 0 0 / 100% 720px; image-rendering: pixelated; }
  .branch { position: absolute; height: 102px; pointer-events: none; image-rendering: pixelated; }
  .ground { position: absolute; left: 0; z-index: 1; image-rendering: pixelated; pointer-events: none; }
  .watch { position: absolute; width: 32px; height: 32px; margin-left: -16px; pointer-events: none; z-index: 1; }   /* in front of the grass */
  .watch img { width: 32px; height: 32px; transform-origin: 50% 100%; display: block; }

  .gift { position: absolute; z-index: 2; width: 60px; height: 60px; border: 0; padding: 0; background: none; cursor: pointer; transform-origin: 50% 100%; animation: set 480ms var(--spring); }
  .gift img { width: 60px; height: 60px; display: block; }
  .gift:hover { animation: peek 600ms ease-in-out; }
  @keyframes set { from { transform: translateY(-40px) scale(.7); opacity: 0; } }
  @keyframes peek { 25% { transform: rotate(-5deg); } 55% { transform: rotate(5deg) translateY(-4px); } 80% { transform: scale(1.06, .94); } }
  .cellar { position: relative; min-height: 340px; padding: 96px 26px 60px 30px; background-size: 288px 288px; image-rendering: pixelated; }
  .cellar h2 { font: 400 34px/1 var(--font-display); position: relative; z-index: 2; text-shadow: 0 0 10px #0c1330, 0 3px 0 #0c1330; }
  .cellar p { color: var(--night); margin: 4px 0 18px; position: relative; z-index: 2; text-shadow: 0 0 8px #0c1330, 0 2px 0 #0c1330; }
  .store { display: grid; grid-template-columns: repeat(auto-fill, minmax(196px, 1fr)); gap: 10px 12px; position: relative; }

  .lift { position: absolute; z-index: 3; top: 96px; bottom: 0; width: 60px; }
  .rope { position: absolute; left: 28px; top: 0; bottom: 60px; width: 3px; background: repeating-linear-gradient(to bottom, #d9a066 0 6px, #7d4a2a 6px 9px); }
  .cage { position: absolute; left: 0; top: 0; width: 60px; height: 78px; cursor: grab; touch-action: none; border: 0; padding: 0; background: none; }
  .cage:active { cursor: grabbing; }
  .cage img { position: absolute; left: 0; bottom: 0; width: 60px; height: 78px; }
  .cage .me { left: 10px; bottom: 21px; width: 40px; height: 40px; }

  .over { position: absolute; z-index: 4; left: 0; right: 0; top: 0; display: flex; align-items: center; gap: 16px; padding: 16px 28px 26px; pointer-events: none;
    background: linear-gradient(to bottom, rgba(8, 9, 38, .88) 50%, rgba(8, 9, 38, 0)); }
  .over > * { pointer-events: auto; }
  .over.away { visibility: hidden; }
  .say { flex: 1; min-width: 0; }
  .over h1 { font: 400 38px/1 var(--font-display); white-space: nowrap; }
  .over p { color: var(--night); font-size: 15px; line-height: 1.35; min-height: 20px; }
  .over .big { padding: 9px 20px 11px; font-size: 26px; }
  .bad { color: var(--rose); }
  .link { border: 0; background: none; cursor: pointer; padding: 2px 4px; font-weight: 700; color: var(--sky); border-radius: 5px; }
  .link:hover { text-decoration: underline; }
  .find { position: relative; flex: 0 1 230px; min-width: 150px; }
  .find .well { padding: 8px 32px 8px 36px; background: rgba(8, 9, 38, .85); border-color: #343c7c; }
  .find .well:focus { border-color: var(--accent); }
  .find > svg { position: absolute; left: 13px; top: 50%; width: 15px; height: 15px; margin-top: -7px; fill: var(--night); z-index: 1; pointer-events: none; }
  .find button { position: absolute; right: 8px; top: 50%; margin-top: -12px; width: 24px; height: 24px; border: 0; background: none; cursor: pointer; padding: 6px; }
  .find button svg { display: block; width: 12px; height: 12px; fill: var(--night); }

  .note { position: absolute; z-index: 4; left: 50%; top: 59%; transform: translate(-50%, -50%); display: grid; justify-items: center; text-align: center; gap: 4px;
    padding: 26px 34px 30px; max-width: min(440px, 90%); background: rgba(8, 9, 38, .92); border-radius: var(--r-l); box-shadow: 0 0 0 3px #343c7c; }
  .note img { width: 64px; height: 64px; }
  .note strong { font: 400 34px/1.1 var(--font-display); }
  .note p { color: var(--night); overflow-wrap: anywhere; }
  .note .big { margin-top: 16px; }
  .turn { animation: turn 900ms ease-in-out; }
  @keyframes turn { 30%, 70% { transform: rotate(-24deg); } }

  .air { position: fixed; inset: 0; pointer-events: none; z-index: 12; overflow: hidden; }
  .air :global(i) { position: absolute; left: 0; top: 0; width: 8px; height: 8px; background: #f4ffb0; box-shadow: 0 0 12px 6px rgba(214, 255, 122, .6); }
  .place :global(.jump) { animation: jump 640ms cubic-bezier(.3, .7, .4, 1); transform-origin: 50% 100%; }
  @keyframes -global-jump { 16% { transform: scale(1.1, .86); } 44% { transform: translateY(-10px) scale(.94, 1.08); } 70% { transform: scale(1.08, .9); } }
  .place :global(.flare) { animation: flare 520ms ease-out; }
  @keyframes -global-flare { 30% { filter: brightness(1.7); transform: scale(1.07); } 100% { filter: none; transform: none; } }
  @media (max-width: 1010px) { .find { flex-basis: 180px; } .over { gap: 12px; padding-inline: 22px; } }
</style>
