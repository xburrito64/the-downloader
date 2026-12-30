export function duration(seconds) {
  if (!seconds) return "";
  const total = Math.round(seconds);
  const h = Math.floor(total / 3600);
  const m = Math.floor((total % 3600) / 60);
  const s = String(total % 60).padStart(2, "0");
  return h ? `${h}:${String(m).padStart(2, "0")}:${s}` : `${m}:${s}`;
}

export function speed(bytesPerSecond) {
  if (!bytesPerSecond) return "";
  if (bytesPerSecond >= 1_000_000) return `${(bytesPerSecond / 1_000_000).toFixed(1)} MB/s`;
  return `${Math.max(1, Math.round(bytesPerSecond / 1000))} kB/s`;
}

export function plural(count, word) {
  return `${count} ${word}${count === 1 ? "" : "s"}`;
}

/** A stand-in colour pair for an item without a cover, always the same for the same text. */
export function tint(text) {
  let hash = 0;
  for (let i = 0; i < text.length; i++) hash = (hash * 31 + text.charCodeAt(i)) | 0;
  const hue = Math.abs(hash) % 360;
  return `linear-gradient(135deg, hsl(${hue} 55% 42%), hsl(${(hue + 50) % 360} 60% 28%))`;
}

/** A rough time to go, never more exact than the guess behind it: "about 25 min left". */
export function timeLeft(seconds) {
  if (!seconds) return "";
  if (seconds < 60) return "less than a minute left";
  const minutes = seconds / 60;
  if (minutes < 10) return `about ${Math.round(minutes)} min left`;
  if (minutes < 57.5) return `about ${Math.round(minutes / 5) * 5} min left`;
  const tens = Math.round(minutes / 10);
  const h = Math.floor(tens / 6);
  return `about ${h} h${tens % 6 ? ` ${(tens % 6) * 10} min` : ""} left`;
}

/** A time on the clock to say "at about" to: the next full five minutes, the way this PC writes the time. */
export function clock(seconds) {
  return new Date(Math.ceil(seconds / 300) * 300_000).toLocaleTimeString([], { hour: "numeric", minute: "2-digit" });
}

/** What the queue is waiting for, in a few words. The same in the Queue and in the status bar. */
export const HOLDS = {
  slow: "YouTube needs a break",
  signin: "YouTube wants a login right now",
  offline: "No internet",
  repair: "The app is checking itself",
  broken: "YouTube changed something",
};

/** A day, written out the same way everywhere: "Nov 17, 2026". Takes seconds since 1970, as the engine sends them. */
export function day(seconds) {
  if (!seconds) return "";
  return new Date(seconds * 1000).toLocaleDateString("en-US", { month: "short", day: "numeric", year: "numeric" });
}
