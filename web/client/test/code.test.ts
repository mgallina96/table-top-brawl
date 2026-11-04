// A code region's edits as the client sends them, and the keys it sends on (protocol 1.3).
import { ChangeSet, EditorState } from "@codemirror/state";
import { describe, expect, it } from "vitest";
import { applyChanges, encodeChanges, keptKey } from "../src/code";

const key = (k: string, mods: Partial<{ ctrlKey: boolean; altKey: boolean; shiftKey: boolean; code: string }> = {}) => ({
  key: k,
  ctrlKey: false,
  metaKey: false,
  altKey: false,
  shiftKey: false,
  ...mods,
});

describe("edits", () => {
  it("are each change against the text before it", () => {
    const doc = '{\n  "cost": 3\n}';
    const state = EditorState.create({ doc });
    const tr = state.update({ changes: [{ from: 11, to: 12, insert: "4" }, { from: 0, to: 0, insert: " " }] });
    const changes = encodeChanges(tr.changes);
    expect(changes).toEqual([
      [0, 0, " "],
      [11, 12, "4"],
    ]);
    expect(applyChanges(doc, changes)).toBe(tr.state.doc.toString());
  });

  it("carry a deletion as an empty insert", () => {
    const set = ChangeSet.of([{ from: 2, to: 5 }], 8);
    expect(encodeChanges(set)).toEqual([[2, 5, ""]]);
    expect(applyChanges("abcdefgh", encodeChanges(set))).toBe("abfgh");
  });
});

describe("kept keys", () => {
  const keep = ["alt+n", "ctrl+e", "ctrl+n", "ctrl+q", "ctrl+s", "escape"];

  it("go to the server", () => {
    expect(keptKey(key("Escape"), keep)).toEqual({ type: "key", key: "escape" });
    expect(keptKey(key("s", { ctrlKey: true, code: "KeyS" }), keep)).toEqual({ type: "key", key: "ctrl+s" });
    expect(keptKey(key("q", { ctrlKey: true, code: "KeyQ" }), keep)).toEqual({ type: "key", key: "ctrl+q" });
  });

  it("leave the others to the editor (typing, arrows, a punctuation key)", () => {
    expect(keptKey(key("a"), keep)).toBeNull();
    expect(keptKey(key("{"), keep)).toBeNull();
    expect(keptKey(key("ArrowLeft"), keep)).toBeNull();
    expect(keptKey(key("z", { ctrlKey: true, code: "KeyZ" }), keep)).toBeNull();
  });
});

describe("a wrapping region (protocol 1.4)", () => {
  it("breaks after the spaces, at the wrap width, folding a long word", async () => {
    const { wrapStyle } = await import("../src/code");
    expect(wrapStyle(39)).toMatchObject({ whiteSpace: "break-spaces", overflowWrap: "anywhere", width: "39ch" });
  });
});
