<script lang="ts">
  // A box holding others (Root, Row, Column, Grid, a pane that isn't a list, a switcher): its children laid out as
  // its layout says, the docked ones at their edges around the rest, touching margins collapsed as Textual's.
  import { titled, ui } from "../store.svelte";
  import {
    box as layoutBox,
    childParent,
    collapses,
    DEFAULTS,
    grows,
    kindOf,
    rulesOf,
    type Parent,
    type Rules,
    type Styled,
  } from "../style";
  import Frame from "./Frame.svelte";
  import Node from "./Node.svelte";
  import { CLICKABLE, type KitProps } from "./props";

  let { box, parent, ink, collapse = 0, modal = false }: KitProps = $props();

  const n = $derived(box.n);
  const focus = $derived(ui.focus === n.id);
  const within = $derived(ui.path.has(n.id));
  const kind = $derived(kindOf(n, modal));
  const rules = $derived(rulesOf(n, { focus, within, modal }));
  const grow = $derived(grows(n, (x) => (x.c as Styled[]) ?? []));
  const b = $derived(layoutBox(rules, { ...parent, collapse }, ink, kind, grow));
  const kp = $derived(childParent(rules));

  /** A child's own rules as far as its place goes (its dock and margin): a list pane's are its list's. */
  function placeRules(c: typeof box): Rules {
    const node = c.n.k === "Pane" && c.n.list && c.kids[0] ? c.kids[0].n : c.n;
    return { ...DEFAULTS[kindOf(node)], ...(node.style ?? {}) };
  }

  const shown = $derived(box.kids.filter((c) => (c.n.style?.display ?? "") !== "none"));
  const placed = $derived(shown.map((c) => ({ c, r: placeRules(c) })));
  const docked = $derived(placed.some((p) => p.r.dock && p.r.dock !== "none"));
  const rest = $derived(placed.filter((p) => !p.r.dock || p.r.dock === "none"));
  const margins = $derived(collapses(rest.map((p) => p.r), kp.layout));
  const edge = (side: string) => placed.filter((p) => p.r.dock === side);
  const DOCK =
    ";display:grid;grid-template-areas:'t t t' 'l m r' 'b b b';grid-template-rows:auto minmax(0,1fr) auto;" +
    "grid-template-columns:auto minmax(0,1fr) auto";
  const click = $derived(!!n.f || CLICKABLE.has(n.k));
</script>

<Frame
  {b}
  id={n.id}
  {kind}
  cls={n.cls ?? ""}
  title={titled((n.title as string) ?? "", box.level)}
  sub={[box.lead, (n.sub as string) ?? ""].filter(Boolean).join(" · ")}
  {click}
  tip={n.tip}
  measure={!!n.rs}
  innerExtra={docked ? DOCK : ""}
>
  {#if docked}
    {#each [["t", "top", "vertical"], ["b", "bottom", "vertical"], ["l", "left", "horizontal"], ["r", "right", "horizontal"]] as [area, side, dir] (area)}
      {@const items = edge(side)}
      {#if items.length}
        <div class="dk" style="grid-area:{area};display:flex;flex-direction:{dir === 'vertical' ? 'column' : 'row'}">
          {#each items as p (p.c.n.id)}<Node box={p.c} parent={{ layout: `dock-${side}` } as Parent} ink={b.ink} />{/each}
        </div>
      {/if}
    {/each}
    <div class="dk dm" style="grid-area:m;{b.inner}">
      {#each rest as p, i (p.c.n.id)}<Node box={p.c} parent={kp} ink={b.ink} collapse={margins[i]} />{/each}
    </div>
  {:else}
    {#each rest as p, i (p.c.n.id)}<Node box={p.c} parent={kp} ink={b.ink} collapse={margins[i]} />{/each}
  {/if}
</Frame>
