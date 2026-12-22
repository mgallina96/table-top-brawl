<script lang="ts">
  // The web client: measure a cell, connect (hello with the session id, the token and the size in cells), build the
  // screens the server sends as components (kit/), patch them, send keys (a focused field keeps its editing keys),
  // clicks by component, the window's size, and reconnect when the socket drops. Tooltips after half a second under
  // the mouse, the toast rack bottom right.
  import { flushSync, onMount, tick } from "svelte";
  import { COPY_FAILED, pageClipboard, writeClipboard } from "./clipboard";
  import { parse } from "./colour";
  import { keyMessage, keyName } from "./input";
  import { fieldKeeps } from "./keys";
  import FighterTip from "./kit/FighterTip.svelte";
  import Node from "./kit/Node.svelte";
  import Text from "./kit/Text.svelte";
  import { maps, settleMaps } from "./maps";
  import { flushCursor, metrics, setSender } from "./net";
  import { BAD_TOKEN, LAYERS, type FighterCard, type Node as ServerNode, type Op, type ServerMessage } from "./protocol";
  import { reveal, scrollerOf } from "./reveal";
  import { add, measure as timed, perfOn } from "./perf";
  import { remeasure } from "./sizes";
  import { applyOps, setFocus, setView, ui } from "./store.svelte";
  import type { Ink, Parent } from "./style";
  import { drawn, keyAnswered, keySent, resizeSent } from "./timing";

  const FONT = "'Fira Code', monospace";
  const SESSION_KEY = "fights-session";
  const RECONNECT_MS = 500;
  const TOOLTIP_MS = 500; // Textual's tooltip delay
  const BASE: Ink = { fg: parse("$foreground")!, bg: parse("$background")! };
  const TOAST_INK: Ink = { fg: parse("$foreground")!, bg: parse("$panel-lighten-1")! };
  const SCREEN: Parent = { layout: "vertical", cross: "flex-start" };
  const SEVERITY: Record<string, string> = {
    information: "var(--success)",
    warning: "var(--warning)",
    error: "var(--error)",
  };

  let status = $state("connecting…");
  let measureEl: HTMLSpanElement | undefined = $state();
  let ready = $state(false);
  let socket: WebSocket | null = null;
  let size: [number, number] = [0, 0];
  let ended = false;
  let pointerMoved = false; // the event was the mouse's: a focus it moved isn't scrolled to (Textual's click)

  function measure(): void {
    const r = measureEl!.getBoundingClientRect();
    metrics.cw = r.width / 200;
    metrics.lh = r.height;
    metrics.fontSize = parseFloat(getComputedStyle(measureEl!).fontSize);
    metrics.dpr = window.devicePixelRatio || 1;
    const ctx = document.createElement("canvas").getContext("2d")!;
    ctx.font = `400 ${metrics.fontSize}px ${FONT}`;
    const tm = ctx.measureText("█");
    const asc = tm.fontBoundingBoxAscent;
    metrics.ascent = (metrics.lh - (asc + tm.fontBoundingBoxDescent)) / 2 + asc;
    document.documentElement.style.setProperty("--cell", `${metrics.cw}px`);
    document.documentElement.style.setProperty("--line", `${metrics.lh}px`);
  }

  /** How many cells fit the window (`?cols=&rows=` in the address fix them: the side-by-side shots). */
  function cellsOfWindow(): [number, number] {
    const params = new URLSearchParams(location.search);
    const fixed = [Number(params.get("cols")), Number(params.get("rows"))];
    const fit = (px: number, cell: number) => Math.max(1, Math.floor(px / cell + 1e-3));
    return [fixed[0] || fit(window.innerWidth, metrics.cw), fixed[1] || fit(window.innerHeight, metrics.lh)];
  }

  function toServer(msg: object): void {
    if (socket && socket.readyState === WebSocket.OPEN) socket.send(JSON.stringify(msg));
  }
  setSender(toServer);

  function send(msg: object): void {
    flushCursor(); // a map's cursor goes before what follows it
    toServer(msg);
  }

  /** The element of component `id` in the top screen. */
  function elementOf(id: string): HTMLElement | null {
    const layers = document.querySelectorAll<HTMLElement>("main > .screen");
    const top = layers[layers.length - 1];
    return top?.querySelector<HTMLElement>(`[data-id="${CSS.escape(id)}"]`) ?? null;
  }

  /** The server's focus moved by a key: the focused component scrolled into view (centred when it was out). */
  function showFocus(): void {
    if (!ui.focus || pointerMoved) return;
    const el = elementOf(ui.focus);
    const sc = el && scrollerOf(el);
    if (el && sc) reveal(sc, el, "center");
  }

  /** A `scroll`: a component into view in its scroll pane (at its top when asked), or a focused log by a key. */
  function scrollMessage(id: string, top: boolean, key?: string, lines?: [number, number]): void {
    const el = elementOf(id);
    if (!el) return;
    if (key) {
      const inner = el.querySelector<HTMLElement>(":scope > .in");
      if (!inner) return;
      const page = inner.clientHeight;
      const by: Record<string, number> = { up: -metrics.lh, down: metrics.lh, pageup: -page, pagedown: page };
      if (key === "home") inner.scrollTop = 0;
      else if (key === "end") inner.scrollTop = inner.scrollHeight;
      else inner.scrollTop += by[key] ?? 0;
      return;
    }
    const sc = scrollerOf(el);
    const span: [number, number] | undefined = lines ? [lines[0] * metrics.lh, lines[1] * metrics.lh] : undefined;
    if (sc) reveal(sc, el, top ? "top" : "nearest", span);
  }

  async function onMessage(msg: ServerMessage): Promise<void> {
    if (msg.type === "play") {
      maps.get(msg.id)?.play(msg.frames, msg.after, msg.effects ?? [], msg.motion, msg.speed ?? 1);
      return;
    }
    if (msg.type === "copy") {
      if (!(await writeClipboard(msg.text, pageClipboard()))) status = COPY_FAILED;
      return;
    }
    if (msg.type === "scroll") {
      await tick();
      scrollMessage(msg.id, !!msg.top, msg.key, msg.lines);
      return;
    }
    if (msg.type === "map_key") {
      await tick(); // the patch before it (the focus, the shaded cells) is in the map's view
      const n = ui.screens[ui.screens.length - 1]?.index.get(msg.id)?.n;
      const action = n && actionOf(n, msg.key);
      if (action) maps.get(msg.id)?.act(action);
      return;
    }
    if (msg.type === "error") {
      console.warn("server:", msg.message);
      return;
    }
    if (msg.type === "exit") {
      ended = true;
      status = "the program ended: close the tab, or reload it for a new one";
      sessionStorage.removeItem(SESSION_KEY);
      return;
    }
    if (msg.type === "view") {
      settleMaps("view"); // a new screen: the motions end, each reported played
      if (msg.session) sessionStorage.setItem(SESSION_KEY, msg.session);
      setView(msg.screens, msg.focus, msg.toasts);
      await tick();
      remeasure();
      showFocus();
      pointerMoved = false;
      drawn("view");
      return;
    }
    const before = ui.focus;
    if (perfOn) renderBySection(msg.ops);
    else applyOps(msg.ops);
    const flushed = performance.now();
    if (msg.toasts) ui.toasts = msg.toasts;
    setFocus(msg.focus === undefined ? ui.focus : msg.focus);
    await tick();
    add("render", performance.now() - flushed); // Svelte's update of the components the patch changed
    if (ui.focus !== before) showFocus();
    pointerMoved = false;
    tipAfterPatch();
    drawn("patch");
  }

  /** The section of the page op `op` changes (?perf): the nearest pane holding its node (its id), else the screen's
   * top-level node holding it. */
  function sectionOf(op: Op): string {
    let box = ui.screens[op.s ?? 0]?.index.get(op.id) ?? null;
    let top = op.id;
    while (box) {
      if (box.n.k === "Pane") return String(box.n.id || top);
      if (box.parent && !box.parent.parent) top = String(box.n.id || top);
      box = box.parent;
    }
    return top || "?";
  }

  /** A patch's ops applied section by section with ?perf, each rendered at once (flushSync), so its time is the
   * section's: `patch` (the ops) and `render <section>` (Svelte's update of it). The page ends the same. */
  function renderBySection(ops: Op[]): void {
    const groups = new Map<string, Op[]>();
    for (const op of ops) {
      const k = sectionOf(op);
      groups.set(k, [...(groups.get(k) ?? []), op]);
    }
    for (const [section, group] of groups) {
      timed("patch", () => applyOps(group));
      timed(`render ${section}`, () => flushSync());
    }
  }

  function connect(): void {
    const params = new URLSearchParams(location.search);
    const scheme = location.protocol === "https:" ? "wss" : "ws";
    const ws = new WebSocket(`${scheme}://${location.host}/ws`);
    socket = ws;
    ws.onopen = () => {
      status = "";
      size = cellsOfWindow();
      send({
        type: "hello",
        session: sessionStorage.getItem(SESSION_KEY),
        token: params.get("token"),
        cols: size[0],
        rows: size[1],
        layers: LAYERS,
      });
    };
    ws.onmessage = (ev) => void onMessage(JSON.parse(ev.data) as ServerMessage);
    ws.onclose = (ev) => {
      if (socket !== ws) return;
      if (ev.code === BAD_TOKEN) {
        status = "refused: this address needs the token the server printed";
        return;
      }
      if (ended) return;
      status = "reconnecting…";
      setTimeout(connect, RECONNECT_MS);
    };
  }

  // ---------------------------------------------------------------- the keys a map's view answers here (view.ts)

  /** The view's action for `key` on map node `n`: with the focus its `view_keys`, always its `free_keys`. */
  function actionOf(n: ServerNode, key: string, focused = true): string | undefined {
    const own = focused ? (n.view_keys as Record<string, string> | undefined)?.[key] : undefined;
    return own ?? (n.free_keys as Record<string, string> | undefined)?.[key];
  }

  /** `key` answered by the focused map, or by the top screen's one map; false: it is the server's. */
  function viewKey(key: string): boolean {
    const nodes = [...(ui.screens[ui.screens.length - 1]?.index.values() ?? [])].map((b) => b.n);
    const focused = nodes.find((n) => n.id === ui.focus);
    const typing = (focused?.k === "Input" || focused?.k === "CodeEditor") && !key.startsWith("ctrl+");
    const map = focused?.k === "Map" ? focused : nodes.find((n) => n.k === "Map" && !n.fixed_zoom && maps.has(n.id));
    const action = map && !typing ? actionOf(map, key, map === focused) : undefined;
    return !!action && !!maps.get(map!.id)?.act(action);
  }

  function onKey(ev: KeyboardEvent): void {
    const msg = keyMessage(ev);
    if (msg === null) return;
    const target = ev.target as HTMLElement | null;
    if (target instanceof HTMLInputElement && target.dataset.field !== undefined && fieldKeeps(msg)) return;
    if (msg.type === "key" && msg.key === "ctrl+c" && (window.getSelection()?.toString() ?? "") && !selectedLog()) return; // the browser copies
    ev.preventDefault(); // every key sent is the app's: no reload, no address bar, no browser undo (GUARDED)
    pointerMoved = false;
    if (viewKey(keyName(msg))) return keyAnswered();
    keySent();
    if (msg.type === "key") settleMaps("key", msg.key); // the server ends the motions before it answers a key
    send(msg);
  }

  function onResize(): void {
    if (!ready) return;
    metrics.dpr = window.devicePixelRatio || 1;
    const now = cellsOfWindow();
    if (now[0] === size[0] && now[1] === size[1]) return;
    size = now;
    resizeSent();
    send({ type: "resize", cols: size[0], rows: size[1] });
  }

  // ---------------------------------------------------------------- clicks: a press and release on one component

  type Hit = { id: string; opt: string | null; key: string | null; x: number; w: number };
  let pressed: Hit | null = null;

  function hitOf(ev: MouseEvent): Hit | null {
    const el = ev.target as HTMLElement | null;
    const keyEl = el?.closest<HTMLElement>("[data-key]");
    if (keyEl) return { id: "", opt: null, key: keyEl.dataset.key!, x: 0, w: 0 };
    const click = el?.closest<HTMLElement>("[data-click]");
    if (!click) return null;
    const optEl = el?.closest<HTMLElement>("[data-opt]");
    const opt = optEl && click.contains(optEl) ? optEl.dataset.opt! : null;
    const r = click.getBoundingClientRect();
    return { id: click.dataset.click!, opt, key: null, x: ev.clientX - r.left, w: r.width };
  }

  function same(a: Hit | null, b: Hit | null): boolean {
    return !!a && !!b && a.id === b.id && a.opt === b.opt && a.key === b.key;
  }

  function onDown(ev: MouseEvent): void {
    pointerMoved = true;
    pressed = hitOf(ev);
    const t = ev.target as HTMLElement;
    if (t.closest("button")) ev.preventDefault(); // a button never takes the browser's focus
  }

  /** The selectable log the page's selection is in, or null (its text is the server's to copy, as in Textual). */
  function selectedLog(): HTMLElement | null {
    const sel = window.getSelection();
    const at = sel && sel.rangeCount ? sel.anchorNode : null;
    const el = at instanceof HTMLElement ? at : (at?.parentElement ?? null);
    return el?.closest<HTMLElement>(".k-log.-selectable") ?? null;
  }

  let selected = "";
  /** After a press and release: what is selected in a selectable log goes to the server (TextSelected). */
  function reportSelection(): void {
    const log = selectedLog();
    const text = log ? (window.getSelection()?.toString() ?? "") : "";
    if (log && text !== selected) send({ type: "select", id: log.dataset.id, text });
    else if (!log && selected) send({ type: "select", id: lastLog, text: "" });
    selected = text;
    if (log) lastLog = log.dataset.id ?? "";
  }
  let lastLog = "";

  function onUp(ev: MouseEvent): void {
    reportSelection();
    const hit = hitOf(ev);
    const was = pressed;
    pressed = null;
    if (!hit || !same(was, hit)) return;
    if (hit.key) {
      if (viewKey(hit.key)) return;
      settleMaps("key", hit.key);
      send({ type: "key", key: hit.key });
      return;
    }
    const node = ui.screens[ui.screens.length - 1]?.index.get(hit.id)?.n;
    let option: string | number | null = hit.opt;
    if (node?.k === "Selector") option = hit.x < Math.floor(hit.w / metrics.cw / 2) * metrics.cw ? "<" : ">";
    else if ((node?.k === "OptionList" || node?.k === "SelectionList") && hit.opt !== null) option = Number(hit.opt);
    send(option === null ? { type: "click", id: hit.id } : { type: "click", id: hit.id, option });
  }

  // ---------------------------------------------------------------- tooltips

  let tipText = $state("");
  let tipAt = $state<[number, number]>([0, 0]);
  let tipShown = $state(false);
  let tipCard = $state.raw<FighterCard | null>(null); // the fighter whose details the tooltip shows
  let tipWidth = $state(0);
  let tipEl: HTMLElement | null = null;
  let tipTimer: ReturnType<typeof setTimeout> | null = null;
  let hovered: HTMLElement | null = null; // the element under the mouse

  /** The fighter whose card (FighterBar.svelte) `el` is: their tooltip is their details. */
  function cardOf(el: HTMLElement): FighterCard | null {
    const bar = el.closest<HTMLElement>("[data-id]")?.dataset.id ?? "";
    const cards = ui.screens[ui.screens.length - 1]?.index.get(bar)?.n.cards as FighterCard[] | undefined;
    return cards?.find((c) => c.id === el.dataset.fighter) ?? null;
  }

  /** The tooltip under the mouse: the nearest component or option with one; shown after TOOLTIP_MS. */
  function findTip(): void {
    const el = hovered?.isConnected ? (hovered.closest<HTMLElement>("[data-tip]") ?? null) : null;
    if (el !== tipEl) {
      tipEl = el;
      tipShown = false;
      if (tipTimer) clearTimeout(tipTimer);
      tipTimer = el ? setTimeout(() => (tipShown = true), TOOLTIP_MS) : null;
    }
    tipText = el?.dataset.tip ?? "";
    tipCard = el?.dataset.fighter === undefined ? null : cardOf(el);
  }

  function onMove(ev: MouseEvent): void {
    hovered = ev.target as HTMLElement | null;
    tipAt = [ev.clientX, ev.clientY];
    findTip();
    void tick().then(findTip); // a map drops its words as the mouse leaves the cell they are about
  }

  /** After a patch: a map's tooltip follows its hovered cell (the server sets it), so it is looked for again. */
  function tipAfterPatch(): void {
    if (hovered && !hovered.isConnected) hovered = document.elementFromPoint(tipAt[0], tipAt[1]) as HTMLElement | null;
    findTip();
  }

  const tipStyle = $derived.by(() => {
    let [x, y] = tipAt;
    // a fighter's details go under their card, its icons in sight
    if (tipCard && tipEl) y = Math.max(y, tipEl.getBoundingClientRect().bottom - metrics.lh);
    const half = tipWidth / 2; // kept inside the window: a card in the corner has its tooltip beside the mouse
    return `left:${Math.max(half, Math.min(x, window.innerWidth - half))}px;top:${y + metrics.lh}px`;
  });

  onMount(() => {
    void (async () => {
      await Promise.all([document.fonts.load(`400 16px ${FONT}`), document.fonts.load(`700 16px ${FONT}`)]);
      measure();
      ready = true;
      connect();
    })();
    return () => {
      const ws = socket;
      socket = null;
      ws?.close();
    };
  });
</script>

<svelte:window onkeydown={onKey} onresize={onResize} />

<!-- svelte-ignore a11y_no_noninteractive_element_interactions -->
<main onmousedown={onDown} onmouseup={onUp} onmousemove={onMove} oncontextmenu={(ev) => ev.preventDefault()}>
  <span class="measure" bind:this={measureEl}>{"0".repeat(200)}</span>
  {#if ready}
    {#each ui.screens as s, i (i)}
      <div class="screen" class:modal={s.modal} style="z-index:{i + 1}">
        <Node box={s.root} parent={SCREEN} ink={BASE} modal={s.modal} />
      </div>
    {/each}
    {#if ui.toasts.length}
      <div class="toasts">
        {#each ui.toasts as [num, severity, lines] (num)}
          <div class="toast -{severity}" style="--sev:{SEVERITY[severity] ?? SEVERITY.information}">
            <Text {lines} ink={TOAST_INK} />
          </div>
        {/each}
      </div>
    {/if}
    {#if tipShown && tipText}
      <div class="tooltip" style={tipStyle} bind:offsetWidth={tipWidth}>
        {#if tipCard}<FighterTip card={tipCard} />{:else}{tipText}{/if}
      </div>
    {/if}
  {/if}
  {#if status}<div class="status">{status}</div>{/if}
</main>
