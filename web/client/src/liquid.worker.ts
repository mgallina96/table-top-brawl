// The liquids' loops made off the main thread (liquid-surfaces): a kind in, its whole loop out (liquid.ts's
// buildLoop(), about half a second each). Imported `?worker&inline`, so the committed bundle stays one file.
import { buildLoop, type LiquidKind } from "./liquid";

self.onmessage = (ev: MessageEvent<LiquidKind>) => {
  (self as unknown as Worker).postMessage(buildLoop(ev.data));
};
