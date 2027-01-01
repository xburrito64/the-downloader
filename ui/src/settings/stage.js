// Where the village stands. The forest picture hangs centred at the window's bottom; everything here is put onto the same
// dots and onto the ground that is really there. Used by the settings and by the welcome.
import { mix } from "../lib/lanternArt.js";
import { HOUSE, footing, pathRow } from "./art.js";
import { GROUPS } from "./desk.svelte.js";

export const eighth = (k) => Math.floor(k * 8) / 8;

/** Tells the size and place of an element, now and whenever they change. Returns what ends it. */
export function watch(element, tell) {
  const look = () => { const box = element.getBoundingClientRect(); tell({ w: box.width, h: box.height, left: box.left, under: innerHeight - box.bottom, wide: innerWidth }); };
  const eye = new ResizeObserver(look);
  eye.observe(element);
  addEventListener("resize", look);
  return () => { eye.disconnect(); removeEventListener("resize", look); };
}

/** view: what watch tells. under: how much of the forest's foot the element does not reach. */
export function staging(view) {
  const origin = Math.floor((view.wide - 1920) / 2) - view.left;   // where the picture's first art column is
  const column = (x) => Math.round((x - origin) / 3);
  /** A house at x: its art column and foot for the ground, and its box in the element. */
  const stand = (id, x, k, back) => {
    const w = Math.round(HOUSE.w * k), h = Math.round(HOUSE.h * k), col = column(x), foot = footing(col, Math.round(15 * k), back);
    return { id, x: col, k, foot, w: w * 3, h: h * 3, left: origin + 3 * (col - Math.floor(w / 2)), bottom: 3 * (foot - 1) - view.under };
  };
  // The houses grow with the window, and stay near each other when it is very wide.
  const room = view.w - 36, k = eighth(Math.max(.875, Math.min(room / 5 / 172, view.h / 560, 2.25)));
  const step = Math.min(room / 5, 250 * k), start = (view.w - step * 5) / 2;
  return {
    origin, column, stand,
    street: { k, step, spots: GROUPS.map((one, i) => stand(one.id, start + step * (i + .5), k, i % 2 === 1)) },
    /** How high the middle of the dirt path is at x. */
    path: (x) => 3 * pathRow(column(x)) - view.under,
    from: Math.floor(-origin / 3), cols: Math.ceil(view.w / 3) + 2,
    /** The night that lies over the forest, as in the pages' .night, so that new grass is as blue as the old. */
    tint: (row) => {
      const y = 1 - (3 * (400 - row) - view.under) / view.h, t = y < .6 ? y / .6 : Math.min(1, (y - .6) / .4);
      return y < .6 ? ["#0c0c32", .82 - .32 * t] : [mix("#0e0e3a", "#0c0e32", t), .5 - .15 * t];
    },
  };
}

/** Glowing mushrooms in the gaps of the street, where there is room for them. */
export function lampsBetween(street) {
  const gap = street.step / 3 - HOUSE.w * street.k, lamps = [];
  for (let i = 0; i < 4; i++) if (gap > (i ? 9 : 14)) lamps.push([Math.round((street.spots[i].x + street.spots[i + 1].x) / 2) + (i % 2 ? 2 : 4), ...(i % 2 ? ["#8fdcf0", "143, 220, 240"] : ["#c9a4ff", "190, 150, 255"])]);
  return lamps;
}
