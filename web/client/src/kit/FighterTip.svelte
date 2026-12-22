<script lang="ts">
  // A fighter's details, in the tooltip over their card: HP and stamina in numbers, then a line per thing that
  // affects them, in words beside its icon.
  import type { FighterCard } from "../protocol";
  import StatusIcon from "./StatusIcon.svelte";

  let { card }: { card: FighterCard } = $props();
</script>

<div class="ftip">
  <div class="ftname">{card.name}{#if card.auto}<span class="fauto"> AI</span>{/if}</div>
  <div><span style="color:{card.hp_color}">HP {card.hp}/{card.max_hp}</span> · <span class="ftst">Stamina {card.stamina}/{card.max_stamina}</span></div>
  {#each card.details ?? [] as [icon, words], i (i)}
    <div class="ftline">{#if icon}<StatusIcon name={icon} />{/if}<span>{words}</span></div>
  {/each}
</div>
