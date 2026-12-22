<script lang="ts">
  // A node of the tree drawn by its kind's component (a kind the client doesn't know drawn as a container).
  import Button from "./Button.svelte";
  import Checkbox from "./Checkbox.svelte";
  import CodeEditor from "./CodeEditor.svelte";
  import Collapsible from "./Collapsible.svelte";
  import Container from "./Container.svelte";
  import FighterBar from "./FighterBar.svelte";
  import Footer from "./Footer.svelte";
  import Header from "./Header.svelte";
  import Input from "./Input.svelte";
  import Log from "./Log.svelte";
  import MapView from "./Map.svelte";
  import OptionList from "./OptionList.svelte";
  import Pane from "./Pane.svelte";
  import Panes from "./Panes.svelte";
  import Select from "./Select.svelte";
  import Static from "./Static.svelte";
  import Tabs from "./Tabs.svelte";
  import Tree from "./Tree.svelte";
  import type { KitProps } from "./props";

  let props: KitProps = $props();

  const KINDS = {
    Pane,
    Panes,
    Static,
    Selector: Static,
    Log,
    Button,
    OptionList,
    SelectionList: OptionList,
    Input,
    Select,
    Checkbox,
    Tree,
    Tabs,
    Collapsible,
    CodeEditor,
    FighterBar,
    Header,
    Footer,
    Map: MapView,
  } as Record<string, typeof Container>;
  const Comp = $derived(KINDS[props.box.n.k] ?? Container);
</script>

<Comp {...props} />
