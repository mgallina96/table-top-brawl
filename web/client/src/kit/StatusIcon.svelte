<script lang="ts">
  // One of the fighters' bar's icons (statusicons.ts), as high as the text around it.
  import { iconOf } from "../statusicons";

  let { name }: { name: string } = $props();
  const icon = $derived(iconOf(name));
</script>

<svg class="sicon" viewBox="0 0 16 16" data-icon={name} aria-label={name} style="color:{icon.colour}">
  {#if icon.d}<path d={icon.d} fill="none" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round" />{/if}
  {#if icon.fill}<path d={icon.fill} fill="currentColor" />{/if}
</svg>
