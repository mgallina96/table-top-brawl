<script lang="ts">
  // The fighters side by side: a narrow card each with their map label, two thin bars (HP, stamina) and icons for
  // what affects them: three, a count on its icon's corner, then "+2" for the rest. Past the bar's width it scrolls sideways (the wheel does it
  // too), the acting fighter's card kept in view. A fighter whose portrait has a face has it at the card's left
  // (Face.svelte), in a wider card. A card's name and details are App's tooltip (FighterTip.svelte).
  import { inkOn, parse } from "../colour";
  import type { FighterCard } from "../protocol";
  import type { Face as FaceData } from "../faces";
  import { fitIcons } from "../statusicons";
  import { ui } from "../store.svelte";
  import { box as layoutBox, kindOf, rulesOf } from "../style";
  import Face from "./Face.svelte";
  import Frame from "./Frame.svelte";
  import StatusIcon from "./StatusIcon.svelte";
  import type { KitProps } from "./props";

  let { box, parent, ink, collapse = 0 }: KitProps = $props();

  const n = $derived(box.n);
  const b = $derived(layoutBox(rulesOf(n, { focus: false, within: false }), { ...parent, collapse }, ink, kindOf(n)));
  const cards = $derived((n.cards as FighterCard[]) ?? []);
  const faces = $derived((n.faces as Record<string, FaceData>) ?? {});
  const acting = $derived(cards.find((c) => c.mark === "actor")?.id);
  const part = (value: number, top: number) => `${top ? Math.max(0, Math.min(100, (100 * value) / top)) : 0}%`;
  const colour = (c: FighterCard) => inkOn(parse(c.background) ?? b.ink.bg, parse(c.color) ?? b.ink.fg);

  let row: HTMLElement | undefined = $state();
  $effect(() => {
    void ui.generation;
    if (acting === undefined || !row) return;
    row.querySelector(`[data-opt="${CSS.escape(acting)}"]`)?.scrollIntoView({ block: "nearest", inline: "nearest" });
  });

  function wheel(ev: WheelEvent): void {
    if (row && !ev.shiftKey) row.scrollLeft += ev.deltaY;
  }
</script>

<Frame {b} id={n.id} kind="fighters" click>
  <div class="fbar" bind:this={row} onwheel={wheel}>
    {#each cards as c (c.id)}
      {@const icons = fitIcons(c.icons ?? [])}
      {@const face = c.face ? faces[c.face] : undefined}
      <div
        class="fcard {c.state ? `-${c.state}` : ''} {c.mark ? `-${c.mark}` : ''} {face ? '-faced' : ''}"
        data-opt={c.id}
        data-tip={c.name}
        data-fighter={c.id}
        style={c.background ? `background-color:${c.background}` : ""}
      >
        {#if face}<Face {face} card={c} />{/if}
        <div class="finfo">
          <div class="fname">
            <span class="flabel" style="color:{colour(c)}">{c.label}</span>
            {#if c.auto}<span class="fauto">AI</span>{/if}
          </div>
          <div class="fmeter -hp"><div style="width:{part(c.hp, c.max_hp)};background-color:{c.hp_color}"></div></div>
          <div class="fmeter -st"><div style="width:{part(c.stamina, c.max_stamina)}"></div></div>
          <div class="ficons">
            {#each icons.shown as [icon, count], i (i)}
              <span class="ficon"><StatusIcon name={icon} />{#if count > 1}<b class="fcount">{count}</b>{/if}</span>
            {/each}
            {#if icons.more}<span class="ficon fmore">+{icons.more}</span>{/if}
          </div>
        </div>
      </div>
    {/each}
  </div>
</Frame>
