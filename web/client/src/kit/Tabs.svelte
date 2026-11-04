<script lang="ts">
  // Tabbed content: the tab bar (each label padded a cell each side, the active one lit, the block cursor's look
  // while focused; a click on a tab moves there) with its underline, then the active pane's components.
  import { hex, inkOn, over, parse, textStyle } from "../colour";
  import { ui } from "../store.svelte";
  import { box as layoutBox, collapses, DEFAULTS, grows, kindOf, rulesOf, type Parent, type Styled } from "../style";
  import { spanCss, width } from "../text";
  import Frame from "./Frame.svelte";
  import Node from "./Node.svelte";
  import type { KitProps } from "./props";

  let { box, parent, ink, collapse = 0 }: KitProps = $props();

  const n = $derived(box.n);
  const focus = $derived(ui.focus === n.id);
  const grow = $derived(grows(n, (x) => (x.c as Styled[]) ?? []));
  const b = $derived(
    layoutBox(rulesOf(n, { focus, within: ui.path.has(n.id) }), { ...parent, collapse }, ink, "tabbed", grow),
  );
  const panes = $derived((n.panes as [string, string][]) ?? []);
  const active = $derived(n.active as string);
  const lit = $derived.by(() => {
    const bg = over(b.ink.bg, parse("$block-cursor-background")!);
    return { fg: over(bg, parse("$block-cursor-foreground")!), bg };
  });
  const look = textStyle("$block-cursor-text-style") ?? {};
  const span = $derived.by(() => {
    let at = 0;
    for (const [pid, label] of panes) {
      if (pid === active) return [at + 1, width(label)];
      at += width(label) + 2;
    }
    return [0, 0];
  });
  const dim = $derived(inkOn(b.ink.bg, over(b.ink.bg, parse(focus ? "$foreground 30%" : "$foreground 10%")!)));
  const bar = $derived(inkOn(b.ink.bg, over(b.ink.bg, parse("$block-cursor-background")!)));
  const kp: Parent = { layout: "vertical", cross: "flex-start" };
  const margins = $derived(collapses(box.kids.map((c) => ({ ...DEFAULTS[kindOf(c.n)], ...(c.n.style ?? {}) })), "vertical"));
</script>

<Frame {b} id={n.id} kind="tabbed" cls={n.cls ?? ""} click tip={n.tip}>
  <div class="tabbar">
    <div class="ln nw">
      {#each panes as [pid, label] (pid)}<span
          class="tab"
          data-opt={pid}
          style={pid === active && focus
            ? spanCss({}, lit, look) + `;background-color:${hex(lit.bg)}`
            : `color:${inkOn(b.ink.bg, over(b.ink.bg, parse(pid === active ? "$foreground" : "$foreground 50%")!))}`}>{` ${label} `}</span
        >{/each}
    </div>
    <div class="uline" style="--dim:{dim}"><span style="left:calc({span[0]} * var(--cell));width:calc({span[1]} * var(--cell));background:{bar}"></span></div>
  </div>
  {#each box.kids as c, i (c.n.id)}<Node box={c} parent={kp} ink={b.ink} collapse={margins[i]} />{/each}
</Frame>
