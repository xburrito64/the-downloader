// The village of the settings page, drawn in code like the lantern tree. One art pixel is 3 screen pixels, like the
// forest behind it. A bigger house is drawn bigger, never stretched, so its pixels stay the size of the forest's.
import { art, dithered, mix, once, random } from "../lib/lanternArt.js";

const NIGHT = "#15183f";
const night = (colour, much = .2) => mix(colour, NIGHT, much);
const CREAM = ["#fdf3dc", "#e6d5b8", "#b7a28e", "#7d6c70", "#4f4358"].map((c, i) => night(c, .24 + i * .03));
const LIGHT = ["#fff3b0", "#ffd75e", "#f0a53c"], DARK = ["#2b3266", "#1d2350", "#141838"];
const WOOD = ["#c98a52", "#8f5a34", "#5c3520", "#331d14"].map((c) => night(c, .2));
const MOSS = ["#2f7d55", "#1b5a48", "#123f3f"];
const HATS = {
  songs: ["#ffe08a", "#f2b23c", "#c07a22", "#7a4618"], along: ["#e4ccff", "#b48cf0", "#7f58c0", "#4c3286"],
  spotify: ["#b9f5c9", "#5fcf88", "#2f8f62", "#1c5a4a"], youtube: ["#ffb8a4", "#ff7a66", "#c4503f", "#7c2d34"], app: ["#ffb3d6", "#ff7fb6", "#c4467f", "#7a2a5a"],
};
for (const id in HATS) HATS[id] = HATS[id].map((c, i) => night(c, .07 + i * .05));

export const HOUSE = { w: 54, h: 60 };
/** What touches the ground, for shadows, grass and the way to the door: [middle, half its width] of each foot, and the door. */
export const FEET = {
  songs: { feet: [[27, 15]], door: [23, 9] }, along: { feet: [[32, 12], [10, 7]], door: [28, 9] }, spotify: { feet: [[27, 11]], door: [23, 9] },
  youtube: { feet: [[27, 16]], door: [16, 8] }, app: { feet: [[27, 16]], door: [24, 7] },
};

/** One house. lit: somebody is home. k: how big, 1 is 54 by 60 art pixels. */
export const house = (id, lit, k) => once(`house ${id} ${lit} ${k}`, () => {
  const S = (v) => Math.round(v * k), W = S(HOUSE.w), H = S(HOUSE.h), cells = new Map(), dice = random(id.length + 3);
  const at = (x, y) => y * 1000 + x;
  const dot = (x, y, colour) => { x = Math.round(x); y = Math.round(y); if (x >= 0 && y >= 0 && x < W && y < H) cells.set(at(x, y), colour); };
  const rect = (x, y, w, h, colour) => { for (let j = y; j < y + h; j++) for (let i = x; i < x + w; i++) dot(i, j, typeof colour === "function" ? colour(i, j) : colour); };
  const c = HATS[id], ground = H - 1, cx = S(27);

  const spot = (x, y, w, h) => {
    for (let j = 0; j < h; j++) for (let i = 0; i < w; i++) {
      const round = w > 2 && Math.hypot((i + .5) / w * 2 - 1, (j + .5) / h * 2 - 1) > 1.05;
      if (!round) dot(x + i, y + j, j >= h - Math.max(1, S(1)) || i >= w - Math.max(1, S(1)) ? CREAM[2] : CREAM[0]);
    }
  };
  /** The upper half of a mushroom: light from the left, spots, and its shadow side. */
  const hat = (mx, base, rx, ry, spots) => {
    mx = S(mx); base = S(base); rx = S(rx); ry = S(ry);
    for (let y = -ry; y <= 0; y++) {
      const half = Math.round(rx * Math.sqrt(1 - (y / ry) ** 2));
      for (let x = -half; x < half; x++) {
        const shade = (x / rx + 1) * .8 + (y / ry + 1) * 1.15, step = Math.min(3, Math.floor(shade));
        dot(mx + x, base + y, c[Math.min(3, step + (dithered(mx + x, base + y, shade - Math.floor(shade)) ? 1 : 0))]);
      }
    }
    for (const [sx, sy, w, h] of spots) spot(mx + S(sx), base + S(sy), S(w), S(h));
    rect(mx - rx + 1, base + 1, 2 * rx - 2, 1, c[3]);
    rect(mx - rx + S(4), base + 2, 2 * (rx - S(4)), S(1), CREAM[4]);
  };
  const stem = (mx, top, half) => {
    mx = S(mx); top = S(top); half = S(half);
    for (let y = top; y <= ground; y++) {
      const low = ground - y, w = half + (low < S(5) ? Math.round((S(5) - low) / 2.2) : 0);
      for (let x = -w; x < w; x++) {
        // rounder towards the right, in the hat's shade at the top, and darker again down by the grass
        const t = (x + w) / (2 * w) * 2.5 + (y < top + S(6) ? 1 - (y - top) / S(6) : 0) + (low < S(7) ? (1 - low / S(7)) * 1.1 : 0);
        dot(mx + x, y, CREAM[Math.min(4, Math.floor(t) + (dithered(mx + x, y, t % 1) ? 1 : 0))]);
      }
    }
    for (let i = 0; i < 5 * k * k; i++) {   // a few stones in the wall
      const x = mx - half + 2 + Math.floor(dice() * (2 * half - 6)), y = top + S(7) + Math.floor(dice() * (ground - top - S(12)));
      rect(x, y, 3, 1, CREAM[3]); dot(x + 3, y - 1, CREAM[3]);
    }
    for (let x = -half - S(3); x < half + S(3); x++) {   // moss climbs up from the grass
      const high = Math.floor(dice() * dice() * S(7)) + (dice() > .4 ? 1 : 0);
      for (let y = 0; y < high; y++) if (cells.has(at(mx + x, ground - y))) dot(mx + x, ground - y, MOSS[y === high - 1 ? (x < 0 ? 0 : 1) : 2]);
    }
  };
  /** Warm light on the wall around a window. */
  const warm = (x, y, w, h) => {
    if (!lit) return;
    const r = S(5);
    for (let j = y - r; j < y + h + r; j++) for (let i = x - r; i < x + w + r; i++) {
      const far = Math.hypot(Math.max(x - i, 0, i - x - w + 1), Math.max(y - j, 0, j - y - h + 1)) / r, old = cells.get(at(i, j));
      if (old && CREAM.includes(old) && far < 1) dot(i, j, mix(old, "#ffbe5c", dithered(i, j, 1 - far) ? .42 : .14));
    }
  };
  const pane = (x, y, w, h) => {
    x = S(x); y = S(y); w = S(w); h = S(h); const f = Math.max(1, Math.round(k * .7)), g = lit ? LIGHT : DARK;
    warm(x - f, y - f, w + 2 * f, h + 2 * f);
    rect(x - f, y - f, w + 2 * f, h + 2 * f, WOOD[2]);
    rect(x, y, w, h, (i, j) => g[i - x + j - y < w * .4 ? 0 : i - x + j - y < w ? 1 : 2]);
    if (w > 4) { rect(x + (w >> 1), y, 1, h, WOOD[2]); rect(x, y + (h >> 1), w, 1, WOOD[2]); }
    rect(x - f, y + h + f, w + 2 * f, 1, WOOD[0]);
  };
  const door = (x, w, h) => {
    x = S(x); w = S(w); h = S(h); const top = ground - h, plank = Math.max(3, S(3));
    rect(x - 1, top, w + 2, h + 1, WOOD[3]);
    rect(x, top + 1, w, h, (i) => (i === x ? WOOD[0] : (i - x) % plank === plank - 1 ? WOOD[2] : WOOD[1]));
    dot(x - 1, top, CREAM[3]); dot(x + w, top, CREAM[3]);
    rect(x + S(2), top + S(3), w - 2 * S(2), S(3), lit ? LIGHT[1] : DARK[0]);
    rect(x + w - S(2), ground - (h >> 1) + S(2), Math.max(1, S(.8)), Math.max(1, S(.8)), LIGHT[1]);
  };
  const disc = (mx, r, label) => {
    mx = S(mx); r = S(r); const my = ground - r + 1;
    for (let y = -r; y <= r; y++) for (let x = -r; x <= r; x++) {
      const d = Math.hypot(x, y);
      if (d <= r + .3) dot(mx + x, my + y, d < .8 * k ? "#f8efd8" : d < r * .42 ? label : (x + y < -r * .5 && d > r * .6) || (d > r * .66 && d < r * .78) ? "#39406f" : "#0b0d22");
    }
  };

  if (id === "songs") {   // broad and golden, with its records outside
    stem(27, 32, 13); hat(27, 32, 24, 21, [[-14, -10, 6, 5], [-2, -18, 7, 4], [9, -9, 7, 6], [-5, -7, 4, 3], [18, -4, 3, 3]]);
    pane(15, 40, 5, 6); pane(34, 40, 5, 6); door(23, 9, 15); disc(46, 6, "#ff7fb6"); disc(6, 4, "#8fdcf0");
  } else if (id === "along") {   // a big one and a little one that comes along
    stem(32, 28, 10); hat(32, 28, 19, 21, [[-11, -9, 5, 5], [-1, -18, 6, 4], [6, -8, 6, 5], [-4, -5, 3, 2]]); pane(30, 34, 5, 5); door(28, 9, 14);
    stem(10, 46, 5); hat(10, 46, 9, 9, [[-5, -4, 3, 2], [1, -6, 3, 2]]); pane(8, 51, 4, 3);
  } else if (id === "spotify") {   // tall like a bell, with a lantern
    stem(27, 34, 9);
    for (let y = S(4); y <= S(34); y++) {
      const t = (y / k - 4) / 30, half = Math.round(k * (3 + 14 * Math.max(0, t) ** .8 + (t > .87 ? (t * 30 - 26) * .9 : 0)));
      for (let x = -half; x < half; x++) { const shade = (x / half + 1) * .95 + t * .8, s = Math.floor(shade); dot(cx + x, y, c[Math.max(0, Math.min(3, s + (dithered(cx + x, y, shade - s) ? 1 : 0)))]); }
    }
    rect(cx - S(19), S(34) + 1, 2 * S(19), 1, c[3]); rect(cx - S(2), S(2), S(4), S(4) - S(2) + 1, c[1]); rect(cx - S(11), S(34) + 2, 2 * S(11), S(1), CREAM[4]);
    for (const [x, y, w, h] of [[-8, 18, 5, 5], [2, 11, 4, 4], [5, 24, 6, 5], [-3, 27, 4, 3]]) spot(cx + S(x), S(y), S(w), S(h));
    pane(25, 38, 5, 4); door(23, 9, 14);
    const lx = cx + S(14), ly = S(41), lw = S(5), lh = S(6);
    rect(lx + (lw >> 1), S(35), 1, ly - S(35), WOOD[1]); rect(lx, ly, lw, 1, WOOD[0]); rect(lx, ly + 1, lw, lh, (x) => (x === lx || x === lx + lw - 1 ? WOOD[2] : lit ? LIGHT[0] : DARK[0])); rect(lx, ly + 1 + lh, lw, 1, WOOD[2]);
  } else if (id === "youtube") {   // flat and wide, with a chimney and a round window that plays
    rect(S(40), S(14), S(6), S(15), (x, y) => (y % 4 === 1 ? "#3c2440" : x < S(42) ? night("#c98a7a", .3) : night("#8a4a48", .3))); rect(S(39), S(12), S(8), S(2), night("#5a3038"));
    stem(27, 34, 14); hat(27, 34, 25, 15, [[-16, -7, 6, 4], [-4, -12, 7, 4], [8, -7, 6, 4], [-6, -4, 4, 2]]); door(16, 8, 14);
    const mx = S(33), my = S(46), r = 6.3 * k, g = lit ? LIGHT : DARK; warm(mx - S(6), my - S(6), S(12), S(12));
    for (let y = -Math.ceil(r); y <= r; y++) for (let x = -Math.ceil(r); x <= r; x++) { const d = Math.hypot(x, y); if (d <= r) dot(mx + x, my + y, d > r - Math.max(1.1, k) ? WOOD[2] : g[x + y < -3 * k ? 0 : x + y < 3 * k ? 1 : 2]); }
    for (let x = 0; x < S(5); x++) { const half = Math.round((S(5) - 1 - x) * .8); rect(mx - S(2) + x, my - half, 1, 2 * half + 1, lit ? "#c4503f" : "#3b4478"); }
  } else {   // the mascot's own: it looks like it does
    stem(27, 32, 14); hat(27, 32, 23, 23, [[-14, -13, 7, 7], [-2, -21, 8, 4], [8, -12, 8, 7], [-7, -5, 4, 3], [18, -4, 3, 2]]);
    pane(17, 39, 5, 8); pane(32, 39, 5, 8); door(24, 7, 12);
  }
  return art(W, H, (put) => cells.forEach((colour, key) => put(key % 1000, Math.floor(key / 1000), colour)));
});

// ---- the forest floor, exactly as design/make_forest.py draws it: where the grass begins and where the path runs --------

const WIDE = 640, LOW = 400;
const wave = (x, ...parts) => parts.reduce((sum, [size, count, shift]) => sum + size * Math.sin(x * 2 * Math.PI * count / WIDE + shift), 0);
const grassAt = (x) => Math.floor(364 + wave(x, [3, 3, .4], [2, 7, 1.9]));
const pathAt = (x) => 379 + wave(x, [2.5, 2, 2.2], [1.2, 5, .3]);
const halfAt = (x) => 3.2 + wave(x, [.9, 4, 1.1], [.6, 9, 2]);

/** The middle of the dirt path at an art column, counted up from the window's bottom edge. */
export const pathRow = (x) => LOW - Math.round(pathAt(x));

/** How high above the window's bottom edge a house stands at art column x. back: a little further away. */
export function footing(x, half, back) {
  let low = 0;
  for (let i = -half; i <= half; i += 3) low = Math.max(low, grassAt(x + i));   // the lowest grass under it, so no corner hangs in the air
  return LOW - Math.round(Math.min(low + (back ? 3 : 6), pathAt(x) - halfAt(x) + 2));
}

export const ROWS = 62;
/** The ground around the houses, onto two canvases: back is under the houses, front (grass) is over their feet.
    from: the art column at the canvas' left. houses: { id, x, foot, k, lit }, x and foot in art pixels. post: the art column and row of the
    signpost's foot, if there is one. tint(row): the night over it. */
export function paintGround(back, front, from, houses, lamps, post, size, tint) {
  const b = back.getContext("2d"), f = front.getContext("2d"), top = LOW - ROWS;
  for (const one of [b, f]) one.clearRect(0, 0, back.width, ROWS);
  const put = (on, x, y, colour) => { on.fillStyle = colour; on.fillRect(Math.round(x) - from, Math.round(y) - top, 1, 1); };
  const ink = (colour, y) => { const [over, much] = tint(y); return mix(colour, over, much); };
  const pool = (x, y, rx, ry, colour, much) => {   // light on the ground, in the forest's own dots
    for (let j = -ry; j <= ry; j++) for (let i = -rx; i <= rx; i++) {
      const near = 1 - Math.hypot(i / rx, j / ry), row = Math.round(y + j), col = Math.round(x + i);
      if (near > 0 && row > grassAt(col) && dithered(col, row, near * 1.5)) put(b, col, row, `rgba(${colour}, ${(much * (.45 + near * .55)).toFixed(2)})`);
    }
  };
  const tuft = (on, x, y, high, lit) => { for (let j = 0; j <= high; j++) put(on, x, y - j, ink(j === high ? (lit ? "#1d7a45" : "#0f5a35") : j === 0 ? "#062f1b" : "#0a4428", y)); };

  for (const { id, x, foot, k, lit } of houses) {
    const S = (v) => Math.round(v * k), left = x - Math.floor(S(HOUSE.w) / 2), y = LOW - foot, dice = random(id.length * 7 + 5), { feet, door } = FEET[id];
    for (const [mid, half] of feet) {   // its shade: dark right under it, thinner towards the right
      for (let i = -S(half) - 3; i <= S(half) + S(14); i++) for (let j = -1; j < S(4) + 1; j++) {
        const side = i > S(half) ? 1 - (i - S(half)) / S(15) : i < -S(half) ? .5 : 1;
        if (dithered(left + S(mid) + i, y + j, side * (1.15 - j / (S(4) + 1)))) put(b, left + S(mid) + i, y + j, "rgba(3, 8, 28, .62)");
      }
    }
    // trodden earth from the door to the path
    const dx = left + S(door[0]), dw = S(door[1]), end = Math.ceil(pathAt(dx)), long = Math.max(1, end - y);
    for (let j = 0; j <= long; j++) {
      const wide = 1 + j / long * S(3), sway = Math.sin(j / 3) * .8;
      for (let i = -wide - 2; i < dw + wide + 2; i++) {
        const edge = Math.min(i + wide + 2, dw + wide + 2 - i) / 3;
        if (dithered(Math.round(dx + i), y + j, edge)) put(b, dx + i + sway, y + j, ink(dice() < .12 ? "#6b4426" : "#4a2e1c", y));
      }
    }
    if (lit) pool(dx + dw / 2, y + S(3), S(17), S(7), "255, 190, 92", .5);
    // the doorstep, and grass in front of the foot on both sides of it
    for (let i = -1; i < dw + 1; i++) { put(f, dx + i, y, ink(i < 1 ? "#d8c8ae" : "#a8967f", y)); put(f, dx + i, y + 1, ink("#4f4358", y)); }
    for (const [mid, half] of feet) for (let i = -S(half) - 4; i <= S(half) + 4; i++) {
      const col = left + S(mid) + i;
      if (col >= dx - 1 && col <= dx + dw) continue;
      const near = Math.abs(i) > S(half) - 3 ? 1.5 : 1;   // thicker at the corners
      if (dice() < .78) tuft(f, col, y + 1 + Math.floor(dice() * 2), Math.floor(dice() * dice() * 4.5 * near * Math.min(1.4, k)) + 1, dice() > .45);
      else put(f, col, y + 1, ink("#0a4428", y));
    }
    if (id === "songs") for (const mid of [6, 46]) for (let i = -S(3); i <= S(3); i++) if (dice() < .7) tuft(f, left + S(mid) + i, y + 1, Math.floor(dice() * 3), dice() > .5);
  }

  if (post) {   // the signpost is rammed into the ground: a little shade, and grass around it
    const dice = random(3), [x, y] = post;
    for (let i = -2; i < 9; i++) for (let j = -1; j < 2; j++) if (dithered(x + i, y + j, 1 - Math.abs(i - 1) / 9)) put(b, x + i, y + j, "rgba(3, 8, 28, .6)");
    for (let i = -3; i < 7; i++) tuft(b, x + i, y + 1, Math.floor(dice() * (i < -1 || i > 4 ? 2 : 5)) + (i < 0 || i > 3 ? 0 : 1), dice() > .5);
  }
  for (const [x, colour, glow] of lamps) {   // glowing mushrooms along the way, so the gaps are part of the village too
    const y = Math.min(grassAt(x) + 5, Math.round(pathAt(x) - halfAt(x)));
    const s = (v) => Math.round(v * Math.max(1, size * .85)), thick = s(2);
    pool(x, y, s(13), s(5), glow, .34);
    for (const [dx, tall, r] of [[0, s(7), s(3)], [s(5), s(4), s(2)]]) {
      for (let j = 0; j < tall; j++) for (let i = 0; i < thick; i++) put(b, x + dx + i, y - j, ink(i < thick / 2 ? "#f8efd8" : "#b7a28e", y));
      for (let j = 0; j < r; j++) for (let i = -r + (j === r - 1 ? 1 : 0); i < r + thick - (j === r - 1 ? 1 : 0); i++) put(b, x + dx + i, y - tall - j, j === 0 ? mix(colour, "#ffffff", .45) : i > r - 1 ? mix(colour, "#15183f", .35) : colour);
      for (let i = -1; i <= thick; i++) tuft(b, x + dx + i, y + 1, i % 2 ? 1 : 2, i < 1);
    }
  }
}
