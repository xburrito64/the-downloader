// The drawings of the settings page, made in code like the lantern tree's. One art pixel is 3 screen pixels.
import { art, dithered, mix, once, random } from "../lib/lanternArt.js";

const NIGHT = "#15183f";
const night = (colour, much = .2) => mix(colour, NIGHT, much);
const CREAM = ["#fdf3dc", "#e6d5b8", "#b7a28e", "#7d6c70"].map((c) => night(c, .16));
const LIGHT = ["#fff3b0", "#ffd75e", "#f0a53c"], DARK = ["#2b3266", "#1d2350", "#141838"];
const WOOD = ["#c98a52", "#8f5a34", "#5c3520", "#331d14"].map((c) => night(c, .12));
const HATS = {
  songs: ["#ffe08a", "#f2b23c", "#c07a22", "#7a4618"], along: ["#e4ccff", "#b48cf0", "#7f58c0", "#4c3286"],
  spotify: ["#b9f5c9", "#5fcf88", "#2f8f62", "#1c5a4a"], youtube: ["#ffb8a4", "#ff7a66", "#c4503f", "#7c2d34"], app: ["#ffb3d6", "#ff7fb6", "#c4467f", "#7a2a5a"],
};

/** The upper half of a mushroom: a dome with light from the left, spots, and its shadow side. */
function hat(dot, cx, base, rx, ry, colours, spots) {
  for (let y = -ry; y <= 0; y++) {
    const half = Math.round(rx * Math.sqrt(1 - (y / ry) ** 2));
    for (let x = -half; x < half; x++) {
      const shade = (x / rx + 1) * .8 + (y / ry + 1) * 1.15;   // 0 = top left, about 2.7 = bottom right
      const step = Math.min(3, Math.floor(shade)), part = shade - Math.floor(shade);
      dot(cx + x, base + y, colours[Math.min(3, step + (dithered(cx + x, base + y, part) ? 1 : 0))]);
    }
  }
  for (const [sx, sy, w, h] of spots) for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) {
    if ((x === 0 || x === w - 1) && (y === 0 || y === h - 1) && w > 2) continue;
    dot(cx + sx + x, base + sy + y, y === h - 1 || x === w - 1 ? CREAM[1] : CREAM[0]);
  }
  dot.rect(cx - rx + 1, base + 1, 2 * rx - 2, 1, colours[3]);
  dot.rect(cx - rx + 4, base + 2, 2 * rx - 8, 1, CREAM[3]);
}

function stem(dot, cx, top, bottom, half) {
  for (let y = top; y <= bottom; y++) {
    const w = half + (y > bottom - 4 ? Math.round((y - bottom + 4) / 2) : 0) + (y < top + 2 ? 1 : 0);
    for (let x = -w; x < w; x++) {
      const t = (x + w) / (2 * w) * 2.6 + (y < top + 5 ? .9 : 0);
      dot(cx + x, y, CREAM[Math.min(3, Math.floor(t) + (dithered(cx + x, y, t % 1) ? 1 : 0))]);
    }
  }
}

function pane(dot, x, y, w, h, lit) {
  const c = lit ? LIGHT : DARK;
  dot.rect(x - 1, y - 1, w + 2, h + 2, WOOD[2]);
  dot.rect(x, y, w, h, (i, j) => c[i - x + j - y < 2 ? 0 : i - x + j - y < w ? 1 : 2]);
  if (w > 4) { dot.rect(x + (w >> 1), y, 1, h, WOOD[2]); dot.rect(x, y + (h >> 1), w, 1, WOOD[2]); }
  dot.rect(x - 1, y + h + 1, w + 2, 1, WOOD[0]);
}

function door(dot, x, bottom, w, h, lit) {
  dot.rect(x - 1, bottom - h, w + 2, h + 1, WOOD[3]);
  dot.rect(x, bottom - h + 1, w, h, (i) => (i === x ? WOOD[0] : (i - x) % 3 === 2 ? WOOD[2] : WOOD[1]));
  dot.rect(x - 1, bottom - h, 1, 1, CREAM[2]); dot.rect(x + w, bottom - h, 1, 1, CREAM[2]);
  dot.rect(x + 2, bottom - h + 3, w - 4, 3, lit ? LIGHT[1] : DARK[0]);
  dot(x + w - 2, bottom - (h >> 1) + 2, LIGHT[1]);
}

function disc(dot, cx, cy, r, label) {
  for (let y = -r; y <= r; y++) for (let x = -r; x <= r; x++) {
    const d = Math.hypot(x, y);
    if (d <= r + .3) dot(cx + x, cy + y, d < .8 ? "#f8efd8" : d < r * .42 ? label : (x + y < -r * .5 && d > r * .6) || (d > r * .66 && d < r * .78) ? "#39406f" : "#0b0d22");
  }
}

export const HOUSE = { w: 54, h: 60 };
/** One house of the village. lit: somebody is home. */
export const house = (id, lit) => once(`house ${id} ${lit}`, () => art(HOUSE.w, HOUSE.h, (dot) => {
  const c = HATS[id], ground = HOUSE.h - 2, cx = 27;
  if (id === "songs") {   // broad and golden, with its records outside
    stem(dot, cx, 32, ground, 13);
    hat(dot, cx, 32, 24, 21, c, [[-14, -10, 6, 5], [-2, -18, 7, 4], [9, -9, 7, 6], [-5, -7, 4, 3], [18, -4, 3, 3]]);
    door(dot, cx - 4, ground, 9, 15, lit); pane(dot, cx - 12, 40, 5, 6, lit); pane(dot, cx + 7, 40, 5, 6, lit);
    disc(dot, 46, ground - 5, 6, "#ff7fb6"); disc(dot, 6, ground - 3, 4, "#8fdcf0");
  } else if (id === "along") {   // a big one and a little one that comes along
    stem(dot, 32, 28, ground, 10); hat(dot, 32, 28, 19, 21, c, [[-11, -9, 5, 5], [-1, -18, 6, 4], [6, -8, 6, 5], [-4, -5, 3, 2]]);
    door(dot, 28, ground, 9, 14, lit); pane(dot, 30, 34, 5, 5, lit);
    stem(dot, 10, 46, ground, 5); hat(dot, 10, 46, 9, 9, c, [[-5, -4, 3, 2], [1, -6, 3, 2]]); pane(dot, 8, 51, 4, 4, lit);
    // a note on a string between them
    for (let x = 0; x < 9; x++) dot(14 + x, 38 + Math.round(Math.sin(x / 8 * Math.PI) * 2) - x / 3, WOOD[0]);
  } else if (id === "spotify") {   // tall like a bell, with a lantern
    stem(dot, cx, 34, ground, 9);
    for (let y = 4; y <= 34; y++) {
      const t = (y - 4) / 30, half = Math.round(3 + 14 * t ** .8 + (y > 30 ? (y - 30) * .9 : 0));
      for (let x = -half; x < half; x++) { const shade = (x / half + 1) * .95 + t * .8; const k = Math.floor(shade); dot(cx + x, y, c[Math.min(3, k + (dithered(cx + x, y, shade - k) ? 1 : 0))]); }
    }
    dot.rect(cx - 19, 35, 38, 1, c[3]); dot.rect(cx - 2, 2, 4, 2, c[1]);
    for (const [x, y, w, h] of [[-8, 18, 5, 5], [2, 11, 4, 4], [5, 24, 6, 5], [-3, 27, 4, 3]]) dot.rect(cx + x, y, w, h, (i, j) => (i === cx + x + w - 1 || j === y + h - 1 ? CREAM[1] : CREAM[0]));
    door(dot, cx - 4, ground, 9, 14, lit); pane(dot, cx - 2, 38, 5, 4, lit);
    dot.rect(cx + 16, 36, 1, 5, WOOD[1]); dot.rect(cx + 14, 41, 5, 1, WOOD[0]); dot.rect(cx + 14, 42, 5, 6, lit ? LIGHT[0] : DARK[0]); dot.rect(cx + 14, 42, 1, 6, WOOD[2]); dot.rect(cx + 18, 42, 1, 6, WOOD[2]); dot.rect(cx + 14, 48, 5, 1, WOOD[2]);
  } else if (id === "youtube") {   // flat and wide, with a chimney and a round window that plays
    dot.rect(40, 14, 6, 15, (x, y) => (y % 4 === 1 ? "#4a2a3c" : x < 42 ? night("#c98a7a") : night("#8a4a48"))); dot.rect(39, 12, 8, 2, night("#5a3038"));
    stem(dot, cx, 34, ground, 14);
    hat(dot, cx, 34, 25, 15, c, [[-16, -7, 6, 4], [-4, -12, 7, 4], [8, -7, 6, 4], [-6, -4, 4, 2]]);
    door(dot, cx - 11, ground, 8, 14, lit);
    for (let y = -6; y <= 6; y++) for (let x = -6; x <= 6; x++) { const d = Math.hypot(x, y); if (d <= 6.3) dot(cx + 6, 46, WOOD[2]), dot(cx + 6 + x, 46 + y, d > 5.200 ? WOOD[2] : (lit ? LIGHT : DARK)[x + y < -3 ? 0 : x + y < 3 ? 1 : 2]); }
    for (let x = 0; x < 5; x++) dot.rect(cx + 4 + x, 46 - (4 - x) + 1, 1, 2 * (4 - x) - 1, lit ? "#c4503f" : "#3b4478");
  } else {   // the mascot's own: it looks like it does
    stem(dot, cx, 32, ground, 14);
    hat(dot, cx, 32, 23, 23, c, [[-14, -13, 7, 7], [-2, -21, 8, 4], [8, -12, 8, 7], [-7, -5, 4, 3], [18, -4, 3, 2]]);
    pane(dot, cx - 10, 39, 5, 8, lit); pane(dot, cx + 5, 39, 5, 8, lit);
    door(dot, cx - 3, ground, 7, 12, lit);
  }
}, 2));

/** A piece of ground for a house that has moved up. */
export const ledge = () => once("ledge", () => art(HOUSE.w, 14, (dot) => {
  const dice = random(9), grass = ["#2b9470", "#14614f", "#0b3a3a"], earth = ["#3a2a48", "#2a2040", "#1b1734"];
  for (let x = 1; x < HOUSE.w - 1; x++) {
    const edge = Math.abs(x - HOUSE.w / 2) / (HOUSE.w / 2), deep = Math.round(4 + 8 * Math.sqrt(1 - edge * edge) + dice() * 2);
    for (let y = 1; y < deep; y++) dot(x, y, y < 3 ? grass[y - 1] : y === 3 ? grass[2] : earth[Math.min(2, Math.floor(y / 5) + (dice() > .75 ? 1 : 0))]);
    if (dice() > .6) dot(x, 0, grass[0]);
  }
}));

// ---- the hollow tree -----------------------------------------------------------------

const BARK = ["#b9754a", "#8d5535", "#663b28", "#44271f", "#2a1818"];
/** The tree's bark, 82 wide and repeated downwards. */
export const bark = () => once("bark", () => art(82, 240, (dot) => {
  const dice = random(5), lines = Array.from({ length: 82 }, () => dice());
  for (let y = 0; y < 240; y++) for (let x = 0; x < 82; x++) {
    const wave = Math.round(Math.sin((y / 240) * Math.PI * 4 + x * .5) * 1.4), t = .5 + (x / 82) * 2.6 + (lines[(x + wave + 82) % 82] - .5) * 1.7;
    const k = Math.max(0, Math.min(3, Math.floor(t)));
    dot(x, y, BARK[Math.min(4, k + (dithered(x, y, t - k) ? 1 : 0))]);
  }
}));

/** What stands in a room, 66 by 26. The animal stands in the middle and is not in the picture. */
export const furniture = (id) => once(`furniture ${id}`, () => art(66, 30, (dot) => {
  const floor = 29, dice = random(id.length * 3 + 1);
  if (id === "songs") {
    for (const y of [9, 19]) { dot.rect(2, y, 19, 1, WOOD[0]); dot.rect(2, y + 1, 19, 1, WOOD[2]); }
    for (const y of [1, 11, 21]) for (let x = 3; x < 20; x += 2) { const tall = 6 + Math.floor(dice() * 3), c = ["#ff7fb6", "#8fdcf0", "#ffc65c", "#a6f29b", "#ff7a66", "#c9a4ff"][Math.floor(dice() * 6)]; dot.rect(x, y + 8 - tall, 2, tall, (i) => (i === x ? c : mix(c, "#2a1818", .4))); }
    disc(dot, 54, floor - 6, 6, "#ff7fb6"); disc(dot, 45, floor - 4, 4, "#8fdcf0");
  } else if (id === "along") {
    for (const [x, y, c] of [[3, 4, "#8fdcf0"], [15, 9, "#ff7fb6"], [50, 5, "#ffc65c"]]) { dot.rect(x, y, 10, 10, WOOD[0]); dot.rect(x + 1, y + 1, 8, 8, (i, j) => (dithered(i, j, (j - y) / 9) ? mix(c, "#2a1050", .5) : c)); }
    for (const [x, y] of [[41, 3], [60, 20], [8, 21]]) { dot.rect(x, y, 1, 7, "#f8efd8"); dot.rect(x - 2, y + 6, 3, 2, "#f8efd8"); dot.rect(x, y, 3, 2, "#f8efd8"); }
  } else if (id === "spotify") {
    dot.rect(8, 0, 1, 7, WOOD[1]); dot.rect(5, 7, 7, 1, WOOD[0]); dot.rect(5, 8, 7, 7, (x) => (x === 5 || x === 11 ? WOOD[2] : LIGHT[0])); dot.rect(5, 15, 7, 1, WOOD[0]);
    for (let i = 0; i < 4; i++) dot.rect(4 + i, floor - 2 - i * 3, 13 - i * 2, 3, ["#5fcf88", "#8fdcf0", "#ffc65c", "#c9a4ff"][i]);
    for (let i = 0; i < 12; i++) dot.rect(48 + i, 14 - Math.round(i * .6), 1, 4, i > 8 ? "#d9a066" : "#8f98c0");   // looks at the lanterns far away
    for (let i = 0; i < 9; i++) { dot(53 - i / 2, 17 + i * 1.4, WOOD[0]); dot(54 + i / 2, 17 + i * 1.4, WOOD[0]); dot(54, 17 + i * 1.4, WOOD[1]); }
  } else if (id === "youtube") {
    dot.rect(3, 12, 20, 15, WOOD[1]); dot.rect(3, 12, 20, 1, WOOD[0]); dot.rect(5, 14, 13, 11, (x, y) => (dithered(x, y, (y - 14) / 14) ? "#4a93ab" : "#8fdcf0"));
    for (let x = 0; x < 4; x++) dot.rect(10 + x, 16 + x, 1, 7 - 2 * x, "#f8efd8"); dot.rect(20, 15, 2, 2, "#ff7a66"); dot.rect(20, 19, 2, 2, "#ffc65c"); dot.rect(5, 27, 2, 2, WOOD[2]); dot.rect(19, 27, 2, 2, WOOD[2]);
    for (let i = 0; i < 6; i++) { dot(12 - i, 11 - i, "#8f98c0"); dot(13 + i, 11 - i, "#8f98c0"); }
    dot.rect(47, floor - 8, 15, 8, "#c4503f"); dot.rect(45, floor - 5, 3, 5, "#ff7a66"); dot.rect(61, floor - 5, 3, 5, "#7c2d34"); dot.rect(47, floor - 11, 15, 4, "#ff7a66");
  } else {
    dot.rect(3, 20, 18, 2, WOOD[0]); dot.rect(4, 22, 2, 7, WOOD[2]); dot.rect(18, 22, 2, 7, WOOD[2]); dot.rect(6, 15, 7, 5, "#8f98c0"); dot.rect(8, 13, 3, 2, "#5a6290"); dot.rect(15, 17, 4, 3, "#ff7fb6");
    for (let y = -6; y <= 6; y++) for (let x = -6; x <= 6; x++) { const d = Math.hypot(x, y), a = Math.atan2(y, x); if (d <= 4.4 + (Math.cos(a * 6) > .1 ? 1.9 : 0) && d > 1.6) dot(54 + x, 9 + y, x + y < 0 ? "#ffe08a" : "#c07a22"); }
    dot.rect(46, 21, 1, 8, WOOD[0]); dot.rect(44, 18, 5, 3, "#8f98c0"); dot.rect(59, 18, 2, 11, "#ff7a66");
  }
}));

const WISP = [".......p........", "......pp........", "......pwp.......", ".....pppp.......", "....pppppp......", "...pppwpppp.....", "..pppppppppp....", "..ppkpppkppp....", "..ppkpppkppp....", "..pppppppppp....", "..dppppppppd....", "...dppppppd.....", "....dppppd......", ".....dddd.......", "................", "................"];
export const wisp = () => once("wisp", () => art(16, 16, (dot) => WISP.forEach((row, y) => [...row].forEach((c, x) => c !== "." && dot(x, y, { p: "#c9a4ff", d: "#7f58c0", w: "#f8efd8", k: "#020f08" }[c]))), 8));
