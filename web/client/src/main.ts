// The web client (protocol v1): the regions the web host draws, painted in the browser.
import { mount } from "svelte";
import App from "./App.svelte";
import "./theme.css";
import "./app.css";

mount(App, { target: document.getElementById("app")! });
