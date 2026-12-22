// What every kit component is given: its node's box, where it sits (its parent's layout and the margin collapsed
// with the sibling before it), the ink beneath it, and for a list drawn as its pane the pane's node.
import type { Node } from "../protocol";
import type { NodeBox } from "../store.svelte";
import type { Ink, Parent } from "../style";

export interface KitProps {
  box: NodeBox;
  parent: Parent;
  ink: Ink;
  collapse?: number;
  modal?: boolean;
  pane?: Node;
}

/** The kinds a click is sent for (besides any component that takes the focus). */
export const CLICKABLE = new Set([
  "Button",
  "OptionList",
  "SelectionList",
  "Input",
  "Select",
  "Checkbox",
  "Tree",
  "Tabs",
  "Collapsible",
  "Selector",
  "FighterBar",
]);
