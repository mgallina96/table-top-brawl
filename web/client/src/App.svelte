<script lang="ts">
  // The web client: measure a cell, connect (hello with the session id, the token and the size), paint the regions
  // the server sends (a map region's cells on a canvas, its motion's frames played on the display's frames), send
  // keys, typed text, the mouse as cells (with its modifiers) and resizes, and reconnect when the socket drops. It
  // knows nothing of components: every cell is the server's.
  import { onMount, tick } from "svelte";
  import Region from "./Region.svelte";
  import { CodeRegion } from "./code";
  import { COPY_FAILED, pageClipboard, writeClipboard } from "./clipboard";
  import { CellGrid, MapCanvas, type Metrics } from "./grid";
  import { MoveCoalescer, cellAt, keyMessage, modifiers } from "./input";
  import { Player } from "./player";
  import { BAD_TOKEN, type CellPatch, type PlayFrame, type Region as RegionData, type ServerMessage } from "./protocol";
  import { drawn, framePainted, keySent, resizeSent, timings } from "./timing";

  const FONT = "'Fira Code', monospace";
  const SESSION_KEY = "fights-session";
  const RECONNECT_MS = 500;

  let regions = $state.raw<RegionData[]>([]);
  let status = $state("connecting…");
  let measureEl: HTMLSpanElement | undefined = $state();

  const canvases = new Map<string, HTMLCanvasElement>();
  const maps = new Map<string, { grid: CellGrid; canvas: MapCanvas }>();
  const players = new Map<string, Player>();
  const codes = new Map<string, CodeRegion>();
  let metrics: Metrics | null = null;
  let socket: WebSocket | null = null;
  let size: [number, number] = [0, 0];
  let ended = false;
  let held = {}; // the modifiers of the last mouse move
  const moves = new MoveCoalescer((cell) => send({ type: "mouse", action: "move", cell, ...held }));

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

  /** A canvas element registers itself under its region's id. */
  function canvasFor(el: HTMLCanvasElement, id: string) {
    canvases.set(id, el);
    return {
      destroy() {
        if (canvases.get(id) === el) canvases.delete(id);
        maps.delete(id);
      },
    };
  }

  /** A code region's editor mounts itself in its element (and follows the region's `code`). */
  function codeFor(el: HTMLElement, region: RegionData) {
    const id = region.id;
    const ed = new CodeRegion(el, region.code!, send, keySent);
    codes.set(id, ed);
    ed.update(region.code!);
    return {
      update(r: RegionData) {
        if (r.code) ed.update(r.code);
      },
      destroy() {
        if (codes.get(id) === ed) codes.delete(id);
        ed.destroy();
      },
    };
  }

  /** Every map region set up on its canvas and drawn whole. */
  function drawMaps(only?: Set<string>): void {
    if (!metrics) return;
    for (const r of regions) {
      if (!r.map || (only && !only.has(r.id))) continue;
      const el = canvases.get(r.id);
      if (!el) continue;
      let m = maps.get(r.id);
      if (!m || (m.canvas as unknown as { el?: HTMLCanvasElement }).el !== el) {
        m = { grid: new CellGrid(), canvas: new MapCanvas(el) };
        (m.canvas as unknown as { el?: HTMLCanvasElement }).el = el;
        maps.set(r.id, m);
      }
      m.grid.set(r.map.cells);
      const bg = r.lines[r.map.at[1]]?.[0]?.[1]?.bg ?? "#121212";
      m.canvas.setup(metrics, r.map.frame[0], r.map.frame[1], r.map.offset, bg, r.map.width ?? 2);
      m.canvas.drawAll(m.grid);
    }
  }

  /** Finish the motion playing on map `id` (a message touches its cells): the grid as the server holds it. */
  function settle(id: string): void {
    players.get(id)?.finish();
  }

  /** A `play`: the region's frames on the display's frames, then the cells after the last. */
  function play(id: string, frames: PlayFrame[], after: CellPatch[]): void {
    const m = maps.get(id);
    if (!m) return;
    let player = players.get(id);
    if (!player) {
      player = new Player(
        (cells) => {
          const now = maps.get(id);
          if (now) now.canvas.drawCells(now.grid, now.grid.apply(cells));
        },
        (fn) => requestAnimationFrame(fn),
        framePainted,
      );
      players.set(id, player);
    }
    player.play(frames, after);
  }

  async function onMessage(msg: ServerMessage): Promise<void> {
    if (msg.type === "play") {
      play(msg.region, msg.frames, msg.after);
      return;
    }
    if (msg.type === "copy") {
      if (!(await writeClipboard(msg.text, pageClipboard()))) status = COPY_FAILED;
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
      for (const id of players.keys()) settle(id);
      if (msg.session) sessionStorage.setItem(SESSION_KEY, msg.session);
      regions = msg.regions;
      await tick();
      drawMaps();
      drawn("view");
      return;
    }
    const touched = Object.entries(msg.cells).filter(([, c]) => c.length).map(([id]) => id);
    for (const id of [...touched, ...msg.regions.map((r) => r.id), ...msg.remove]) settle(id);
    const byId = new Map(regions.map((r) => [r.id, r]));
    for (const id of msg.remove) byId.delete(id);
    const whole = new Set<string>();
    for (const r of msg.regions) {
      byId.set(r.id, r);
      whole.add(r.id);
    }
    for (const [id, code] of Object.entries(msg.code ?? {})) {
      const r = byId.get(id);
      if (r) byId.set(id, { ...r, code });
    }
    for (const [id, y, line] of msg.rows) {
      const r = byId.get(id);
      if (!r) continue;
      const lines = r.lines.slice();
      lines[y] = line;
      byId.set(id, { ...r, lines });
    }
    regions = [...byId.values()];
    await tick();
    drawMaps(whole);
    for (const [id, changed] of Object.entries(msg.cells)) {
      const m = maps.get(id);
      if (!m) continue;
      m.canvas.drawCells(m.grid, m.grid.apply(changed));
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
      if (ended) return;
      status = "reconnecting…";
      setTimeout(connect, RECONNECT_MS);
    };
  }

  function onKey(ev: KeyboardEvent): void {
    const msg = keyMessage(ev);
    if (msg === null) return;
    ev.preventDefault(); // every key sent is the app's: no reload, no address bar, no browser undo (GUARDED)
    keySent();
    send(msg);
  }

  function onResize(): void {
    if (!metrics) return;
    metrics = { ...metrics, dpr: window.devicePixelRatio || 1 };
    const now = cellsOfWindow();
    if (now[0] === size[0] && now[1] === size[1]) {
      drawMaps();
      return;
    }
    size = now;
    resizeSent();
    send({ type: "resize", cols: size[0], rows: size[1] });
  }

  function cell(ev: MouseEvent): [number, number] | null {
    return metrics ? cellAt(ev.clientX, ev.clientY, metrics.cw, metrics.lh) : null;
  }

  function onMouse(action: "down" | "up", ev: MouseEvent): void {
    const at = cell(ev);
    if (at) send({ type: "mouse", action, cell: at, button: ev.button, ...modifiers(ev) });
  }

  function onMove(ev: MouseEvent): void {
    const at = cell(ev);
    held = modifiers(ev);
    if (at) moves.move(at);
  }

  function onWheel(ev: WheelEvent): void {
    const at = cell(ev);
    if (!at || !ev.deltaY) return;
    ev.preventDefault();
    send({ type: "mouse", action: "wheel", cell: at, dy: ev.deltaY > 0 ? 1 : -1, ...modifiers(ev) });
  }

  onMount(() => {
    void (async () => {
      await Promise.all([document.fonts.load(`400 16px ${FONT}`), document.fonts.load(`700 16px ${FONT}`)]);
      metrics = measure();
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

<!-- svelte-ignore a11y_no_static_element_interactions -->
<main
  onmousedown={(ev) => onMouse("down", ev)}
  onmouseup={(ev) => onMouse("up", ev)}
  onmousemove={onMove}
  onwheel={onWheel}
  oncontextmenu={(ev) => ev.preventDefault()}
>
  <span class="measure" bind:this={measureEl}>{"0".repeat(200)}</span>
  {#each regions as region (region.id)}
    <Region {region} />
    {#if region.code}
      <!-- svelte-ignore a11y_no_static_element_interactions -->
      <div
        use:codeFor={region}
        class="code"
        data-code={region.id}
        onmousedown={(ev) => ev.stopPropagation()}
        onmouseup={(ev) => ev.stopPropagation()}
        style="left:{region.box[0] + region.code.at[0]}ch;top:calc({region.box[1] +
          region.code.at[1]} * var(--line));width:{region.code.size[0]}ch;height:calc({region.code
          .size[1]} * var(--line))"
      ></div>
    {/if}
    {#if region.map}
      <canvas
        use:canvasFor={region.id}
        class="map"
        data-map={region.id}
        style="left:{region.box[0] + region.map.at[0]}ch;top:calc({region.box[1] + region.map.at[1]} * var(--line))"
      ></canvas>
    {/if}
  {/each}
  {#if status}<div class="status">{status}</div>{/if}
</main>
