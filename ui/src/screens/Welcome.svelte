<script>
  // The first start. Nobody has moved into the village yet, so it is dark. The mascot walks from house to house, and
  // whatever is settled sends a firefly into its house, which switches the light on. Everything can be skipped.
  import "../settings/rows.css";
  import mascot from "../art/mascot.png";
  import { api, windowApi } from "../lib/api.js";
  import { app, attempt, notify, refreshStatus, saveSettings } from "../lib/state.svelte.js";
  import { GROUPS, choosePlace, login, set } from "../settings/desk.svelte.js";
  import { ROWS, house, paintGround } from "../settings/art.js";
  import { lampsBetween, staging, watch } from "../settings/stage.js";

  const MINT = "#7fe3a1", GOLD = "#ffc65c", PINK = "#ff7fb6";
  // hello, music, then Spotify in small steps (ask, open, form, id, login, ready), end
  let step = $state("hello");
  // From the Settings page it goes straight to the green house: everybody else has moved in already.
  const guided = app.walkTo === "spotify";
  let lit = $state(guided ? { songs: true, along: true, youtube: true, app: true } : {});
  let place = $state(), walker = $state(), body = $state(), air = $state();
  let view = $state({ w: 0, h: 0, left: 0, under: 0, wide: 0 });
  let talking = $state(false), leaving = $state(false), inWindow = $state(Boolean(windowApi()));
  const calm = () => app.settings.reduce_motion || matchMedia("(prefers-reduced-motion: reduce)").matches;
  const wait = (ms) => new Promise((done) => setTimeout(done, calm() ? 0 : ms));
  const s = $derived(app.settings);
  const status = $derived(app.status);
  const missing = $derived((status?.checks ?? []).filter((check) => check.required && !check.ok));

  $effect(() => watch(place, (now) => (view = now)));
  $effect(() => {
    const ready = () => (inWindow = Boolean(windowApi()));
    addEventListener("pywebviewready", ready);
    return () => removeEventListener("pywebviewready", ready);
  });

  // ---- the stage
  const stage = $derived(staging(view));
  const street = $derived(stage.street);
  const middle = (id) => { const spot = street.spots.find((one) => one.id === id); return spot.left + spot.w / 2; };
  const host = $derived(step === "music" ? "songs" : step === "hello" ? "" : "spotify");   // the house that is being talked about
  const tone = $derived(step === "hello" ? PINK : step === "music" || step === "end" ? GOLD : MINT);
  let gone = $state(true);   // still outside, on the left
  const x = $derived(gone ? -60 : host ? middle(host) + Math.round(14 * street.k) * 3 : view.w / 2 - street.step / 2);
  // The bubble floats over the roofs, as near to its speaker as the window allows. At the end the names stand there too.
  const roofs = $derived(Math.max(...street.spots.map((spot) => spot.bottom + spot.h)) + (step === "end" ? 62 : 16));
  const wide = $derived(Math.min(view.w - 32, 640));
  const bubble = $derived(Math.max(16, Math.min(view.w - 16 - wide, (host ? middle(host) : x) - wide / 2)));
  const beak = $derived(Math.max(34, Math.min(wide - 34, (host ? middle(host) : x) - bubble)));

  // Where the sky is too low for what there is to say, the bubble hangs down in front of the roofs.
  let tall = $state(0);
  const floats = $derived(Math.max(roofs - 120 * street.k, Math.min(roofs, view.h - 70 - tall)));

  let under = $state(), over = $state();
  $effect(() => {
    if (!under || !view.w) return;
    for (const canvas of [under, over]) { canvas.width = stage.cols; canvas.height = ROWS; }
    paintGround(under, over, stage.from, street.spots.map((spot) => ({ ...spot, lit: Boolean(lit[spot.id]) })), lampsBetween(street), null, street.k, stage.tint);
  });

  // ---- the walk
  let walking = $state(false), pace = $state(0);
  async function go(next) {
    talking = false;
    await wait(140);
    const from = x;
    step = next;
    gone = false;
    await walk(from);
    talking = true;
  }
  async function walk(from) {
    const far = Math.abs(x - from);
    if (far < 4) return;
    pace = Math.min(1900, 300 + far * 2.6);
    walking = true;
    await wait(pace);
    walking = false;
  }
  function play(element, name, ms) {
    if (!element || calm()) return;
    element.classList.remove(name);
    void element.offsetWidth;
    element.classList.add(name);
    setTimeout(() => element.classList.remove(name), ms);
  }
  /** A firefly flies from the mascot through the door, and the light goes on. */
  async function light(id) {
    if (lit[id]) return;
    play(body, "hop", 640);
    const spot = street.spots.find((one) => one.id === id), home = place.querySelector(`[data-house="${id}"]`);
    if (!calm() && air) {
      const fly = document.createElement("i");
      air.append(fly);
      const a = [x, view.h - stage.path(x) - 50], b = [spot.left + spot.w / 2, view.h - spot.bottom - 24 * street.k], up = Math.min(a[1], b[1]) - 70;
      const steps = Array.from({ length: 13 }, (_, i) => {
        const t = i / 12, r = 1 - t;
        return { transform: `translate(${r * r * a[0] + 2 * r * t * (a[0] * .4 + b[0] * .6) + t * t * b[0]}px, ${r * r * a[1] + 2 * r * t * up + t * t * b[1] + Math.sin(t * 15) * 5}px) scale(${t > .9 ? .5 : 1})` };
      });
      await fly.animate(steps, { duration: 760 + Math.abs(a[0] - b[0]) * .7, easing: "ease-in-out", fill: "both" }).finished.catch(() => {});
      fly.remove();
    }
    lit[id] = true;
    play(home, "wake", 620);
    await wait(420);
  }

  async function fromMusic() {
    talking = false;
    await light("songs");
    await go(status?.spotify_logged_in ? "ready" : s.spotify_client_id ? "login" : "ask");
    if (step === "ready") light("spotify");
  }
  async function end() {
    await go("end");
    for (const id of ["youtube", "along", "app"]) if (id !== "app" || !missing.length) await light(id);
  }
  async function leave(screen) {
    if (leaving) return;
    leaving = true;
    if (waiting) api.spotifyStop().catch(() => {});
    await wait(320);
    app.screen = screen;
    app.walkTo = "";
    await attempt(() => saveSettings({ welcomed: true }));
    app.settings.welcomed = true;   // even if it could not be saved: nobody is kept here
  }
  async function skip() {
    await leave(guided ? "settings" : "home");
    if (!guided) notify("Everything from the welcome is in Settings too.");
  }

  // ---- Spotify
  const SPOTIFY = ["open", "form", "id", "login"];
  const FORM = $derived([["App name", "My songs"], ["App description", "For my own music"], ["Redirect URI", status?.spotify_redirect_uri ?? ""]]);
  const waiting = $derived(status?.spotify_login_state === "waiting");
  const trouble = $derived(!["idle", "waiting", "done", undefined].includes(status?.spotify_login_state) ? status.spotify_login_state : "");
  let opened = $state(false), copied = $state(""), stuck = $state(false), typed = $state(""), right = $state(false);
  const wrong = $derived(typed.trim().length > 5 && !right);
  async function openPage() {
    if (await attempt(api.spotifyDashboard)) opened = true;
  }
  async function copy(name, text) {
    try {
      await navigator.clipboard.writeText(text);
      copied = name;
      setTimeout(() => copied === name && (copied = ""), 1500);
    } catch {
      notify("Could not copy. Select the text and copy it by hand.", "problem");
    }
  }
  /** The ID is found in whatever was pasted, and saved at once. */
  async function paste(text) {
    typed = text;
    const id = text.match(/(?<![0-9a-z])[0-9a-f]{32}(?![0-9a-z])/i)?.[0];
    right = Boolean(id);
    if (!id || !(await attempt(() => saveSettings({ spotify_client_id: id })))) return (right = false);
    await wait(900);
    if (step === "id" && right) turn("login");
  }
  /** From one page of the bubble to another: nobody has to walk for it. */
  function turn(next) {
    stuck = false;
    if (next === "id") { typed = ""; right = false; }
    step = next;
  }
  async function stop(then) {
    await attempt(api.spotifyStop);
    app.status.spotify_login_state = "idle";
    attempt(refreshStatus);
    if (then) turn(then);
  }
  async function connect() {
    stuck = false;
    await login();
  }
  // The browser said yes: the green house lights up.
  $effect(() => {
    if (step === "login" && status?.spotify_logged_in && !waiting) {
      step = "ready";
      light("spotify");
    }
  });

  $effect(() => {
    if (view.w && gone && !walking) go(guided ? "open" : "hello");   // once the stage is measured, the mascot comes in
  });
</script>

{#snippet pages()}
  <span class="pages" role="img" aria-label="Step {SPOTIFY.indexOf(step) + 1} of 4">{#each SPOTIFY as one, i (one)}<i class:on={i <= SPOTIFY.indexOf(step)}></i>{/each}</span>
{/snippet}
{#snippet folder(key, title, line)}
  <div class="item">
    <h3>{title}</h3><p>{line}</p>
    <div class="line"><code title={s[key]}>{s[key] || "Not chosen"}</code>
      {#if inWindow}<button class="tap" onclick={() => choosePlace(key)}>{s[key] ? "Change" : "Choose"}</button>{/if}
      {#if key === "music_dir" && s[key]}<button class="tap" onclick={() => set("music_dir", "")}>Forget</button>{/if}
    </div>
  </div>
{/snippet}

<div class="place" class:leaving bind:this={place} style:--tone={tone}>
  <div class="night" aria-hidden="true"></div>
  <header><h1>{guided ? "To the green house" : "Welcome"}</h1>{#if step !== "end"}<button class="skip" onclick={skip}>{guided ? "Back to Settings" : "Skip all this"}</button>{/if}</header>

  {#if view.w}
    <canvas class="ground" bind:this={under} style:left="{stage.origin + 3 * stage.from}px" style:bottom="{-view.under}px" style:width="{stage.cols * 3}px" style:height="{ROWS * 3}px" aria-hidden="true"></canvas>
    {#each GROUPS as one, i (one.id)}
      {@const spot = street.spots[i]}
      <div class="home" class:unlit={!lit[one.id]} data-house={one.id} style:--tone={one.tone} style:--k={spot.k} style:left="{spot.left}px" style:bottom="{spot.bottom}px" style:width="{spot.w}px" style:height="{spot.h}px">
        <span class="shine" class:dark={!lit[one.id]}></span>
        <img src={house(one.id, false, spot.k)} alt="" draggable="false"><img class="bright" class:off={!lit[one.id]} src={house(one.id, true, spot.k)} alt="" draggable="false">
        {#if step === "end"}<span class="sign" class:off={!lit[one.id]}><b>{one.name}</b></span>{/if}
      </div>
    {/each}
    <canvas class="ground over" bind:this={over} style:left="{stage.origin + 3 * stage.from}px" style:bottom="{-view.under}px" style:width="{stage.cols * 3}px" style:height="{ROWS * 3}px" aria-hidden="true"></canvas>

    <div class="walker" class:walking bind:this={walker} style:transform="translate({Math.round(x)}px, {-Math.round(stage.path(gone ? 0 : x))}px)" style:transition-duration="{walking ? pace : 0}ms" aria-hidden="true">
      <span class="body" bind:this={body}><img src={mascot} alt="" draggable="false"></span>
    </div>
    <div class="air" bind:this={air} aria-hidden="true"></div>

    {#if talking}
      <section class="bubble house-rows" aria-live="polite" style:left="{bubble}px" style:width="{wide}px" style:bottom="{floats}px" style:max-height="{view.h - floats - 66}px" style:--beak="{beak}px">
        <div class="page"><div class="text" bind:offsetHeight={tall}>
        {#if step === "hello"}
          <h2>Hi! You must be new here.</h2>
          <p>I fetch songs, playlists and videos for you. But it is still dark in the village. Shall we switch on the lights?</p>
          <div class="ways"><button class="tap main" onclick={() => go("music")}>Let's go</button></div>

        {:else if step === "music"}
          <h2>Where does your music go?</h2>
          {@render folder("output_dir", "New songs land here", "You can leave it like this.")}
          {@render folder("music_dir", "Do you have a music folder already?", "Then nothing you own is downloaded twice, and new songs can move in there.")}
          <div class="ways"><button class="tap main" onclick={fromMusic}>Looks good</button></div>

        {:else if step === "ask"}
          <h2>Do you use Spotify?</h2>
          <p>Then your playlists can hang in the big tree, and new songs in them come along. You need <b>Spotify Premium</b> for that, and about three minutes, just this once.</p>
          <p>Without Spotify, everything else works: links from YouTube, and songs by their name.</p>
          <div class="ways"><button class="tap main" onclick={() => turn("open")}>Yes, connect it</button><button class="tap" onclick={end}>Not now</button><button class="tap plain" onclick={() => go("music")}>Back</button></div>

        {:else if step === "open"}
          {@render pages()}<h2>Get a key from Spotify</h2>
          <p>Spotify only opens up to an "app" of your own. That sounds like more than it is: you fill in one short form.</p>
          <p>Open the page, log in with your usual Spotify account, and click <b>Create app</b>.</p>
          <div class="ways"><button class="tap" class:main={!opened} onclick={openPage}>{opened ? "Open it again" : "Open the page"}</button>{#if opened}<button class="tap main" onclick={() => turn("form")}>I see the form</button>{/if}<button class="tap plain" onclick={() => turn("ask")}>Back</button></div>

        {:else if step === "form"}
          {@render pages()}<h2>Fill in the form</h2>
          <div class="form">{#each FORM as [name, text] (name)}<span>{name}</span><code>{text}</code><button class="tap" onclick={() => copy(name, text)}>{copied === name ? "Copied" : "Copy"}</button>{/each}</div>
          <p>If it asks for an API, tick <b>Web API</b>. Agree to the terms, then click <b>Save</b>.</p>
          <div class="ways"><button class="tap main" onclick={() => turn("id")}>It's saved</button><button class="tap plain" onclick={() => turn("open")}>Back</button></div>

        {:else if step === "id"}
          {@render pages()}<h2>Bring me the Client ID</h2>
          <p>Spotify now shows your app. Copy its <b>Client ID</b>, a long row of letters and numbers, and paste it here. The Client <i>secret</i> stays with you, I don't need it.</p>
          <input class="well" class:right placeholder="Paste it here" aria-label="Client ID" spellcheck="false" autocomplete="off" value={typed} oninput={(event) => paste(event.currentTarget.value)} {@attach (input) => input.focus()}>
          <div class="ways"><p class="note" class:good={right}>{right ? "That's the one!" : wrong ? "That's not it yet. A Client ID is exactly 32 letters and numbers long." : "You don't see it? It is under Settings of your app, at the top."}</p><button class="tap plain" onclick={() => turn("form")}>Back</button></div>

        {:else if step === "login"}
          {@render pages()}<h2>{waiting ? "Waiting for your yes" : "Now just say yes"}</h2>
          {#if !waiting}
            {#if trouble}<p class="bad">{trouble}</p>{:else}<p>Your browser opens, and Spotify asks if I may see your playlists. I only read them, I can't change anything.</p>{/if}
            <div class="ways"><button class="tap main" onclick={connect}>{trouble ? "Try again" : "Log in to Spotify"}</button><button class="tap plain" onclick={() => turn("id")}>Back</button></div>
          {:else if !stuck}
            <p>Say yes in your browser, then come back. I'll notice by myself.</p>
            <div class="ways"><button class="tap" onclick={() => (stuck = true)}>It shows an error</button><button class="tap plain" onclick={() => stop()}>Stop</button></div>
          {:else}
            <p><b>"Invalid client"</b>: the Client ID isn't right. <button class="link" onclick={() => stop("id")}>Paste it again</button></p>
            <p><b>"Redirect URI"</b>: in your app at Spotify, open Settings, Edit, and put in exactly this:</p>
            <div class="line"><code>{status?.spotify_redirect_uri}</code><button class="tap" onclick={() => copy("again", status.spotify_redirect_uri)}>{copied === "again" ? "Copied" : "Copy"}</button></div>
            <div class="ways"><button class="tap main" onclick={async () => { await stop(); connect(); }}>Try again</button><button class="tap plain" onclick={() => (stuck = false)}>Back</button></div>
          {/if}

        {:else if step === "ready"}
          <h2>Spotify is connected!</h2>
          <p>Your playlists are on their way to the big tree. There you choose which ones I fetch.</p>
          <div class="ways"><button class="tap main" onclick={end}>Wonderful</button></div>

        {:else}
          <h2>{status?.spotify_logged_in ? "All the lights are on!" : "The lights are on!"}</h2>
          {#if missing.length}<p class="bad">The pink house is still dark: {missing.map((check) => check.name).join(" and ")} {missing.length === 1 ? "is" : "are"} missing. How to fix it is in Settings, under The app.</p>{/if}
          <p>{status?.spotify_logged_in ? "" : "The green house waits until you want to connect Spotify. "}You find the whole village under <b>Settings</b>, whenever you want to change something.</p>
          <div class="ways">
            {#if status?.spotify_logged_in}<button class="tap main" onclick={() => leave("playlists")}>Show me my playlists</button><button class="tap" onclick={() => leave("home")}>Start with a link</button>
            {:else}<button class="tap main" onclick={() => leave("home")}>Get my first song</button>{/if}
          </div>
        {/if}
        </div></div>
      </section>
    {/if}
  {/if}
</div>

<style>
  .place { position: absolute; inset: 0; overflow: hidden; --words: #f4f1ff; --quiet: #b9bfec; --hole: #080a26; --lift: #2f3778; --line: rgba(150, 160, 240, .17); --drop: #05061a; animation: dusk 900ms ease-out; transition: opacity 300ms; }
  .leaving { opacity: 0; }
  @keyframes dusk { from { opacity: 0; } }
  .night { position: absolute; inset: 0; background: linear-gradient(to bottom, rgba(9, 10, 42, .82), rgba(14, 14, 58, .5) 60%, rgba(12, 14, 50, .35)); }
  header { position: absolute; left: 30px; right: 26px; top: 20px; display: flex; align-items: center; justify-content: space-between; }
  h1 { font: 400 42px/1 var(--font-display); letter-spacing: .5px; }
  .skip { border: 0; background: none; cursor: pointer; color: var(--quiet); font: 700 14px/1 var(--font-body); padding: 10px 12px; border-radius: var(--r-s); }
  .skip:hover { color: var(--words); background: rgba(47, 55, 120, .6); }

  .ground { position: absolute; image-rendering: pixelated; pointer-events: none; }
  .home { position: absolute; transform-origin: 50% 100%; transition: filter 500ms; } .home.unlit { filter: brightness(.58) saturate(.7); }
  .home img { position: absolute; inset: 0; width: 100%; height: 100%; image-rendering: pixelated; }
  .bright { transition: opacity 260ms; } .bright.off { opacity: 0; }
  .home:global(.wake) { animation: wake 600ms cubic-bezier(.3, .7, .4, 1); }
  @keyframes wake { 20% { transform: scale(1.08, .9); } 50% { transform: scale(.96, 1.06); } 75% { transform: scale(1.03, .98); } }
  .shine { position: absolute; left: -12%; right: -12%; bottom: -8%; height: 76%; background: radial-gradient(closest-side, rgba(255, 196, 110, .5), transparent); opacity: .5; transition: opacity 600ms; } .shine.dark { opacity: 0; }
  .sign { position: absolute; left: 50%; bottom: calc(100% + 10px); transform: translateX(-50%); white-space: nowrap; animation: dusk 400ms ease-out; transition: opacity 300ms; --grow: calc(.7 + .3 * var(--k)); } .sign.off { opacity: .8; }
  .sign b { font: 400 calc(27px * var(--grow)) / 1.05 var(--font-display); color: var(--tone); text-shadow: 0 2px 0 #0a0b26; }

  /* The mascot, at the forest's own dot size. It stands on the path, a little nearer than the houses. */
  .walker { position: absolute; left: -24px; bottom: 0; width: 48px; height: 48px; transition-property: transform; transition-timing-function: cubic-bezier(.35, .1, .5, 1); }
  .walker::before { content: ""; position: absolute; left: 6px; right: 0; bottom: -3px; height: 9px; background: rgba(3, 8, 28, .55); clip-path: polygon(9px 0, calc(100% - 9px) 0, calc(100% - 9px) 3px, 100% 3px, 100% 6px, calc(100% - 9px) 6px, calc(100% - 9px) 100%, 9px 100%, 9px 6px, 0 6px, 0 3px, 9px 3px); }
  .body { position: absolute; inset: 0; transform-origin: 50% 100%; } .body img { width: 48px; height: 48px; display: block; image-rendering: pixelated; }
  .walking .body { animation: waddle 340ms ease-in-out infinite; }
  @keyframes waddle { 0%, 100% { transform: rotate(-5deg); } 50% { transform: translateY(-4px) rotate(5deg); } }
  .body:global(.hop) { animation: hop 620ms cubic-bezier(.3, .7, .4, 1); }
  @keyframes hop { 16% { transform: scale(1.12, .84); } 44% { transform: translateY(-20px) scale(.92, 1.1); } 70% { transform: scale(1.1, .88); } 86% { transform: scale(.97, 1.03); } }
  .air { position: absolute; inset: 0; pointer-events: none; z-index: 3; }
  .air :global(i) { position: absolute; left: -5px; top: -5px; width: 9px; height: 9px; background: #fff3b0; box-shadow: 0 0 0 3px #ffd75e, 0 0 22px 10px rgba(255, 205, 100, .55); }

  .bubble { position: absolute; z-index: 2; display: block; background: rgba(16, 18, 62, .96); border-radius: var(--r-l); box-shadow: inset 0 0 0 2px rgba(150, 160, 240, .26), inset 0 5px 0 var(--tone), 0 6px 0 var(--drop); transform-origin: var(--beak) 100%; animation: speak 300ms var(--spring); display: flex; }
  @keyframes speak { from { opacity: 0; transform: translateY(14px) scale(.94); } }
  .bubble::after { content: ""; position: absolute; left: var(--beak); bottom: -18px; width: 30px; height: 18px; margin-left: -15px; background: #10123e; clip-path: polygon(0 0, 100% 0, 100% 6px, 24px 6px, 24px 12px, 18px 12px, 18px 100%, 12px 100%, 12px 12px, 6px 12px, 6px 6px, 0 6px); }
  .page { flex: 1; min-width: 0; overflow-y: auto; }
  .text { display: grid; gap: 10px; align-content: start; padding: 20px 24px 18px; }
  .page::-webkit-scrollbar-thumb { background: color-mix(in srgb, var(--tone) 65%, #1a1c4e); border-color: transparent; background-clip: padding-box; }
  .page h2 { font: 400 29px/1.05 var(--font-display); letter-spacing: .3px; color: var(--tone); }
  .page p { font-size: 15.5px; } .page p b { color: var(--words); } .page p i { font-style: normal; text-decoration: underline; }
  .item { display: grid; gap: 2px; } .item .line { margin-top: 5px; flex-wrap: nowrap; }
  .item code { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .ways { display: flex; gap: 10px; margin-top: 4px; }
  .ways .tap { font-size: 15px; padding: 9px 18px 10px; }
  .house-rows .tap.plain { background: none; box-shadow: none; color: var(--quiet); } .house-rows .tap.plain:hover { color: var(--words); }
  .ways .plain { margin-left: auto; }
  .pages { position: absolute; right: 24px; top: 26px; display: flex; gap: 6px; } .pages i { width: 12px; height: 12px; background: var(--hole); box-shadow: inset 0 0 0 3px var(--lift); } .pages i.on { background: var(--tone); box-shadow: none; }
  .form { display: grid; grid-template-columns: auto minmax(0, 1fr) auto; gap: 7px 12px; align-items: center; font-weight: 700; font-size: 14px; color: var(--quiet); } .form code { white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  .page .well { font: 600 15px/1.4 Consolas, monospace; } .page .well.right { border-color: var(--tone); }
  .page .note { font-size: 14px; align-self: center; }
  .link { border: 0; background: none; padding: 0; cursor: pointer; font: inherit; font-weight: 800; color: var(--tone); text-decoration: underline; }
</style>
