<script lang="ts">
  // The fighters side by side: a narrow card each with their map label, two thin bars (HP, stamina) and an icon per
  // thing that affects them, "+3" for those with no room. Past the bar's width it scrolls sideways (the wheel does it
  // too), the acting fighter's card kept in view. A card's name and details are App's tooltip (FighterTip.svelte).
  import { inkOn, parse } from "../colour";
  import type { FighterCard } from "../protocol";
  import { fitIcons } from "../statusicons";
  import { ui } from "../store.svelte";
  import { box as layoutBox, kindOf, rulesOf } from "../style";
  import Frame from "./Frame.svelte";
  import StatusIcon from "./StatusIcon.svelte";
  import type { KitProps } from "./props";

  let { box, parent, ink, collapse = 0 }: KitProps = $props();

  const n = $derived(box.n);
  const b = $derived(layoutBox(rulesOf(n, { focus: false, within: false }), { ...parent, collapse }, ink, kindOf(n)));
  const cards = $derived((n.cards as FighterCard[]) ?? []);
  const acting = $derived(cards.find((c) => c.mark === "actor")?.id);
  const part = (value: number, top: number) => `${top ? Math.max(0, Math.min(100, (100 * value) / top)) : 0}%`;
  const colour = (c: FighterCard) => inkOn(parse(c.background) ?? b.ink.bg, parse(c.color) ?? b.ink.fg);

  let room = $state(0); // an icon row's width (px): every card is as wide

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
    {#each cards as c, k (c.id)}
      {@const icons = fitIcons(c.icons ?? [], room || Infinity)}
      <div
        class="fcard {c.state ? `-${c.state}` : ''} {c.mark ? `-${c.mark}` : ''}"
        data-opt={c.id}
        data-tip={c.name}
        data-fighter={c.id}
        style={c.background ? `background-color:${c.background}` : ""}
      >
        <div class="fname">
          <span class="flabel" style="color:{colour(c)}">{c.label}</span>
          {#if c.auto}<span class="fauto">AI</span>{/if}
        </div>
        <div class="fmeter -hp"><div style="width:{part(c.hp, c.max_hp)};background-color:{c.hp_color}"></div></div>
        <div class="fmeter -st"><div style="width:{part(c.stamina, c.max_stamina)}"></div></div>
        {#if k === 0}<div bind:clientWidth={room}></div>{/if}
        <div class="ficons">
          {#each icons.shown as [icon, count], i (i)}
            <span class="ficon"><StatusIcon name={icon} />{#if count > 1}{count}{/if}</span>
          {/each}
          {#if icons.more}<span class="ficon fmore">+{icons.more}</span>{/if}
        </div>
      </div>
    {/each}
  </div>
</Frame>
