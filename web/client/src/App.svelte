<script lang="ts">
  // The replay viewer's shell: measure a cell, connect (hello with the session id and the token), lay the panes out in
  // cells as the server says, draw the map on its canvas, send keys and resizes, reconnect when the socket drops.
  import { onMount, tick } from "svelte";
  import Pane from "./Pane.svelte";
  import { CellGrid, MapCanvas, type Metrics } from "./grid";
  import { BAD_TOKEN, keyName, type Pane as PaneData, type ServerMessage } from "./protocol";
  import { drawn, keySent, resizeSent, timings } from "./timing";

  const FONT = "'Fira Code', monospace";
  const SESSION_KEY = "fights-session";
  const RECONNECT_MS = 500;

  let panes = $state.raw<Record<string, PaneData>>({});
  let status = $state("connecting…");
  let canvasEl: HTMLCanvasElement | undefined = $state();
  let measureEl: HTMLSpanElement | undefined = $state();

  const grid = new CellGrid();
  let canvas: MapCanvas | null = null;
  let metrics: Metrics | null = null;
  let socket: WebSocket | null = null;
  let size: [number, number] = [0, 0];

  const order = ["header", "side", "map", "turn", "details", "log", "footer"];

  /** The map pane drawn as text: its border and title, blank lines where the canvas goes, then the foot line. */
  function mapAsText(p: PaneData): PaneData {
    const blank = { fg: p.bg ?? "#121212", bg: p.bg ?? "#121212" };
    return { ...p, spans: [["\n".repeat(p.frame?.[1] ?? 0), blank], ...(p.foot ?? [])] };
  }

  function measure(): Metrics {
    const r = measureEl!.getBoundingClientRect();
    const cw = r.width / 200;
    const lh = r.height;
    const fontSize = parseFloat(getComputedStyle(measureEl!).fontSize);
    const ctx = document.createElement("canvas").getContext("2d")!;
    ctx.font = `400 ${fontSize}px ${FONT}`;
    const tm = ctx.measureText("█");
    const asc = tm.fontBoundingBoxAscent;
    const desc = tm.fontBoundingBoxDescent;
    return { cw, lh, ascent: (lh - (asc + desc)) / 2 + asc, dpr: window.devicePixelRatio || 1, font: FONT, fontSize };
  }

  /** How many cells fit the window (`?cols=&rows=` in the address fix them: the parity shot and the benchmark). */
  function cellsOfWindow(): [number, number] {
    const m = metrics!;
    const params = new URLSearchParams(location.search);
    const fixed = [Number(params.get("cols")), Number(params.get("rows"))];
    // a hair under a whole cell still counts: the measured width is a float (160 cells of 9.6 px fill 1536 px)
    const fit = (px: number, cell: number) => Math.max(1, Math.floor(px / cell + 1e-3));
    return [fixed[0] || fit(window.innerWidth, m.cw), fixed[1] || fit(window.innerHeight, m.lh)];
  }

  function send(msg: object): void {
    if (socket && socket.readyState === WebSocket.OPEN) socket.send(JSON.stringify(msg));
  }

  function setupMap(): void {
    const p = panes.map;
    if (!canvas || !metrics || !p || !p.frame) return;
    const chars = Math.max(0, p.box[2] - 2 - (p.pad?.[1] ?? 0) - (p.pad?.[3] ?? 0));
    canvas.setup(metrics, chars, p.frame[1], p.offset ?? [0, 0], p.bg ?? "#121212");
  }

  async function onMessage(msg: ServerMessage): Promise<void> {
    if (msg.type === "error") {
      console.warn("server:", msg.message);
      return;
    }
    if (msg.type === "view") {
      if (msg.session) sessionStorage.setItem(SESSION_KEY, msg.session);
      panes = msg.panes;
      grid.set(msg.panes.map?.cells ?? []);
      timings.entry = msg.entry;
      await tick();
      setupMap();
      canvas?.drawAll(grid);
      drawn("view");
      return;
    }
    const mapWhole = "map" in msg.panes;
    panes = { ...panes, ...msg.panes };
    timings.entry = msg.entry;
    if (mapWhole) grid.set(msg.panes.map.cells ?? []);
    const changed = mapWhole ? [] : grid.apply(msg.cells);
    await tick();
    if (mapWhole) {
      setupMap();
      canvas?.drawAll(grid);
    } else {
      canvas?.drawCells(grid, changed);
    }
    drawn("patch");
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
      });
    };
    ws.onmessage = (ev) => void onMessage(JSON.parse(ev.data) as ServerMessage);
    ws.onclose = (ev) => {
      if (socket !== ws) return;
      if (ev.code === BAD_TOKEN) {
        status = "refused: this address needs the token the server printed";
        return;
      }
      status = "reconnecting…";
      setTimeout(connect, RECONNECT_MS);
    };
  }

  function onKey(ev: KeyboardEvent): void {
    const key = keyName(ev);
    if (key === null) return;
    ev.preventDefault();
    keySent();
    send({ type: "key", key });
  }

  function onResize(): void {
    if (!metrics) return;
    metrics = { ...metrics, dpr: window.devicePixelRatio || 1 };
    const now = cellsOfWindow();
    if (now[0] === size[0] && now[1] === size[1]) {
      setupMap();
      canvas?.drawAll(grid);
      return;
    }
    size = now;
    resizeSent();
    send({ type: "resize", cols: size[0], rows: size[1] });
  }

  function onClick(ev: MouseEvent): void {
    if (!metrics) return;
    const col = Math.floor(ev.clientX / metrics.cw);
    const row = Math.floor(ev.clientY / metrics.lh);
    const hit = order.findLast((n) => {
      const b = panes[n]?.box;
      return b && col >= b[0] && col < b[0] + b[2] && row >= b[1] && row < b[1] + b[3];
    });
    if (hit) send({ type: "click", pane: hit, cell: [col - panes[hit].box[0], row - panes[hit].box[1]] });
  }

  onMount(() => {
    void (async () => {
      await Promise.all([document.fonts.load(`400 16px ${FONT}`), document.fonts.load(`700 16px ${FONT}`)]);
      metrics = measure();
      canvas = new MapCanvas(canvasEl!);
      connect();
    })();
    return () => {
      const ws = socket;
      socket = null;
      ws?.close();
    };
  });

  const mapPane = $derived(panes.map ? mapAsText(panes.map) : null);
</script>

<svelte:window onkeydown={onKey} onresize={onResize} />

<!-- svelte-ignore a11y_click_events_have_key_events, a11y_no_noninteractive_element_interactions -->
<main onclick={onClick}>
  <span class="measure" bind:this={measureEl}>{"0".repeat(200)}</span>
  {#each order as name (name)}
    {#if name === "map" && mapPane}
      <Pane {name} pane={mapPane} />
    {:else if panes[name]}
      <Pane {name} pane={panes[name]} />
    {/if}
  {/each}
  <canvas
    bind:this={canvasEl}
    class="map"
    style={panes.map
      ? `left:${panes.map.box[0] + 1 + (panes.map.pad?.[3] ?? 0)}ch;top:calc(${panes.map.box[1] + 1 + (panes.map.pad?.[0] ?? 0)} * var(--line))`
      : "display:none"}
  ></canvas>
  {#if status}<div class="status">{status}</div>{/if}
</main>
