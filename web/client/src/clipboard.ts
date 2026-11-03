// The browser's clipboard for protocol 1.2's `copy`: the Clipboard API where the page may use it, else a hidden text
// area and execCommand("copy") (a `--lan` page over plain http is not a secure context: no navigator.clipboard).

/** What a copy needs of the browser (the page's navigator and document; tests pass their own). */
export interface ClipboardHost {
  clipboard?: { writeText(text: string): Promise<void> };
  secure: boolean;
  document: {
    createElement(tag: "textarea"): HTMLTextAreaElement;
    body: { appendChild(el: Node): unknown; removeChild(el: Node): unknown };
    execCommand(command: string): boolean;
  };
}

export const COPY_FAILED = "Copy failed: the browser refused the clipboard";

/** Write `text` to the clipboard; whether the browser took it. */
export async function writeClipboard(text: string, host: ClipboardHost): Promise<boolean> {
  if (host.secure && host.clipboard) {
    try {
      await host.clipboard.writeText(text);
      return true;
    } catch {
      // refused (no permission, the page not focused): the fallback may still work
    }
  }
  const area = host.document.createElement("textarea");
  area.value = text;
  area.setAttribute("readonly", "");
  area.style.position = "fixed";
  area.style.opacity = "0";
  host.document.body.appendChild(area);
  area.select();
  let ok = false;
  try {
    ok = host.document.execCommand("copy");
  } catch {
    ok = false;
  }
  host.document.body.removeChild(area);
  return ok;
}

/** The page's own clipboard host. */
export function pageClipboard(): ClipboardHost {
  return { clipboard: navigator.clipboard, secure: window.isSecureContext, document };
}
