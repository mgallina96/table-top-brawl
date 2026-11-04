// A code editor (protocol v2's CodeEditor): CodeMirror 6 mounted in the component's element, coloured as
// Textual's TextArea (its text, its background, the cursor line's $boost); a soft-wrapped one wraps its lines at
// the element's width less the cursor's cell, as Textual's soft-wrapped TextArea does. The server owns the text:
// each transaction's changes go back as an `edit` of the version the view shows; a new version from the server
// replaces the document. The keys the server keeps (Esc, the program's priority bindings) are sent on, not edited.
import { defaultKeymap, history, historyKeymap, indentWithTab } from "@codemirror/commands";
import { EditorState, type ChangeSet } from "@codemirror/state";
import { EditorView, highlightActiveLine, keymap } from "@codemirror/view";
import { keyMessage, type KeyLike } from "./input";

/** What the editor shows: its text and version, whether it has the focus, the keys it sends on (`keep`), its
 * colours (text, background, cursor line), and `wrap`: the width in cells its lines wrap at, when they wrap. */
export interface CodeData {
  id: string;
  text: string;
  version: number;
  focus: 0 | 1;
  keep: string[];
  fg: string;
  bg: string;
  line: string;
  wrap?: number;
}

/** A transaction's changes as `[from, to, inserted]`, each against the document before it (ChangeSet order). */
export function encodeChanges(changes: ChangeSet): [number, number, string][] {
  const out: [number, number, string][] = [];
  changes.iterChanges((fromA, toA, _fromB, _toB, inserted) => {
    out.push([fromA, toA, inserted.toString()]);
  });
  return out;
}

/** `text` with changes `[from, to, inserted]` made (each against `text` as it was): what the server does. */
export function applyChanges(text: string, changes: [number, number, string][]): string {
  const spans = [...changes].sort((a, b) => b[0] - a[0]);
  for (const [a, b, ins] of spans) text = text.slice(0, a) + ins + text.slice(b);
  return text;
}

/** The key message of `ev` when the server keeps that key (it goes to the server, not the editor), else null. */
export function keptKey(ev: KeyLike, keep: string[]): { type: "key"; key: string } | null {
  const msg = keyMessage(ev);
  if (msg === null || msg.type !== "key") return null;
  return keep.includes(msg.key) ? msg : null;
}

/** How a wrapping region's lines break, as Textual's soft wrap: a word and the spaces after it move down together
 * (`break-spaces`: no space hangs past the edge), at `wrap` cells; a word wider than that folds. */
export function wrapStyle(wrap: number): Record<string, string> {
  return { whiteSpace: "break-spaces", overflowWrap: "anywhere", wordBreak: "normal", width: `${wrap}ch`, flexShrink: "0" };
}

/** The editor's look: the region's colours, the cell's line height, no gutter, Textual's cursor line (and its wrap). */
function theme(code: CodeData): ReturnType<typeof EditorView.theme> {
  return EditorView.theme(
    {
      ...(code.wrap !== undefined ? { ".cm-content.cm-lineWrapping": wrapStyle(code.wrap) } : {}),
      "&": { color: code.fg, backgroundColor: code.bg, height: "100%", fontSize: "inherit" },
      "&.cm-focused": { outline: "none" },
      ".cm-scroller": { fontFamily: "'Fira Code', monospace", lineHeight: "var(--line)", overflow: "auto" },
      ".cm-content": { padding: "0", caretColor: code.fg, fontVariantLigatures: "none" },
      ".cm-line": { padding: "0" },
      ".cm-activeLine": { backgroundColor: code.line },
      ".cm-cursor": { borderLeftColor: code.fg },
    },
    { dark: true },
  );
}

/** One code region's editor: mounted in `parent`, telling `send` its edits and its focus. */
export class CodeRegion {
  view: EditorView;
  version: number;
  private applying = false;

  constructor(
    parent: HTMLElement,
    public code: CodeData,
    private send: (msg: object) => void,
    private kept: () => void = () => {},
  ) {
    this.version = code.version;
    this.view = new EditorView({
      parent,
      state: this.state(code),
    });
    this.view.contentDOM.addEventListener("focus", () => this.send({ type: "focus", id: this.code.id }));
    this.view.contentDOM.addEventListener("keydown", (ev) => this.onKey(ev), { capture: true });
  }

  private state(code: CodeData): EditorState {
    return EditorState.create({
      doc: code.text,
      extensions: [
        history(),
        keymap.of([...defaultKeymap, ...historyKeymap, indentWithTab]),
        highlightActiveLine(),
        ...(code.wrap !== undefined ? [EditorView.lineWrapping] : []),
        theme(code),
        EditorView.updateListener.of((u) => {
          if (u.docChanged && !this.applying) {
            this.send({ type: "edit", id: this.code.id, version: this.version, changes: encodeChanges(u.changes) });
          }
        }),
      ],
    });
  }

  /** A key the server keeps goes to it (and not to the editor); the others are the editor's. */
  private onKey(ev: KeyboardEvent): void {
    const msg = keptKey(ev, this.code.keep);
    if (msg === null) {
      ev.stopPropagation(); // the editor's: not the page's key handler
      return;
    }
    ev.preventDefault();
    ev.stopPropagation();
    this.kept(); // timed as the page's own keys are (window.__fights.keys)
    this.send(msg);
  }

  /** The server's code: a new version replaces the document; the focus follows the server's. */
  update(code: CodeData): void {
    const colours =
      code.fg !== this.code.fg || code.bg !== this.code.bg || code.line !== this.code.line || code.wrap !== this.code.wrap;
    this.code = code;
    if (code.version !== this.version || colours) {
      this.version = code.version;
      this.applying = true;
      this.view.setState(this.state(code));
      this.applying = false;
    }
    if (code.focus && !this.view.hasFocus) this.view.focus();
    else if (!code.focus && this.view.hasFocus) this.view.contentDOM.blur();
  }

  destroy(): void {
    this.view.destroy();
  }
}
