<script>
  // The settings that are more than a choice: folders, logins, updates, the engine and what the app needs.
  import { untrack } from "svelte";
  import { api, windowApi } from "../lib/api.js";
  import { day } from "../lib/format.js";
  import { app, attempt, checkForUpdate, notify, refreshStatus, saveSettings } from "../lib/state.svelte.js";
  import { choosePlace, login, logout, set, type } from "./desk.svelte.js";
  let { what, start = false } = $props();   // start: unfolded from the beginning

  const s = $derived(app.settings);
  const status = $derived(app.status);
  const number = (count) => count.toLocaleString("en");
  const enter = (event) => event.key === "Enter" && event.currentTarget.blur();
  let open = $state(untrack(() => start));

  // ---- lyrics
  const words = $derived(app.lyrics);
  // ---- Spotify
  const waiting = $derived(status?.spotify_login_state === "waiting");
  let copied = $state(false);
  async function copy() {
    try {
      await navigator.clipboard.writeText(status.spotify_redirect_uri);
      copied = true;
      setTimeout(() => (copied = false), 1500);
    } catch {
      notify("Could not copy. Select the address and copy it by hand.", "problem");
    }
  }
  // ---- YouTube login
  const browsers = [["", "Nobody"], ["firefox", "Firefox"], ["chrome", "Chrome"], ["edge", "Edge"], ["opera", "Opera"], ["opera_gx", "Opera GX"], ["brave", "Brave"], ["file", "Cookies file"]];
  let testing = $state(false);
  let tested = $state(null);
  async function borrow(value) {
    tested = null;
    await set("youtube_login", value);
  }
  async function pickCookies() {
    const file = await windowApi()?.choose_cookies_file();
    if (!file) return;
    tested = null;
    await attempt(() => saveSettings({ youtube_cookies_file: file }));
  }
  async function test() {
    testing = true;
    tested = await attempt(api.testYoutubeLogin);
    testing = false;
  }
  // ---- the engine
  let motor = $state(null);
  let busy = $state("");
  let said = $state("");
  $effect(() => {
    app.engineVersion;
    if (what === "engine") api.engine().then((report) => (motor = report), () => (motor = null));
  });
  async function mend(action) {
    busy = action;
    said = "";
    const answer = await attempt(() => api.engineAction(action));
    busy = "";
    if (answer) {
      motor = answer;
      said = answer.said;
    }
  }
  // ---- updates
  const version = $derived(status?.version);
  const made = $derived(version?.date ? day(new Date(`${version.date}T12:00`) / 1000) : "");   // when this version came out
  let updating = $state(false);
  async function update() {
    updating = true;
    if (!(await attempt(api.updateStart))) return (updating = false);
    notify("Updating. The app closes now and opens again by itself when it is done.", "good");
    setTimeout(() => windowApi()?.close(), 1200);
  }
  const bad = $derived((status?.checks ?? []).filter((check) => check.required && !check.ok));
</script>

{#snippet place(key, title, line)}
  <div class="row tall">
    <div class="what"><h3>{title}</h3><p>{line}</p></div>
    <div class="line">
      <code title={s[key]}>{s[key] || "Not chosen yet"}</code>
      {#if windowApi()}<button class="tap" onclick={() => choosePlace(key)}>{s[key] ? "Change" : "Choose"}</button>{/if}
      {#if key === "music_dir" && s[key]}<button class="tap" onclick={() => set("music_dir", "")} title="The app forgets this folder. Nothing in it changes.">Forget</button>{/if}
    </div>
  </div>
{/snippet}

{#snippet box(key, title)}
  <label class="field"><span>{title}</span><input class="well" spellcheck="false" autocomplete="off" value={s[key]} onblur={(event) => type(key, event.currentTarget)} onkeydown={enter}></label>
{/snippet}

{#snippet fold(title, line, shown = open)}
  <button class="fold" aria-expanded={shown} onclick={() => (open = !open)}><i></i><span><b>{title}</b> {line}</span></button>
{/snippet}

{#if what === "places"}
  {@render place("output_dir", "Downloads land here", "Fresh songs and videos wait here.")}
  {@render place("music_dir", "Your music lives here", "The app knows these songs, so nothing comes twice. Put away moves finished songs here.")}

{:else if what === "names"}
  {@render fold("Folder and file names", "How downloads are called")}
  {#if open}
    <div class="inside">
      <div class="pair">{@render box("youtube_subdir", "Folder for YouTube")}{@render box("spotify_subdir", "Folder for Spotify")}</div>
      <div class="pair">{@render box("youtube_template", "File names, YouTube")}{@render box("spotify_template", "File names, Spotify")}</div>
      <p>These words are filled in: {"{title}"}, {"{artist}"}, {"{album}"} and {"{track}"}, the track number.</p>
    </div>
  {/if}

{:else if what === "sung"}
  {#if words?.songs && (s.lyrics || words.have)}
    <div class="sung" aria-live="polite">
      <div class="bar" class:busy={words.busy}><i style:width="{words.have / words.songs * 100}%"></i></div>
      <p><b>{number(words.have)} of {number(words.songs)} songs have lyrics.</b>
        {!s.lyrics ? "" : words.busy ? (words.total ? `Looking for the others, ${number(words.done)} of ${number(words.total)}.` : "") : words.problem || (words.have < words.songs ? "For the others there are none yet. The app looks again after two months." : "")}</p>
    </div>
  {/if}

{:else if what === "spotify"}
  <div class="row">
    {#if status?.spotify_logged_in}
      <div class="what"><h3 class="good">Connected{status.spotify_login_ends ? ` until ${day(status.spotify_login_ends)}` : ""}</h3><p>Spotify ends every login after six months. Logging in again starts them anew.</p></div>
      <div class="line"><button class="tap" onclick={login} disabled={waiting}>{waiting ? "Waiting for the browser" : "Log in again"}</button><button class="tap" onclick={logout}>Log out</button></div>
    {:else}
      <div class="what"><h3>Not connected</h3><p>{s.spotify_client_id ? "One click, then say yes in your browser." : "It needs Spotify Premium and an access of your own. The mascot can walk you through it."}</p></div>
      <div class="line">{#if s.spotify_client_id}<button class="tap main" onclick={login} disabled={waiting}>{waiting ? "Waiting for the browser" : "Log in to Spotify"}</button>{:else}<button class="tap main" onclick={() => { app.walkTo = "spotify"; set("welcomed", false); }}>Show me how</button>{/if}</div>
    {/if}
  </div>
  {@render fold("Your access at Spotify", s.spotify_client_id ? "Set up once, you can leave it alone" : "Or do it by yourself")}
  {#if open}
    <div class="inside">
      <ol>
        <li>Open <b>developer.spotify.com/dashboard</b>, log in and create an app. If it asks for an API, tick <b>Web API</b>.</li>
        <li>Give it this redirect address: <span class="line"><code>{status?.spotify_redirect_uri}</code><button class="tap" onclick={copy}>{copied ? "Copied" : "Copy"}</button></span></li>
        <li>Agree to the terms and save. Then copy its Client ID into this box.{@render box("spotify_client_id", "Client ID")}</li>
      </ol>
    </div>
  {/if}

{:else if what === "youtube"}
  <div class="row tall">
    <div class="what">
      <h3>Borrow a login from<button class="ask" aria-expanded={open} aria-label="More about the YouTube login" onclick={() => (open = !open)}>?</button></h3>
      <p>Only for videos YouTube shows to signed-in people, such as age-restricted ones.</p>
    </div>
    <div class="pick wrap" role="group" aria-label="Where the YouTube login comes from">
      {#each browsers as [value, name] (value)}<button aria-pressed={(s.youtube_login || "") === value} onclick={() => borrow(value)}>{name}</button>{/each}
    </div>
    {#if open}
      <div class="more">
        <p>The app takes the login from a browser where you are signed in to YouTube. It is only used for videos that need it, and it never leaves this PC. YouTube may frown on accounts used for downloading, so a second Google account is the safe choice.</p>
        <p>Firefox works best, even while it is open. Chrome, Edge, Opera, Opera GX and Brave lock the login while they are open, and since Chrome 127 it often cannot be read at all. A cookies file (cookies.txt, exported from your browser) always works.</p>
      </div>
    {/if}
    {#if s.youtube_login}
      <div class="line">
        {#if s.youtube_login === "file"}<code>{s.youtube_cookies_file || "No file picked yet"}</code>{#if windowApi()}<button class="tap" onclick={pickCookies}>Pick file</button>{/if}{/if}
        <button class="tap" onclick={test} disabled={testing}>{testing ? "Testing" : "Test it"}</button>
        {#if tested}<b class={tested.ok ? "good" : "bad"}>{tested.message}</b>{/if}
      </div>
    {/if}
  </div>

{:else if what === "updates"}
  <div class="row">
    <div class="what">
      <h3 class={app.update?.can_update ? "loud" : ""}>{app.update?.behind ? "A new version is ready" : version?.number ? `Version ${version.number}` : "Version"}</h3>
      <p>{app.update?.behind ? app.update.reason || "The app closes, updates and opens again. Your downloads and settings stay." : app.update ? `The newest there is.${made ? ` From ${made}.` : ""}` : made ? `From ${made}.` : ""}</p>
    </div>
    <div class="line">
      {#if app.update?.can_update}<button class="tap main" onclick={update} disabled={updating || !windowApi()}>{updating ? "Getting the update" : "Update and restart"}</button>
      {:else if version?.git || version?.setup}<button class="tap" onclick={() => checkForUpdate()} disabled={app.updateChecking}>{app.updateChecking ? "Looking" : "Look for a new one"}</button>{/if}
    </div>
    {#if app.update?.behind}<ul class="more">{#each app.update.changes.slice(0, 6) as change, i (i)}<li>{change}</li>{/each}{#if app.update.changes.length > 6}<li>and {app.update.changes.length - 6} more</li>{/if}</ul>{/if}
  </div>

{:else if what === "engine" && motor}
  {@render fold("The engine's diary", `In use: ${motor.version}`)}
  {#if open}
    <div class="inside">
      <div class="line">
        <button class="tap" onclick={() => mend("look")} disabled={Boolean(busy)}>{busy === "look" ? "Looking and testing" : "Look for a newer one"}</button>
        {#if motor.back_to}<button class="tap" onclick={() => mend("back")} disabled={Boolean(busy)}>{busy === "back" ? "Going back" : `Back to ${motor.back_to}`}</button>{/if}
      </div>
      {#if said}<p>{said}</p>{/if}
      {#if motor.log.length}<ul>{#each motor.log as entry (entry.at)}<li><b>{day(entry.at)}</b> {entry.text}</li>{/each}</ul>{:else}<p>Nothing has happened yet.</p>{/if}
    </div>
  {/if}

{:else if what === "welcome"}
  <div class="row">
    <div class="what"><h3>The welcome</h3><p>The walk through the village from the first start. Your settings stay.</p></div>
    <div class="line"><button class="tap" onclick={() => set("welcomed", false)}>Walk again</button></div>
  </div>

{:else if what === "checks"}
  {@render fold("What the app needs", bad.length ? `${bad.map((check) => check.name).join(" and ")} missing` : "Everything is there", open || bad.length > 0)}
  {#if open || bad.length}
    <div class="inside">
      <ul class="checks">
        {#each status?.checks ?? [] as check (check.name)}
          <li><b class={check.ok ? "good" : check.required ? "bad" : ""}>{check.ok ? "OK" : check.required ? "Missing" : "Not set up"}</b><span><strong>{check.name}</strong> {check.detail}{#if !check.ok && check.fix}<br><em>{check.fix}</em>{/if}</span></li>
        {/each}
      </ul>
      <div class="line"><button class="tap" onclick={() => attempt(refreshStatus)}>Check again</button></div>
    </div>
  {/if}
{/if}
