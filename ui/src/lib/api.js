// The only file that talks to the engine. Screens call these functions and know nothing about addresses.

// The engine hands the window a one-time session token after the # in the address.
// It is kept for this session only and removed from the address bar right away.
let token = "";
try {
  const fromAddress = new URLSearchParams(location.hash.slice(1)).get("token");
  if (fromAddress) {
    sessionStorage.setItem("token", fromAddress);
    history.replaceState(null, "", location.pathname);
  }
  token = fromAddress || sessionStorage.getItem("token") || "";
} catch {
  token = "";
}

async function call(method, path, body) {
  let response;
  try {
    response = await fetch(path, {
      method,
      headers: body === undefined ? { "X-Token": token } : { "X-Token": token, "Content-Type": "application/json" },
      body: body === undefined ? undefined : JSON.stringify(body),
    });
  } catch {
    throw new Error("The engine is not answering. Close the app and open it again.");
  }
  let data = null;
  try { data = await response.json(); } catch { /* no body */ }
  if (!response.ok) throw new Error((data && data.detail) || `Something went wrong (${response.status}).`);
  return data;
}

export const api = {
  status: () => call("GET", "/api/status"),
  settings: () => call("GET", "/api/settings"),
  saveSettings: (changes) => call("PUT", "/api/settings", changes),
  spotifyLogin: () => call("POST", "/api/spotify/login"),
  spotifyLogout: () => call("POST", "/api/spotify/logout"),
  spotifyStop: () => call("POST", "/api/spotify/stop"),
  spotifyDashboard: () => call("POST", "/api/spotify/dashboard"),
  resolve: (link) => call("POST", "/api/resolve", { link }),
  enqueue: (request) => call("POST", "/api/queue", request),
  lyrics: () => call("GET", "/api/lyrics"),
  queue: () => call("GET", "/api/queue"),
  pace: () => call("GET", "/api/queue/pace"),
  tryNow: () => call("POST", "/api/queue/try-now"),
  pauseAll: () => call("POST", "/api/queue/pause-all"),
  resumeAll: () => call("POST", "/api/queue/resume-all"),
  cancelAll: () => call("POST", "/api/queue/cancel-all"),
  job: (id, action) => call("POST", `/api/jobs/${id}/${action}`),
  matches: (id, query = "") => call("GET", `/api/jobs/${id}/matches${query ? `?q=${encodeURIComponent(query)}` : ""}`),
  rematch: (id, videoId) => call("POST", `/api/jobs/${id}/rematch`, { video_id: videoId }),
  listen: (videoId, kind = "") => call("POST", "/api/listen", { video_id: videoId, kind }),
  hear: (videoId) => call("POST", "/api/hear", { video_id: videoId }),
  hearStop: () => call("POST", "/api/hear/stop"),
  putAwayWaiting: () => call("GET", "/api/put-away"),
  putAway: (folders) => call("POST", "/api/put-away", { folders }),
  putAwayUndo: () => call("POST", "/api/put-away/undo"),
  phoneMissing: (phone = "") => call("GET", `/api/to-phone${phone ? `?phone=${encodeURIComponent(phone)}` : ""}`),
  phoneSend: (phone, folders) => call("POST", "/api/to-phone", { phone, folders }),
  phoneStop: () => call("POST", "/api/to-phone/stop"),
  playlists: () => call("GET", "/api/playlists"),
  playlist: (id) => call("GET", `/api/playlists/one?id=${encodeURIComponent(id)}`),
  playlistsLook: () => call("POST", "/api/playlists/look"),
  playlistsFreshen: () => call("POST", "/api/playlists/look", { quiet: true }),
  playlistsGet: (ids, songs) => call("POST", "/api/playlists/get", { ids, songs }),
  playlistsHang: (id, up) => call("POST", "/api/playlists/hang", { id, up }),
  playlistPlay: (id) => call("POST", "/api/playlists/play", { id }),
  playlistShow: (id) => call("POST", "/api/playlists/show", { id }),
  present: (id) => call("GET", `/api/present?id=${encodeURIComponent(id)}`),
  presentWrap: (card) => call("POST", "/api/present", card),
  presentStop: () => call("POST", "/api/present/stop"),
  presentOpen: (folder, what) => call("POST", "/api/present/open", { folder, what }),
  presents: () => call("GET", "/api/presents"),
  playlistPhone: (id) => call("GET", `/api/playlists/phone?id=${encodeURIComponent(id)}`),
  playlistToPhone: (id, phone) => call("POST", "/api/playlists/phone", { id, phone }),
  playlistsAdd: (link) => call("POST", "/api/playlists/add", { link }),
  listsKeep: () => call("POST", "/api/song-lists/keep"),
  listsShow: () => call("POST", "/api/song-lists/show"),
  listRead: (list) => call("POST", "/api/song-lists/read", list),
  listLoad: (list) => call("POST", "/api/song-lists/load", list),
  engine: () => call("GET", "/api/engine"),
  engineAction: (action) => call("POST", `/api/engine/${action}`),
  updateCheck: () => call("GET", "/api/update"),
  updateStart: () => call("POST", "/api/update"),
  history: (search, offset, limit, only = "") =>
    call("GET", `/api/history?search=${encodeURIComponent(search)}&offset=${offset}&limit=${limit}${only ? `&only=${only}` : ""}`),
  failedCount: () => call("GET", "/api/history/failed"),
  testYoutubeLogin: () => call("POST", "/api/youtube-login/test"),
  forget: (id) => call("DELETE", `/api/history/${id}`),
};

/** Address of the small on-disk copy of a cover. The engine fetches and shrinks it once. */
export function coverSrc(url, wide = false) {
  return url ? `/api/cover?u=${encodeURIComponent(url)}${wide ? "&shape=wide" : ""}&token=${token}` : "";
}

/** Where the sound of a possible match is, once it was fetched. */
export const soundOf = (id) => `/api/hear/sound?id=${encodeURIComponent(id)}&token=${token}`;

/** Live updates from the engine. The browser reconnects by itself if the stream drops. */
export function openEvents(handlers) {
  const source = new EventSource(`/api/events?token=${token}`);
  let opened = false;
  source.onopen = () => {
    if (opened) handlers.reconnected?.();
    opened = true;
  };
  for (const type of ["job", "progress", "spotify", "notice", "pace", "engine", "library", "phone", "playlists", "kept", "present", "hearing", "lyrics"]) {
    source.addEventListener(type, (event) => handlers[type]?.(JSON.parse(event.data)));
  }
  return source;
}

/** The window itself (minimise, close, folder picker). Missing when the UI is opened in a normal browser. */
export function windowApi() {
  return window.pywebview?.api ?? null;
}
