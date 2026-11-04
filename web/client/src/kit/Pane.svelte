<script lang="ts">
  // A pane: a list, tree, map or code editor drawn as its one component with the pane's border and title (the
  // screens have always drawn it so), else a container with the title and panel key in its border.
  import Container from "./Container.svelte";
  import Node from "./Node.svelte";
  import type { KitProps } from "./props";

  let props: KitProps = $props();
</script>

{#if props.box.n.list && props.box.kids[0]}
  <Node box={props.box.kids[0]} parent={props.parent} ink={props.ink} collapse={props.collapse} pane={props.box.n} />
{:else}
  <Container {...props} />
{/if}
