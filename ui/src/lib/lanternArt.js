// The drawings of the lantern tree, made here in code and kept once they are made. One art pixel is 3 screen
// pixels, like the forest picture behind. Brown is only one colour of many: the evening colours everything blue.

const NIGHT = "#15183f";
const BARK = ["#a2683c", "#7d4a2a", "#5c3520", "#3d2216", "#27140c"].map((colour, i) => mix(colour, NIGHT, 0.3 + i * 0.05));
const NEEDLES = ["#2b9470", "#14614f", "#0b3a3a"];
const GRASS = ["#1f7a58", "#0f4a3f", "#0b3536"];
const EARTH = ["#1a2650", "#121b3e", "#0c1330"];
const DITHER = [[0, 8, 2, 10], [12, 4, 14, 6], [3, 11, 1, 9], [15, 7, 13, 5]];

function rgb(hex) { return [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16)); }
export function mix(a, b, t) {
  const to = rgb(b);
  return "#" + rgb(a).map((v, i) => Math.round(v + (to[i] - v) * t).toString(16).padStart(2, "0")).join("");
}
export const dithered = (x, y, amount) => amount * 16 > DITHER[((y % 4) + 4) % 4][((x % 4) + 4) % 4] + 0.5;
export function random(seed) {
  let s = seed * 7919 + 17;
  return () => ((s = (s * 16807) % 2147483647) / 2147483647);
}

/** Draws width by height art pixels. scale: how much bigger the picture itself is made, for things that turn or grow. */
export function art(width, height, draw, scale = 1) {
  const small = document.createElement("canvas");
  small.width = width;
  small.height = height;
  const context = small.getContext("2d");
  const image = context.createImageData(width, height);
  const dot = (x, y, colour) => {
    x = Math.round(x);
    y = Math.round(y);
    if (x < 0 || y < 0 || x >= width || y >= height) return;
    const at = (y * width + x) * 4;
    [image.data[at], image.data[at + 1], image.data[at + 2]] = rgb(colour);
    image.data[at + 3] = 255;
  };
  dot.rect = (x, y, w, h, colour) => {
    for (let j = y; j < y + h; j++) for (let i = x; i < x + w; i++) dot(i, j, typeof colour === "function" ? colour(i, j) : colour);
  };
  draw(dot);
  context.putImageData(image, 0, 0);
  if (scale === 1) return small.toDataURL();
  const big = document.createElement("canvas");
  big.width = width * scale;
  big.height = height * scale;
  const enlarged = big.getContext("2d");
  enlarged.imageSmoothingEnabled = false;
  enlarged.drawImage(small, 0, 0, big.width, big.height);
  return big.toDataURL();
}

const made = new Map();
export function once(key, make) {
  if (!made.has(key)) made.set(key, make());
  return made.get(key);
}

/** A lantern: warm brass, or cold grey while nothing of its playlist is on this PC. */
export const lantern = (cold) => once(`lantern ${cold}`, () => art(34, 44, (dot) => {
  const m = cold ? ["#77858f", "#4d5a66", "#2f3944", "#1a222b"] : ["#f0c47c", "#b8813f", "#7a4d24", "#3b2412"];
  dot.rect(16, 0, 2, 2, m[1]);
  dot.rect(14, 2, 6, 1, m[0]);
  dot.rect(14, 3, 1, 2, m[1]);
  dot.rect(19, 3, 1, 2, m[2]);
  for (let y = 0; y < 5; y++) {   // the roof
    const w = 12 + y * 4;
    dot.rect(17 - w / 2, 4 + y, w, 1, (x) => (y === 0 || x < 17 - w / 4 ? m[0] : x < 17 + w / 4 ? m[1] : m[2]));
  }
  dot.rect(1, 9, 32, 2, (x, y) => (y === 9 ? m[1] : m[3]));
  dot.rect(2, 11, 30, 26, (x) => (x === 2 ? m[0] : x === 3 ? m[2] : x === 31 ? m[3] : x === 30 ? m[1] : "#020f08"));
  dot.rect(1, 37, 32, 3, (x, y) => (y === 37 ? m[0] : y === 38 ? m[1] : m[3]));
  dot.rect(6, 40, 22, 2, (x, y) => (y === 40 ? m[2] : m[3]));
  dot.rect(15, 42, 4, 2, m[2]);
}, 6));

/** How a branch bends, in art pixels: up a little, then down. t: how far out, 0 to 1. */
export const sag = (t) => Math.round(9 * t * t - 5 * Math.sin(t * Math.PI));

/** Pine boughs: a flat fan of needles, dark underneath and lit on top. */
function needles(dot, x0, y0, length, side, thick, seed) {
  const next = random(seed);
  for (let i = 0; i < length; i++) {
    const t = i / length;
    const h = thick * (1 - t * 0.85) * (0.55 + 0.45 * ((i % 9) / 9)) + next();
    for (let k = -h * 0.35; k < h; k++) dot(x0 + side * i, y0 + t * t * 7 + k, NEEDLES[k < -h * 0.1 ? 0 : k < h * 0.4 ? 1 : 2]);
  }
}

/** A branch, length art pixels long and 34 high. side: -1 grows to the left, 1 to the right. */
export const branch = (length, side, seed) => once(`branch ${length} ${side} ${seed}`, () => art(length, 34, (dot) => {
  const at = (i) => (side > 0 ? i : length - 1 - i);
  const next = random(seed);
  for (let i = 0; i < 5; i++) needles(dot, at(Math.round(length * (0.1 + i * 0.17))), 11 + sag(0.1 + i * 0.17), Math.round(length * 0.24), side, 8, seed + i);
  for (let i = 0; i < length; i++) {
    const t = i / length;
    const flare = i < 8 ? 8 - i : 0;   // thicker where it leaves the trunk
    const h = Math.max(2, Math.round(9 - 7 * t + flare * 0.7));
    const y = 12 + sag(t) - Math.round(flare * 0.3);
    for (let k = 0; k < h; k++) dot(at(i), y + k, BARK[k === 0 ? 0 : k < h * 0.45 ? 1 : k < h - 1 ? 2 : 4]);
    if (next() < 0.2) dot(at(i), y + 2, BARK[3]);
  }
  for (let i = 0; i < 7; i++) {
    const t = 0.16 + i * 0.135;
    needles(dot, at(Math.round(length * t)), 9 + sag(t) + (i % 2) * 2, 13 + Math.round(next() * 7), i % 3 ? side : -side, 5, seed + 20 + i);
  }
  needles(dot, at(Math.round(length * 0.86)), 13 + sag(0.86), Math.round(length * 0.14), side, 6, seed + 40);
}));

/** The trunk's bark, repeating every 240 art pixels. */
export const trunk = (width) => once(`trunk ${width}`, () => art(width, 240, (dot) => {
  const next = random(6);
  const cracks = [];
  for (let x = 0; x < width; x++) {
    const rows = new Set();
    if (next() < 0.46) {
      let y = Math.floor(next() * 30);
      const end = y + 216;
      while (y < end) {
        const n = 8 + Math.floor(next() * 26);
        for (let k = 0; k < n && y + k < end; k++) rows.add((y + k) % 240);
        y += n + 5 + Math.floor(next() * 18);
      }
    }
    cracks.push(rows);
  }
  for (let y = 0; y < 240; y++) for (let x = 0; x < width; x++) {
    const s = x / (width - 1);
    let step = s < 0.04 ? 0 : s < 0.26 ? 1 : s < 0.74 ? 2 : 3;
    if (Math.abs(s - 0.26) < 0.05 && dithered(x, y, 0.5)) step = 3 - step;
    if (Math.abs(s - 0.74) < 0.05) step = dithered(x, y, 0.5) ? 2 : 3;
    if (cracks[x].has(y)) step++;
    else if (x && cracks[x - 1].has(y) && s < 0.74) step--;
    dot(x, y, BARK[Math.max(0, Math.min(4, step))]);
  }
}));

/** The foot of the tree: the trunk spreading into the grass, and with roots, the first bit of earth under it.
    from, to: where the trunk is. 44 art pixels high, 74 with the earth. */
export const ground = (width, from, to, deep) => once(`ground ${width} ${from} ${to} ${deep}`, () => art(width, deep ? 74 : 44, (dot) => {
  const next = random(4);
  if (deep) dot.rect(0, 40, width, 34, (x, y) => EARTH[dithered(x, y, (y - 42) / 26) ? 1 : 0]);
  for (let y = 0; y < 44; y++) {
    const spread = Math.round((Math.max(0, y - 2) / 38) ** 2.4 * 24);
    for (let k = 0; k < spread; k++) {
      dot(from - 1 - k, y, BARK[k > spread - 2 ? 0 : dithered(k, y, 0.4) ? 1 : 2]);
      dot(to + k, y, BARK[k > spread - 3 ? 4 : 3]);
    }
  }
  for (let x = 0; x < width; x++) {
    const top = 26 + Math.round(1.5 * Math.sin(x / 11) + Math.sin(x / 4.3));
    for (let y = top; y < 44; y++) dot(x, y, y === top && next() < 0.5 ? GRASS[0] : GRASS[next() < 0.05 ? 2 : 1]);
    if (next() < 0.4) dot(x, top - 1, GRASS[0]);
    if (deep) for (let y = 44; y < 45 + next() * 3; y++) dot(x, y, GRASS[2]);
  }
  if (!deep) return;
  for (let i = 0; i < 9; i++) {   // roots, feeling their way down and out
    const side = i % 2 ? 1 : -1;
    let x = (from + to) / 2 + side * (3 + i * 3.4);
    let y = 43;
    let thick = 4 - i * 0.25;
    const lean = side * (0.35 + i * 0.22);
    while (y < 74 && thick > 0.6) {
      dot.rect(Math.round(x), Math.round(y), Math.ceil(thick), 1, (a) => BARK[a - Math.round(x) < 1 ? 1 : a - Math.round(x) < thick - 1 ? 2 : 3]);
      x += lean + (next() - 0.5) * 1.4;
      y += 0.7;
      thick -= 0.055;
    }
  }
}));

/** The earth further down: dark blue, with a stone here and there. */
export const earth = () => once("earth", () => art(96, 96, (dot) => {
  const next = random(11);
  dot.rect(0, 0, 96, 96, EARTH[1]);
  for (let i = 0; i < 210; i++) dot(next() * 96, next() * 96, EARTH[next() < 0.35 ? 0 : 2]);
  for (let i = 0; i < 4; i++) {
    const x = Math.floor(4 + next() * 84);
    const y = Math.floor(4 + next() * 86);
    dot.rect(x, y, 4, 2, "#27346a");
    dot.rect(x + 1, y - 1, 2, 1, "#34437d");
    dot.rect(x, y + 2, 4, 1, EARTH[2]);
  }
}));

/** The basket that climbs the trunk: its ropes, and the tub in front of whoever sits in it. */
export const ropes = () => once("ropes", () => art(20, 26, (dot) => {
  dot.rect(9, 0, 2, 4, "#d9a066");
  for (let i = 0; i < 8; i++) { dot(9 - i, 4 + i, "#d9a066"); dot(10 + i, 4 + i, "#d9a066"); }
  dot.rect(2, 12, 1, 5, "#d9a066");
  dot.rect(17, 12, 1, 5, "#d9a066");
}, 6));
export const tub = () => once("tub", () => art(20, 26, (dot) => {
  dot.rect(1, 17, 18, 8, (x, y) => ((x + (y >> 1) * 2) % 4 < 2 ? "#b9793f" : "#8f5a2e"));
  dot.rect(0, 16, 20, 2, (x, y) => (y === 16 ? "#e0ae70" : "#a2683c"));
  dot.rect(2, 25, 16, 1, "#27140c");
  dot.rect(18, 18, 1, 7, "#3d2216");
}, 6));

/** The chest between the roots, where the song lists are kept. Painted blue, with brass on it; open it glows. */
export const chest = (open) => once(`chest ${open}`, () => art(30, 28, (dot) => {
  const paint = ["#4a8fa3", "#2f6b83", "#1f4c68", "#15304c"];
  const brass = ["#ffdf9a", "#e0ae5c", "#8f6430"];
  const line = "#070a20";
  const plank = (x, y) => (y % 4 === 3 ? paint[3] : x < 5 ? paint[0] : x < 21 ? paint[1] : paint[2]);
  dot.rect(1, 15, 28, 13, line);
  dot.rect(2, 16, 26, 11, plank);
  if (open) {
    dot.rect(3, 1, 24, 9, line);
    dot.rect(2, 3, 26, 7, line);
    dot.rect(4, 2, 22, 7, (x, y) => (y < 4 ? paint[2] : paint[3]));
    dot.rect(3, 9, 24, 7, line);
    dot.rect(4, 10, 22, 6, (x, y) => (dithered(x, y, (y - 8) / 7) ? "#fff3b0" : "#d99a3c"));
    for (const x of [6, 13, 21]) { dot.rect(x, 12, 5, 4, "#fff8e0"); dot.rect(x + 1, 13, 3, 1, "#8fa3c8"); }   // the lists in it
  } else {
    dot.rect(3, 6, 24, 10, line);
    dot.rect(1, 9, 28, 7, line);
    dot.rect(4, 7, 22, 2, paint[0]);
    dot.rect(2, 9, 26, 6, (x, y) => (y === 9 ? paint[0] : plank(x, y)));
  }
  const top = open ? 16 : 7;
  for (const x of [5, 22]) dot.rect(x, top, 3, 27 - top, (at, y) => (at === x ? brass[0] : at === x + 1 ? brass[1] : brass[2]));
  dot.rect(1, 15, 28, 2, (x, y) => (y === 15 ? brass[0] : brass[2]));
  dot.rect(13, open ? 17 : 14, 4, 5, (x) => (x === 13 ? brass[0] : brass[1]));
  dot.rect(14, open ? 18 : 16, 2, 2, line);
}, 6));

/** Liked Songs has no cover of its own that Spotify hands out. */
const HEART = [".xxx...xxx.", "xxxxx.xxxxx", "xxxxxxxxxxx", "xxxxxxxxxxx", ".xxxxxxxxx.", "..xxxxxxx..", "...xxxxx...", "....xxx....", ".....x....."];
export const heart = () => once("heart", () => art(24, 24, (dot) => {
  dot.rect(0, 0, 24, 24, (x, y) => (dithered(x, y, (x + y) / 46) ? "#6fb7e8" : "#6a3fd0"));
  HEART.forEach((row, y) => [...row].forEach((letter, x) => letter === "x" && dot(6 + x, 7 + y, "#ffffff")));
}, 6));
