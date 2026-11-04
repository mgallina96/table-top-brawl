// The web client (protocol v2): the presenters' component trees built as real elements in the browser.
import { mount } from "svelte";
import App from "./App.svelte";
import { setContrast } from "./colour";
import "./theme.css";
import "./app.css";
import "./kit/kit.css";

// `?contrast=0`: Textual's own colours, not made legible as Windows Terminal makes them (colour.ts)
setContrast(new URLSearchParams(location.search).get("contrast") !== "0");

mount(App, { target: document.getElementById("app")! });
