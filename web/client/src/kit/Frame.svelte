<script lang="ts">
  // A component's element: its box (size, margin, background, the border's cells as padding), its border drawn in
  // its edges (border.ts) with the pane's title and subtitle in them, and its content element (layout, scrolling).
  import type { Snippet } from "svelte";
  import { drawBorder, titleCss } from "../border";
  import { measure as measured } from "../sizes";
  import type { Box } from "../style";

  let {
    b,
    id,
    kind,
    cls = "",
    title = "",
    sub = "",
    click = false,
    tip = undefined,
    tag = "div",
    measure = false,
    part = false,
    extra = "",
    innerExtra = "",
    el = $bindable(),
    inner = $bindable(),
    children,
    overlay,
  }: {
    b: Box;
    id: string;
    kind: string;
    cls?: string;
    title?: string;
    sub?: string;
    click?: boolean;
    tip?: string;
    tag?: string;
    measure?: boolean;
    part?: boolean;
    extra?: string;
    innerExtra?: string;
    el?: HTMLElement;
    inner?: HTMLElement;
    children?: Snippet;
    overlay?: Snippet;
  } = $props();

  const drawn = $derived(drawBorder(b.edges, b.ink.bg, b.bg));
  const background = $derived(b.bg && drawn.paintsBackground ? `;background-color:${b.bg}` : "");
  $effect(() => {
    if (measure && inner) return measured(id, inner);
  });
</script>

<svelte:element
  this={tag}
  bind:this={el}
  class="k k-{kind} {cls}"
  data-id={part ? undefined : id}
  data-click={click ? id : undefined}
  data-tip={tip}
  style={b.outer + background + extra}
  role="none"
  tabindex={tag === "button" ? -1 : undefined}
>
  {#if drawn.background}<div class="bd" style={drawn.background}></div>{/if}
  {#each drawn.pieces as piece, i (i)}<div class="bd" style={piece}></div>{/each}
  {#if title && b.edges.top}<span class="bt" style={titleCss(b.edges, b.ink.bg, b.bg, "top")}>{` ${title} `}</span>{/if}
  {#if sub && b.edges.bottom}<span class="bt" style={titleCss(b.edges, b.ink.bg, b.bg, "bottom")}>{` ${sub} `}</span>{/if}
  <div class="in" bind:this={inner} style={b.inner + innerExtra}>{@render children?.()}</div>
  {@render overlay?.()}
</svelte:element>
