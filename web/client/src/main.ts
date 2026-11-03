// The replay viewer's client (web spike, protocol v0): the fight screen drawn in the browser from the server's views.
import { mount } from "svelte";
import App from "./App.svelte";
import "./theme.css";
import "./app.css";

mount(App, { target: document.getElementById("app")! });
