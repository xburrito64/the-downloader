// The page in a present (presents.py). It runs on its own, from a folder, on a computer without this app: everything
// it needs is inside the one file, only the songs lie beside it.
import { mount } from "svelte";
import "../theme.css";
import "../app.css";
import Unwrap from "./Unwrap.svelte";
import Sheet from "./Sheet.svelte";
import { card } from "./card.js";

document.documentElement.classList.toggle("sheet", Boolean(card.sheet));
mount(card.sheet ? Sheet : Unwrap, { target: document.getElementById("app") });
