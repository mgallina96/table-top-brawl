// The clipboard of protocol 1.2's `copy`: the Clipboard API, its fallback for a page that isn't a secure context.
import { describe, expect, it } from "vitest";
import { type ClipboardHost, writeClipboard } from "../src/clipboard";

function host(opts: { secure: boolean; api?: "ok" | "refuse"; exec: boolean }) {
  const written: string[] = [];
  const executed: string[] = [];
  const area = { value: "", style: {} as Record<string, string>, setAttribute() {}, select() {} };
  const h: ClipboardHost = {
    secure: opts.secure,
    clipboard: opts.api
      ? {
          async writeText(text: string) {
            if (opts.api === "refuse") throw new Error("denied");
            written.push(text);
          },
        }
      : undefined,
    document: {
      createElement: () => area as unknown as HTMLTextAreaElement,
      body: { appendChild: () => undefined, removeChild: () => undefined },
      execCommand(command: string) {
        executed.push(`${command}:${area.value}`);
        return opts.exec;
      },
    },
  };
  return { h, written, executed };
}

describe("copy", () => {
  it("goes through the Clipboard API in a secure context", async () => {
    const { h, written, executed } = host({ secure: true, api: "ok", exec: true });
    expect(await writeClipboard("Aida jabs Zoie.", h)).toBe(true);
    expect(written).toEqual(["Aida jabs Zoie."]);
    expect(executed).toEqual([]);
  });

  it("falls back to a hidden text area on a page that isn't a secure context", async () => {
    const { h, written, executed } = host({ secure: false, api: "ok", exec: true });
    expect(await writeClipboard("Aida jabs Zoie.", h)).toBe(true);
    expect(written).toEqual([]);
    expect(executed).toEqual(["copy:Aida jabs Zoie."]);
  });

  it("says so when both are refused", async () => {
    const { h } = host({ secure: true, api: "refuse", exec: false });
    expect(await writeClipboard("x", h)).toBe(false);
  });
});
