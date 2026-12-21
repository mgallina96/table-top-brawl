<script lang="ts">
  // A text field: a real <input> the browser edits (typing, the caret, selection, paste, undo), each change sent
  // as `input` with the version it edited; a value the presenter set (a new version) replaces it. A suggestion's
  // rest shows dim after the value while the caret is at its end; `right` there takes it (Textual's suggester).
  import { hex, inkOn, over, parse } from "../colour";
  import { send } from "../net";
  import { ui } from "../store.svelte";
  import { box as layoutBox, rulesOf } from "../style";
  import { suggested } from "../text";
  import Frame from "./Frame.svelte";
  import type { KitProps } from "./props";

  let { box, parent, ink, collapse = 0 }: KitProps = $props();

  const n = $derived(box.n);
  const focus = $derived(ui.focus === n.id);
  const rules = $derived(rulesOf(n, { focus, within: focus }));
  const b = $derived(layoutBox(rules, { ...parent, collapse }, ink, "input"));
  const ph = $derived(inkOn(b.ink.bg, over(b.ink.bg, parse(n.parts?.placeholder?.color ?? "$text-disabled")!)));
  const sugColour = $derived(inkOn(b.ink.bg, over(b.ink.bg, parse("$text-disabled")!)));

  let field: HTMLInputElement | undefined = $state();
  let version = -1;
  let typed = $state(""); // the value as the field shows it (for the suggestion)
  let atEnd = $state(true);

  const suggestion = $derived(suggested(typed, (n.sug as string[]) ?? []));
  const rest = $derived(focus && atEnd && suggestion.length > typed.length ? suggestion.slice(typed.length) : "");

  // the presenter's value: a new version replaces what the field shows; a field the browser doesn't edit follows it
  $effect(() => {
    const v = n.v as number;
    const value = (n.value as string) ?? "";
    if (!field) return;
    if (v !== version || document.activeElement !== field) {
      if (field.value !== value) field.value = value;
      version = v;
      typed = value;
    }
  });

  // the server's focus: the browser's focus goes to the field (its text selected when Textual would select it)
  $effect(() => {
    if (!field) return;
    if (focus && document.activeElement !== field) {
      field.focus({ preventScroll: true });
      if (n.selall) field.select();
      else field.setSelectionRange(field.value.length, field.value.length);
    } else if (!focus && document.activeElement === field) {
      field.blur();
    }
  });

  function caret(): void {
    if (field) atEnd = field.selectionStart === field.value.length && field.selectionEnd === field.value.length;
  }

  function edited(): void {
    if (!field) return;
    typed = field.value;
    caret();
    send({ type: "input", id: n.id, v: version, value: field.value });
  }

  function onKey(ev: KeyboardEvent): void {
    if (!field) return;
    if (ev.key === "ArrowRight" && !ev.shiftKey && !ev.ctrlKey && !ev.altKey && rest) {
      ev.preventDefault();
      ev.stopPropagation();
      field.value = suggestion;
      edited();
    }
  }
</script>

<Frame {b} id={n.id} kind="input" cls={n.cls ?? ""} click tip={n.tip}>
  <div class="field">
    <input
      bind:this={field}
      type={n.pw ? "password" : "text"}
      spellcheck="false"
      autocomplete="off"
      maxlength={(n.ml as number) || undefined}
      placeholder={(n.ph as string) ?? ""}
      data-field={n.id}
      style="color:{inkOn(b.ink.bg, b.ink.fg)};--ph:{ph}"
      oninput={edited}
      onkeydown={onKey}
      onkeyup={caret}
      onmouseup={caret}
      onselect={caret}
    />
    {#if rest}<span class="sug" style="left:calc({typed.length} * var(--cell) - {field?.scrollLeft ?? 0}px);color:{sugColour}"
        >{rest}</span
      >{/if}
  </div>
</Frame>
