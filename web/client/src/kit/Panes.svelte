<script lang="ts">
  // The fight screen's panes (kit.Panes, `layout: "fight"`): every one in the page, each in a place of the grid
  // layout.ts makes from the window's size and what shows (screen.ts). A pane not shown keeps the size it had last
  // (one never shown, the size it would have) out of sight, so a log keeps its scroll and a map its window; the maps
  // in it paint nothing (NodeBox.hidden).
  import { untrack } from "svelte";
  import { roomOf, tracks, type Role } from "../layout";
  import { metrics } from "../net";
  import { shownOf, visible, type PanesNode } from "../screen";
  import { ui } from "../store.svelte";
  import { box as layoutBox, rulesOf } from "../style";
  import Frame from "./Frame.svelte";
  import Node from "./Node.svelte";
  import type { KitProps } from "./props";

  let { box, parent, ink, collapse = 0 }: KitProps = $props();

  const n = $derived(box.n as PanesNode);
  const b = $derived(layoutBox(rulesOf(n, { focus: false, within: false }), { ...parent, collapse }, ink, "vertical"));
  const size = $derived<[number, number]>([ui.size[0] - n.beside, ui.size[1]]);
  const s = $derived(ui.fight?.key === n.fight ? ui.fight.state : null);
  const noted = $derived(box.kids.some((c) => n.roles[c.n.id] === "note" && (c.n.text as unknown[][] | undefined)?.some((l) => l.length))); // lines came below
  const grid = $derived(s && tracks(size, shownOf(s, size), n.strip, noted));
  const areas = $derived(grid?.areas.map((row) => `"${row.join(" ")}"`).join(" ") ?? "");

  const wraps: Record<string, HTMLElement> = $state({});
  let kept = $state<Record<string, [number, number]>>({}); // the size a hidden pane had, in CSS pixels
  const off = (role: Role): boolean => !s || !visible(role, s, { size, panes: n }) || (role === "note" && !noted);
  const out = $derived(Object.fromEntries(box.kids.map((c) => [c.n.id, off(n.roles[c.n.id])])));

  $effect.pre(() => {
    const now = out;
    untrack(() => {
      for (const c of box.kids) {
        const id = c.n.id;
        if (now[id] && !c.hidden && wraps[id] && kept[id] === undefined) {
          const r = wraps[id].getBoundingClientRect(); // as it still shows
          kept[id] = [r.width, r.height];
        } else if (!now[id]) delete kept[id];
        c.hidden = now[id];
      }
    });
  });

  function place(id: string, role: Role): string {
    if (!out[id]) return `grid-area:${role}`;
    const [cols, rows] = roomOf(role, size);
    const [w, h] = kept[id] ?? [cols * metrics.cw, rows * metrics.lh];
    return `position:absolute;left:0;top:0;width:${w}px;height:${h}px;visibility:hidden;pointer-events:none`;
  }
</script>

<Frame
  {b}
  id={n.id}
  kind="panes"
  innerExtra=";display:grid;position:relative;overflow:hidden;grid-template-columns:{grid?.columns};grid-template-rows:{grid?.rows};grid-template-areas:{areas}"
>
  {#each box.kids as c (c.n.id)}
    <div class="pane" data-role={n.roles[c.n.id]} bind:this={wraps[c.n.id]} style="display:flex;flex-direction:column;min-width:0;min-height:0;{place(c.n.id, n.roles[c.n.id])}">
      <Node box={c} parent={{ layout: "vertical", cross: "flex-start" }} ink={b.ink} />
    </div>
  {/each}
</Frame>
