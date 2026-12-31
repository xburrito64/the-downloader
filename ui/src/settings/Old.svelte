<script>
  import { api, windowApi } from "../lib/api.js";
  import { day } from "../lib/format.js";
  import { app, attempt, checkForUpdate, loadLists, notify, refreshStatus, saveSettings } from "../lib/state.svelte.js";

  const loginChoices = [["", "Off"], ["firefox", "Firefox"], ["chrome", "Chrome"], ["edge", "Edge"], ["opera", "Opera"],
    ["opera_gx", "Opera GX"], ["brave", "Brave"], ["file", "Cookies file"]];
  let testing = $state(false);
  let loginResult = $state(null);

  async function chooseLogin(value) {
    loginResult = null;
    await attempt(() => saveSettings({ youtube_login: value }));
  }
  async function pickCookies() {
    const file = await windowApi()?.choose_cookies_file();
    if (file) {
      loginResult = null;
      await attempt(() => saveSettings({ youtube_cookies_file: file }));
    }
  }
  async function testLogin() {
    testing = true;
    loginResult = await attempt(api.testYoutubeLogin);
    testing = false;
  }

  // The engine: what is in use, what happened to it, and the two buttons.
  let motor = $state(null);
  let motorBusy = $state("");
  let motorSaid = $state("");
  $effect(() => {
    app.engineVersion;
    api.engine().then((report) => (motor = report), () => (motor = null));
  });
  async function motorAction(action) {
    motorBusy = action;
    motorSaid = "";
    const answer = await attempt(() => api.engineAction(action));
    motorBusy = "";
    if (answer) {
      motor = answer;
      motorSaid = answer.said;
    }
  }

  let updating = $state(false);
  const version = $derived(app.status?.version);

  async function update() {
    updating = true;
    const started = await attempt(api.updateStart);
    if (!started) {
      updating = false;
      return;
    }
    // The updater runs in its own window once the app is closed, then opens the app again.
    notify("Updating. The app closes now and opens again by itself when it is done.", "good");
    setTimeout(() => windowApi()?.close(), 1200);
  }

  // The music folder is saved the moment it is chosen.
  async function chooseMusic() {
    const folder = await windowApi()?.choose_folder();
    if (folder && (await attempt(() => saveSettings({ music_dir: folder })))) notify("Looking through your music folder.", "good");
  }

  const textKeys = ["output_dir", "youtube_subdir", "spotify_subdir", "youtube_template", "spotify_template", "spotify_client_id"];
  let draft = $state(Object.fromEntries(textKeys.map((key) => [key, app.settings[key]])));
  const dirty = $derived(textKeys.some((key) => draft[key].trim() !== app.settings[key]));
  let saving = $state(false);
  let copied = $state(false);

  const spotify = $derived(app.status?.checks.find((check) => check.name === "Spotify"));
  const loginWaiting = $derived(app.status?.spotify_login_state === "waiting");

  async function save() {
    saving = true;
    const saved = await attempt(() => saveSettings(Object.fromEntries(textKeys.map((key) => [key, draft[key].trim()]))));
    saving = false;
    if (!saved) return;
    for (const key of textKeys) draft[key] = saved[key];
    notify("Settings saved.", "good");
    attempt(refreshStatus);
  }

  // Either/or choices are saved the moment they are pressed.
  async function set(key, value) {
    await attempt(() => saveSettings({ [key]: value }));
  }

  const covers = (here, phone) => attempt(() => saveSettings({ folder_covers: here, phone_covers: phone }));

  async function keepLists(on) {
    if (on === app.settings.keep_song_lists) return;
    if (!on) await set("keep_song_lists", false);
    else if (await attempt(api.listsKeep)) app.settings.keep_song_lists = true;
    loadLists();
  }

  // Lyrics: how many songs have them, also while it is looking.
  $effect(() => { api.lyrics().then((now) => (app.lyrics = now), () => {}); });
  const words = $derived(app.lyrics);
  const number = (count) => count.toLocaleString("en");

  async function browse() {
    const folder = await windowApi()?.choose_folder();
    if (folder) draft.output_dir = folder;
  }

  async function login() {
    if (dirty) await save();
    const result = await attempt(api.spotifyLogin);
    if (result) {
      app.status.spotify_login_state = "waiting";
      notify("Your browser opened. Log in to Spotify there, then come back.");
    }
  }

  async function logout() {
    await attempt(api.spotifyLogout);
    await attempt(refreshStatus);
  }

  async function copyRedirect() {
    try {
      await navigator.clipboard.writeText(app.status.spotify_redirect_uri);
      copied = true;
      setTimeout(() => (copied = false), 1500);
    } catch {
      notify("Could not copy. Select the address and copy it by hand.", "problem");
    }
  }
</script>

<div class="screen">
  <div class="head">
    <h1>Settings</h1>
    <button class="big" onclick={save} disabled={!dirty || saving}>Save changes</button>
  </div>

  <div class="scroll">
    <section>
      <h2>Where downloads go</h2>
      <label class="field">
        <span>Output folder</span>
        <span class="line">
          <input class="well" spellcheck="false" bind:value={draft.output_dir}>
          {#if windowApi()}<button class="key" onclick={browse}>Browse</button>{/if}
        </span>
      </label>
      <div class="pair">
        <label class="field"><span>YouTube folder inside it</span><input class="well" spellcheck="false" bind:value={draft.youtube_subdir}></label>
        <label class="field"><span>Spotify folder inside it</span><input class="well" spellcheck="false" bind:value={draft.spotify_subdir}></label>
      </div>
      <div class="pair">
        <label class="field"><span>YouTube file names</span><input class="well" spellcheck="false" bind:value={draft.youtube_template}></label>
        <label class="field"><span>Spotify file names</span><input class="well" spellcheck="false" bind:value={draft.spotify_template}></label>
      </div>
      <p class="hint">File names can use {"{title}"}, {"{artist}"}, {"{album}"} and {"{track}"} (the track number).</p>
      <div class="field">
        <span>Your music folder, if you move songs somewhere else afterwards</span>
        <span class="line">
          <code class="grow">{app.settings.music_dir || "Not chosen"}</code>
          {#if windowApi()}<button class="key" onclick={chooseMusic}>Choose</button>{/if}
          {#if app.settings.music_dir}<button class="key" onclick={() => set("music_dir", "")} title="The app forgets this folder. Nothing in it changes.">Forget</button>{/if}
        </span>
        <span class="hint">The app then knows the songs in it, so nothing is downloaded twice, and <b>Put away</b> moves finished songs there. Nothing in it is ever deleted or replaced, except by <b>Other match</b>, for the one song you pick.</span>
      </div>
      <div class="field">
        <span>Playlists and albums</span>
        <span class="line wrap">
          <span class="seg" role="group" aria-label="Playlists and albums">
            <button aria-pressed={app.settings.playlist_folders} onclick={() => set("playlist_folders", true)}>Own folder</button>
            <button aria-pressed={!app.settings.playlist_folders} onclick={() => set("playlist_folders", false)}>Loose</button>
          </span>
          <span class="hint">Own folder puts a playlist called Jammies into Spotify\Jammies. Single songs and videos stay loose.</span>
        </span>
      </div>
      <div class="field">
        <span>Playlist file in each playlist's folder</span>
        <span class="line wrap">
          <span class="seg" role="group" aria-label="Playlist file in each playlist's folder">
            <button aria-pressed={app.settings.playlist_files} onclick={() => set("playlist_files", true)}>In each folder</button>
            <button aria-pressed={!app.settings.playlist_files} onclick={() => set("playlist_files", false)}>Off</button>
          </span>
          <span class="hint">A small .m3u file that tells other players the order the songs have on Spotify. It also goes along to the phone. There, Samsung Music takes it over with Settings, Manage playlists, Import playlists.</span>
        </span>
      </div>
      <div class="field">
        <span>Playlist cover in each playlist's folder</span>
        <span class="line wrap">
          <span class="seg" role="group" aria-label="Playlist cover in each playlist's folder">
            <button aria-pressed={app.settings.folder_covers && !app.settings.phone_covers} onclick={() => covers(true, false)}>On this PC</button>
            <button aria-pressed={app.settings.folder_covers && app.settings.phone_covers} onclick={() => covers(true, true)}>On the phone too</button>
            <button aria-pressed={!app.settings.folder_covers} onclick={() => covers(false, false)}>Off</button>
          </span>
          <span class="hint">The cover looks out of the folder in the Explorer, and changes when it changes on Spotify. A folder with a picture of your own in it is left alone. On the phone, music apps can show them. They may turn up in the Gallery too.</span>
        </span>
      </div>
    </section>

    <section>
      <h2>Lyrics</h2>
      <div class="field">
        <span>Lyrics for my songs</span>
        <span class="line wrap">
          <span class="seg" role="group" aria-label="Lyrics for my songs">
            <button aria-pressed={app.settings.lyrics} onclick={() => set("lyrics", true)}>Beside each song</button>
            <button aria-pressed={!app.settings.lyrics} onclick={() => set("lyrics", false)}>Off</button>
          </span>
          <span class="hint">A small .lrc file beside each song. Music players read it and light up the line being sung. They move along with Put away and to the phone. In Samsung Music, tap the bottom left corner of the cover.</span>
        </span>
      </div>
      {#if words?.songs && (app.settings.lyrics || words.have)}
        <div class="sung" aria-live="polite">
          <div class="bar" class:looking={words.busy}><i style:width="{words.have / words.songs * 100}%"></i></div>
          <b>{number(words.have)} of {number(words.songs)} songs have lyrics</b>
          <span class="hint">{!app.settings.lyrics ? "" : words.busy ? (words.total ? `Looking for the others, ${number(words.done)} of ${number(words.total)}. You can go on using the app.` : "") : words.problem || (words.have < words.songs ? "For the others there are none yet. The app looks again after two months." : "")}</span>
        </div>
      {/if}
      <p class="hint">They come from lrclib.net, a free collection. It is told the title, artist and length of each song, nothing about you. Spotify's rules for apps don't allow lyrics together with its songs, so in the worst case Spotify could shut the app out. Your songs would stay.</p>
    </section>

    <section>
      <h2>Downloading</h2>
      <div class="field">
        <span>Save as, by default</span>
        <span class="line wrap">
          <span class="seg" role="group" aria-label="Default kind">
            <button aria-pressed={app.settings.mode === "audio"} onclick={() => set("mode", "audio")}>Audio</button>
            <button aria-pressed={app.settings.mode === "video"} onclick={() => set("mode", "video")}>Video</button>
          </span>
          <span class="seg" role="group" aria-label="Default audio format">
            <button aria-pressed={app.settings.audio_format === "original"} onclick={() => set("audio_format", "original")}>Original quality</button>
            <button aria-pressed={app.settings.audio_format === "mp3"} onclick={() => set("audio_format", "mp3")}>mp3</button>
          </span>
          <span class="seg" role="group" aria-label="Default video quality">
            {#each ["best", "1080p", "720p"] as quality (quality)}
              <button aria-pressed={app.settings.video_quality === quality} onclick={() => set("video_quality", quality)}>{quality === "best" ? "Best" : quality}</button>
            {/each}
          </span>
        </span>
      </div>
      <div class="field">
        <span>Downloads at the same time</span>
        <span class="line wrap">
          <span class="seg" role="group" aria-label="Downloads at the same time">
            {#each [1, 2, 3, 4] as count (count)}
              <button aria-pressed={app.settings.max_parallel_downloads === count} onclick={() => set("max_parallel_downloads", count)}>{count}</button>
            {/each}
          </span>
          <span class="hint">More is not always faster: YouTube slows down a PC that asks for too much at once.</span>
        </span>
      </div>
      <div class="field">
        <span>After 100 downloads within an hour</span>
        <span class="line wrap">
          <span class="seg" role="group" aria-label="After 100 downloads within an hour">
            <button aria-pressed={app.settings.easy_on_youtube} onclick={() => set("easy_on_youtube", true)}>Short breaks</button>
            <button aria-pressed={!app.settings.easy_on_youtube} onclick={() => set("easy_on_youtube", false)}>Full speed</button>
          </span>
          <span class="hint">Short breaks start a song about every 20 seconds, so YouTube doesn't block you. Full speed risks that.</span>
        </span>
      </div>
    </section>

    <section>
      <h2>Spotify</h2>
      <label class="field">
        <span>Client ID of your Spotify app</span>
        <input class="well" spellcheck="false" autocomplete="off" bind:value={draft.spotify_client_id}>
      </label>
      <div class="field">
        <span>Redirect address to enter in the Spotify dashboard</span>
        <span class="line">
          <code>{app.status?.spotify_redirect_uri}</code>
          <button class="key" onclick={copyRedirect}>{copied ? "Copied" : "Copy"}</button>
        </span>
      </div>
      <div class="line wrap">
        {#if app.status?.spotify_logged_in}
          <b class="ok">Logged in{app.status.spotify_login_ends ? ` until ${day(app.status.spotify_login_ends)}` : ""}.</b>
          <button class="key" onclick={login} disabled={loginWaiting}>{loginWaiting ? "Waiting for the browser" : "Log in again"}</button>
          <button class="key" onclick={logout}>Log out</button>
          <span class="hint">Spotify ends every login after six months. Logging in again starts them anew.</span>
        {:else}
          <button class="key" onclick={login} disabled={loginWaiting || !draft.spotify_client_id.trim()}>{loginWaiting ? "Waiting for the browser" : "Log in to Spotify"}</button>
          {#if spotify && !spotify.ok}<span class="hint">{spotify.fix}</span>{/if}
        {/if}
      </div>
      <div class="field">
        <span>Song lists of all my playlists</span>
        <span class="line wrap">
          <span class="seg" role="group" aria-label="Song lists of all my playlists">
            <button aria-pressed={app.settings.keep_song_lists} onclick={() => keepLists(true)}>Kept on this PC</button>
            <button aria-pressed={!app.settings.keep_song_lists} onclick={() => keepLists(false)}>Off</button>
          </span>
          <span class="hint">One small file for each playlist, brought up to date by itself. If Spotify ever shuts the app out, you still have them. The chest under the tree keeps them.</span>
        </span>
      </div>
    </section>

    <section>
      <h2>YouTube login</h2>
      <p class="hint">
        Some videos, such as age-restricted ones, YouTube only gives to a signed-in account. The app can borrow the
        login from a browser where you are signed in to YouTube. It is only used for videos that need it, and it
        never leaves this PC. YouTube may frown on accounts used for downloading, so a second Google account is the safe choice.
      </p>
      <div class="line wrap">
        <span class="seg" role="group" aria-label="Where the YouTube login comes from">
          {#each loginChoices as [value, label] (value)}
            <button aria-pressed={(app.settings.youtube_login || "") === value} onclick={() => chooseLogin(value)}>{label}</button>
          {/each}
        </span>
      </div>
      {#if app.settings.youtube_login === "file"}
        <div class="field">
          <span>Cookies file (cookies.txt, exported from your browser while signed in to YouTube)</span>
          <span class="line">
            <code class="grow">{app.settings.youtube_cookies_file || "No file picked yet"}</code>
            {#if windowApi()}<button class="key" onclick={pickCookies}>Pick file</button>{/if}
          </span>
        </div>
      {/if}
      {#if app.settings.youtube_login}
        <div class="line wrap">
          <button class="key" onclick={testLogin} disabled={testing}>{testing ? "Testing" : "Test the login"}</button>
          {#if loginResult}<span class:ok={loginResult.ok} class:bad={!loginResult.ok}>{loginResult.message}</span>{/if}
        </div>
        <p class="hint">Firefox works best, even while it is open. Chrome-based browsers (Chrome, Edge, Opera, Opera GX, Brave) lock the login while they are open, so they would have to be closed completely during downloads, and since Chrome 127 their cookies often cannot be read at all. A cookies file always works.</p>
      {/if}
    </section>

    <section>
      <h2>Motion</h2>
      <div class="line wrap">
        <span class="seg" role="group" aria-label="Motion">
          <button aria-pressed={!app.settings.reduce_motion} onclick={() => set("reduce_motion", false)}>Playful</button>
          <button aria-pressed={app.settings.reduce_motion} onclick={() => set("reduce_motion", true)}>Reduced</button>
        </span>
        <span class="hint">Reduced turns the tilting and bouncing into plain instant changes.</span>
      </div>
    </section>

    {#if motor}
      <section>
        <h2>Engine</h2>
        <p class="hint">
          The engine (yt-dlp) is the part that talks to YouTube. YouTube changes often, so the engine has to keep up.
          In use: version {motor.version}.
        </p>
        <div class="line wrap">
          <span class="seg" role="group" aria-label="Who renews the engine">
            <button aria-pressed={app.settings.renew_engine} onclick={() => set("renew_engine", true)}>Renews itself</button>
            <button aria-pressed={!app.settings.renew_engine} onclick={() => set("renew_engine", false)}>Only when I ask</button>
          </span>
          <span class="hint">Every newer version is tested first. If downloads stop working because of the engine, the app repairs it either way.</span>
        </div>
        <div class="line wrap">
          <button class="key" onclick={() => motorAction("look")} disabled={Boolean(motorBusy)}>{motorBusy === "look" ? "Looking and testing" : "Look for a newer one"}</button>
          {#if motor.back_to}<button class="key" onclick={() => motorAction("back")} disabled={Boolean(motorBusy)}>{motorBusy === "back" ? "Going back" : `Back to ${motor.back_to}`}</button>{/if}
          {#if motorSaid}<span class="hint">{motorSaid}</span>{/if}
        </div>
        {#if motor.log.length}
          <ul class="diary">
            {#each motor.log as entry (entry.at)}<li><b>{day(entry.at)}</b> {entry.text}</li>{/each}
          </ul>
        {/if}
      </section>
    {/if}

    <section>
      <h2>Updates</h2>
      <p class="hint">
        {#if version?.git || version?.setup}This is version {version.number}, from {version.date} ({version.commit}).{:else}This copy cannot update itself. The setup on the app's page brings one that can.{/if}
      </p>
      {#if app.update?.behind}
        <div class="news">
          <b>{app.update.behind === 1 ? "A new version is ready" : `A new version is ready, with ${app.update.behind} changes`}</b>
          <ul>
            {#each app.update.changes.slice(0, 8) as change, i (i)}<li>{change}</li>{/each}
          </ul>
          {#if app.update.changes.length > 8}<p class="hint">And {app.update.changes.length - 8} more.</p>{/if}
          {#if app.update.can_update}
            <div class="line wrap">
              <button class="big small" onclick={update} disabled={updating || !windowApi()}>{updating ? version?.setup ? "Getting the update" : "Starting the update" : "Update and restart"}</button>
              <span class="hint">The app closes, updates in a small window of its own, and opens again. Your downloads and settings stay.</span>
            </div>
          {:else}
            <p class="hint">{app.update.reason}</p>
          {/if}
        </div>
      {:else if app.update}
        <p class="hint"><b class="ok">You have the newest version.</b></p>
      {/if}
      {#if version?.git || version?.setup}
        <div class="line"><button class="key" onclick={() => checkForUpdate()} disabled={app.updateChecking}>{app.updateChecking ? "Looking on GitHub" : "Check for updates"}</button></div>
      {/if}
    </section>

    <section>
      <h2>What the app needs</h2>
      <ul class="checks">
        {#each app.status?.checks ?? [] as check (check.name)}
          <li class:bad={!check.ok}>
            <b>{check.ok ? "OK" : check.required ? "Missing" : "Not set up"}</b>
            <span><strong>{check.name}</strong> {check.detail}{#if !check.ok && check.fix}<br><em>{check.fix}</em>{/if}</span>
          </li>
        {/each}
      </ul>
      <div class="line"><button class="key" onclick={() => attempt(refreshStatus)}>Check again</button></div>
    </section>
  </div>
</div>

<style>
  .scroll { mask-image: linear-gradient(to bottom, #000 calc(100% - 26px), transparent); overflow-y: auto; min-height: 0; flex: 1; display: grid; gap: 26px; align-content: start; padding: 2px 14px 16px 2px; }
  section { display: grid; gap: 12px; max-width: 760px; }
  h2 { font: 400 28px/1 var(--font-display); letter-spacing: .5px; }
  .field { display: grid; gap: 5px; min-width: 0; }
  .field > span:first-child { font-size: 14px; font-weight: 700; color: var(--ink-soft); }
  .pair { display: grid; grid-template-columns: 1fr 1fr; gap: 12px; }
  .line { display: flex; gap: 10px; align-items: center; min-width: 0; }
  .line.wrap { flex-wrap: wrap; gap: 10px 14px; }
  .hint { color: var(--ink-soft); font-size: 14px; }
  code { font: 600 15px/1.4 Consolas, monospace; background: var(--edge); padding: 9px 12px; border-radius: var(--r-s); user-select: text; overflow-wrap: anywhere; }
  .ok { color: var(--good); }
  .checks { list-style: none; margin: 0; padding: 0; display: grid; gap: 8px; }
  .checks li { display: grid; grid-template-columns: 92px minmax(0, 1fr); gap: 12px; align-items: start; font-size: 14px; color: var(--ink-soft); overflow-wrap: anywhere; }
  .checks b { color: var(--good); font: 400 20px/1.2 var(--font-display); }
  .checks .bad b { color: var(--rose); }
  .checks strong { color: var(--ink); }
  .checks em { font-style: normal; color: var(--ink); }
  .head .big { font-size: 24px; padding: 8px 18px 10px; box-shadow: 0 5px 0 var(--edge); }
  .diary { list-style: none; margin: 0; padding: 0 0 0 14px; display: grid; gap: 4px; font-size: 14px; color: var(--ink-soft); box-shadow: inset 3px 0 0 var(--raised); }
  .diary b { color: var(--ink); font-weight: 700; margin-right: 6px; }
  .bad { color: var(--rose); font-weight: 700; }
  code.grow { flex: 1; min-width: 0; }
  .big.small { font-size: 24px; padding: 8px 18px 10px; }
  .news { display: grid; gap: 10px; background: var(--raised); border-radius: var(--r-m); padding: 14px 16px; box-shadow: 0 4px 0 var(--edge); }
  .news b { font: 400 24px/1.1 var(--font-display); color: var(--accent); }
  .news ul { margin: 0; padding-left: 20px; display: grid; gap: 2px; font-size: 14px; color: var(--ink-soft); }
  .sung { display: grid; grid-template-columns: 160px auto minmax(0, 1fr); gap: 4px 14px; align-items: center; }
  .sung .bar { height: 12px; background: var(--edge); border-radius: 6px; overflow: hidden; }
  .sung .bar i { display: block; height: 100%; background: var(--good); transition: width 300ms; }
  .sung .looking i { background: var(--accent); }
</style>
