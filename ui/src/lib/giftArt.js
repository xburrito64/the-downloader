// The drawings of a present: a box in one of four papers, its lid, ribbon and bow. As big as the lantern that goes into it.
import { art, dithered, mix, once, random } from "./lanternArt.js";

const LINE = "#0a0c26";
// paper: lit, plain, in the shade. ribbon: the same three. motif: rows of letters, each with its colour.
const PAPERS = {
  toadstool: { paper: ["#3aa56b", "#23804d", "#155535"], ribbon: ["#ffb3d4", "#ff7fb6", "#c4467f"],
    motif: ["..rrr..", ".rwrrr.", "rrrrwrr", "rwrrrrr", "..ccc..", "..ccc.."], colours: { r: "#e8553f", w: "#fff3dc", c: "#f3dfb4" } },
  night: { paper: ["#4a51a8", "#30357f", "#1d2057"], ribbon: ["#ffe9ae", "#f0bd5a", "#a87328"],
    motif: ["...y...", "...y...", "..yyy..", "yyywyyy", "..yyy..", "...y...", "...y..."], colours: { y: "#ffd98a", w: "#fffbe6" }, dust: "#8f97e0" },
  foxglove: { paper: ["#ffb0d0", "#ff86b9", "#cf5a90"], ribbon: ["#4fc07f", "#23804d", "#124a2e"],
    motif: ["...g...", "..dg...", "...gd..", ".ddg...", ".ddgdd.", "...gdd.", "dddg...", "wddgddd", "...gddw", "...g..."], colours: { d: "#b32f74", g: "#1d6e43", w: "#ffe3ef" }, step: 13 },
  fern: { paper: ["#fffaea", "#f3e6c6", "#cbb58a"], ribbon: ["#ff9c86", "#e8553f", "#9c3324"],
    motif: ["...g...", ".g.g.g.", "..ggg..", "g..g..g", ".ggggg.", "...g...", "...g..."], colours: { g: "#3a8f5e" } },
};
export const PAPER_NAMES = { toadstool: "Toadstools", night: "Night sky", foxglove: "Foxglove", fern: "Fern" };

const lightOn = (tones, x, width, y) => {
  const s = x / width;
  return tones[s < 0.12 || (s < 0.2 && dithered(x, y, 0.5)) ? 0 : s > 0.86 || (s > 0.76 && dithered(x, y, 0.5)) ? 2 : 1];
};

function papered(dot, left, top, width, height, { paper, motif, colours, dust, step = 10 }) {
  dot.rect(left, top, width, height, (x, y) => lightOn(paper, x - left, width, y));
  if (dust) { const next = random(3); for (let i = 0; i < width * height / 26; i++) dot(left + Math.floor(next() * width), top + Math.floor(next() * height), dust); }
  for (let row = 0; row * step < height + 8; row++) for (let column = -1; column * 13 < width + 8; column++) {
    const x0 = left + column * 13 + (row % 2 ? 8 : 2), y0 = top + row * step + 2;
    motif.forEach((line, y) => [...line].forEach((letter, x) => {
      const at = [x0 + x, y0 + y];
      if (letter === "." || at[0] < left || at[0] >= left + width || at[1] < top || at[1] >= top + height) return;
      const s = (at[0] - left) / width;
      dot(...at, s > 0.84 ? mix(colours[letter], "#0a0c26", 0.28) : colours[letter]);
    }));
  }
}

/** Behind what is in the box: its far inside. All of these are 44 art pixels wide. */
export const boxBack = (name) => once(`box back ${name}`, () => art(44, 8, (dot) => {
  dot.rect(2, 0, 40, 8, LINE);
  dot.rect(3, 1, 38, 7, (x, y) => (y === 1 ? PAPERS[name].paper[1] : x === 3 || x === 40 ? PAPERS[name].paper[2] : mix(PAPERS[name].paper[2], LINE, 0.45 + y * 0.05)));
}, 6));
export const boxFront = (name) => once(`box front ${name}`, () => art(44, 28, (dot) => {
  dot.rect(2, 0, 40, 28, LINE);
  papered(dot, 3, 1, 38, 26, PAPERS[name]);
  dot.rect(3, 1, 38, 1, PAPERS[name].paper[0]);
  dot.rect(3, 26, 38, 1, PAPERS[name].paper[2]);
}, 6));
export const boxLid = (name) => once(`box lid ${name}`, () => art(44, 9, (dot) => {
  dot.rect(0, 0, 44, 9, LINE);
  papered(dot, 1, 1, 42, 7, PAPERS[name]);
  dot.rect(1, 1, 42, 1, PAPERS[name].paper[0]);
  dot.rect(1, 7, 42, 1, PAPERS[name].paper[2]);
}, 6));
/** The ribbon around the box, and the one over it and the lid. */
export const ribbonAcross = (name) => once(`ribbon across ${name}`, () => art(44, 6, (dot) => {
  const tones = PAPERS[name].ribbon;
  dot.rect(2, 0, 40, 6, mix(tones[2], LINE, 0.45));
  dot.rect(3, 1, 38, 4, (x, y) => (y === 1 ? tones[0] : y === 4 ? tones[2] : lightOn(tones, x - 3, 38, y)));
}, 6));
export const ribbonUp = (name) => once(`ribbon up ${name}`, () => art(8, 36, (dot) => {
  const tones = PAPERS[name].ribbon;
  dot.rect(0, 0, 8, 36, mix(tones[2], LINE, 0.45));
  dot.rect(1, 1, 6, 34, (x) => tones[x === 1 ? 0 : x === 6 ? 2 : 1]);
  dot.rect(1, 8, 6, 1, tones[2]);   // the edge of the lid
}, 6));
const BOW = [
  "...XXXX........XXXX...", "..XaaabX......XaaabX..", ".XaabbbbX....XaabbbcX.", "XaabXXbbbX..XabbXXbbcX", "XabX..XbbbXXabbX..XbcX", "XabX...XbbaabbX...XbcX",
  "XabbXXXXbaabbbXXXXbbcX", ".XbbbbbbbabbbbbbbbbcX.", "..XXccccXabbcXccccXX..", "....XXabbXXXXbbcXX....", "...XabbcX....XabbcX...", "..XabbcX......XabbcX..", "..XXbcX........XbcXX..", "....XX..........XX....",
];
export const bow = (name) => once(`bow ${name}`, () => art(22, 14, (dot) => {
  const tones = { X: LINE, a: PAPERS[name].ribbon[0], b: PAPERS[name].ribbon[1], c: PAPERS[name].ribbon[2] };
  BOW.forEach((row, y) => [...row].forEach((letter, x) => tones[letter] && dot(x, y, tones[letter])));
}, 6));

/** The whole thing, small: under the tree, and to choose the paper by. */
export const littleGift = (name) => once(`little gift ${name}`, () => art(20, 20, (dot) => {
  const { paper, ribbon, colours, motif } = PAPERS[name];
  dot.rect(1, 8, 18, 12, LINE);
  dot.rect(0, 6, 20, 5, LINE);
  dot.rect(2, 11, 16, 8, (x) => paper[x < 4 ? 0 : x > 15 ? 2 : 1]);
  dot.rect(1, 7, 18, 3, (x) => paper[x < 4 ? 0 : x > 16 ? 2 : 1]);
  const spot = colours.r ?? colours.y ?? colours.d ?? colours.g;
  for (const [x, y] of [[4, 12], [13, 13], [5, 16], [15, 17], [3, 8], [15, 8]]) dot.rect(x, y, 2, y === 8 ? 1 : 2, spot);
  dot.rect(8, 7, 4, 12, (x) => ribbon[x === 8 ? 0 : x === 11 ? 2 : 1]);
  dot.rect(8, 10, 4, 1, ribbon[2]);
  for (const [x, y, w, h, tone] of [[4, 2, 5, 4, 1], [11, 2, 5, 4, 1], [5, 3, 2, 2, 3], [13, 3, 2, 2, 3], [4, 2, 4, 1, 0], [12, 2, 4, 1, 0], [9, 3, 2, 4, 0]]) dot.rect(x, y, w, h, tone === 3 ? LINE : ribbon[tone]);
}, 6));

/** A meadow's edge for the foot of a printed page: grass, foxgloves and toadstools, on nothing. */
export const meadow = (width) => once(`meadow ${width}`, () => art(width, 34, (dot) => {
  const next = random(23);
  const top = (x) => 25 + Math.round(1.6 * Math.sin(x / 13) + Math.sin(x / 5.1));
  for (let x = 4; x < width; x += 13 + Math.floor(next() * 22)) {
    const y = top(x);
    if (next() < 0.5) {   // a foxglove
      const tall = 13 + Math.floor(next() * 8);
      dot.rect(x, y - tall, 1, tall, "#3a8f5e");
      for (let k = 1; k < tall - 4; k += 3) {   // bells, hanging to both sides, bigger further down
        const w = k < 3 ? 1 : k < 7 ? 2 : 3;
        for (const [side, down] of [[-1, 0], [1, 1]]) {
          const left = side < 0 ? x - w : x + 1;
          dot.rect(left, y - tall + k + down, w, 2, "#ff7fb6");
          dot(side < 0 ? left : left + w - 1, y - tall + k + down + 1, "#c4467f");
          if (w > 2) dot(left + 1, y - tall + k + down, "#ffb3d4");
        }
      }
      dot.rect(x - 3, y - 3, 3, 1, "#3a8f5e");
      dot.rect(x + 1, y - 2, 3, 1, "#3a8f5e");
    } else {
      dot.rect(x - 1, y - 3, 2, 4, "#f3dfb4");
      dot.rect(x - 3, y - 5, 6, 2, "#e8553f");
      dot.rect(x - 2, y - 6, 4, 1, "#ff7a66");
      dot(x - 2, y - 5, "#fff3dc"); dot(x + 1, y - 4, "#fff3dc");
    }
  }
  for (let x = 0; x < width; x++) {
    const y = top(x);
    if (next() < 0.55) dot.rect(x, y - 1 - Math.floor(next() * 3), 1, 4, next() < 0.4 ? "#4fae78" : "#23804d");
    dot.rect(x, y, 1, 34 - y, (_x, at) => (at === y ? "#3a9a66" : dithered(x, at, (at - y) / 9) ? "#155535" : "#1d6e43"));
  }
}, 6));
