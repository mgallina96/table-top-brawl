// The web client (protocol v2): the presenters' component trees built as real elements in the browser.
import { mount } from "svelte";
import App from "./App.svelte";
import "./theme.css";
import "./app.css";
import "./kit/kit.css";

mount(App, { target: document.getElementById("app")! });
