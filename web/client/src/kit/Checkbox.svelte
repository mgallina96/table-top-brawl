<script lang="ts">
  // A tick box (the editor's Tick): `[x]` / `[ ]` in the button part's look, then ` label ` in the label's (the
  // block cursor's while focused); the parts' styles over them.
  import { hex, inkOn, over, parse, textStyle } from "../colour";
  import { ui } from "../store.svelte";
  import { box as layoutBox, inkOf, rulesOf } from "../style";
  import { spanCss } from "../text";
  import Frame from "./Frame.svelte";
  import type { KitProps } from "./props";

  let { box, parent, ink, collapse = 0 }: KitProps = $props();

  const n = $derived(box.n);
  const focus = $derived(ui.focus === n.id);
  const b = $derived(layoutBox(rulesOf(n, { focus, within: focus }), { ...parent, collapse }, ink, "checkbox"));
  const on = $derived(!!n.value);
  const parts = $derived(n.parts ?? {});
  const button = $derived(
    inkOf(
      {
        color: on ? "$text-success" : "$panel-darken-2",
        background: "$panel",
        ...(parts.button ?? {}),
        ...(on ? (parts["button-on"] ?? {}) : {}),
      },
      b.ink,
    ).ink,
  );
  const labelRules = $derived({
    ...(focus
      ? { color: "$block-cursor-foreground", background: "$block-cursor-background", "text-style": "$block-cursor-text-style" }
      : {}),
    ...(parts.label ?? {}),
    ...(on ? (parts["label-on"] ?? {}) : {}),
  });
  const label = $derived(inkOf(labelRules, b.ink).ink);
  const labelLook = $derived(textStyle(labelRules["text-style"]) ?? {});
</script>

<Frame {b} id={n.id} kind="checkbox" cls={n.cls ?? ""} click tip={n.tip}>
  <div class="ln nw el">
    <span style="color:{inkOn(button.bg, button.fg)};background-color:{hex(button.bg)}">{on ? "[x]" : "[ ]"}</span><span
      style="{spanCss({}, label, labelLook)};background-color:{hex(label.bg)}">{` ${n.label} `}</span>
  </div>
</Frame>
