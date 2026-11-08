// The web client (protocol v2): the presenters' component trees built as real elements in the browser.
import { mount } from "svelte";
import App from "./App.svelte";
import { setContrast } from "./colour";
import { compareMosaics } from "./gpucompare";
import { perfOn } from "./perf";
import "./theme.css";
import "./app.css";
import "./kit/kit.css";

// `?contrast=0`: Textual's own colours, not made legible as Windows Terminal makes them (colour.ts)
setContrast(new URLSearchParams(location.search).get("contrast") !== "0");

if (perfOn) Object.assign(window.__fights, { compareMosaics }); // the GPU's characters against the canvas's, on demand

mount(App, { target: document.getElementById("app")! });
