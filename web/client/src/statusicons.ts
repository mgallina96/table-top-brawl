// The fighters' bar's icons: what affects a fighter (roster.py's condition_items(): a condition's own name, `resist`,
// `hold`, `holding`, `dead`) as line drawings on a 16 x 16 box, in a colour by what it does to them.
const HARM = "#e06060";
const HINDER = "#e0a848";
const HELP = "#6cc46c";
const NEUTRAL = "#b8c0cc";

export interface StatusIcon {
  d: string; // the strokes
  fill?: string; // the filled parts
  colour: string;
}

export const STATUS_ICONS: Record<string, StatusIcon> = {
  // hurt
  bleeding: { d: "", fill: "M8 1.5C5.5 5 3.5 7.5 3.5 10a4.5 4.5 0 0 0 9 0C12.5 7.5 10.5 5 8 1.5Z", colour: "#e04848" },
  burning: {
    d: "",
    fill: "M8.5 1c.4 2.6 4.5 4.600 4.500 8.700A4.700 4.700 0 0 1 8.200 15 4.700 4.700 0 0 1 3.500 10.200c0-2 1-3.300 2-4.300.1 1.300.6 2 1.300 2.300C6.500 5.500 6.800 3 8.500 1Z",
    colour: "#f08030",
  },
  poisoned: { d: "M6 1.5h4M6.500 1.500v4.500L3 12.500a1.300 1.300 0 0 0 1.200 2h7.600a1.300 1.300 0 0 0 1.200-2L9.500 6V1.500M4.800 10h6.400", colour: "#90c040" },
  wounded: { d: "M5.500 2.500h5v3h3v5h-3v3h-5v-3h-3v-5h3z", colour: HARM },
  dead: {
    d: "M8 1.500a5.500 5.500 0 0 0-3.500 9.700V14.500h7v-3.300A5.500 5.500 0 0 0 8 1.500ZM7 14.500v-2M9 14.500v-2",
    fill: "M4.700 7.500a1.300 1.300 0 1 0 2.600 0 1.300 1.300 0 1 0-2.600 0M8.700 7.500a1.300 1.300 0 1 0 2.600 0 1.300 1.300 0 1 0-2.600 0",
    colour: NEUTRAL,
  },
  // out of it
  down: { d: "M8 1.500v8M4.500 6.500 8 10l3.500-3.500M2 14h12", colour: HARM },
  unconscious: { d: "M2 6.500h5.500L2 13.500h5.500M9.500 2h4.500l-4.500 5.500H14", colour: HARM },
  prone: { d: "M5.500 10.500H14M5.500 10.500 8.500 7.500M1.500 13.500h13", fill: "M1.500 10a1.700 1.700 0 1 0 3.400 0 1.700 1.700 0 1 0-3.400 0", colour: HINDER },
  // hindered
  dazed: { d: "M8 8.500a1 1 0 0 1 1-1 2 2 0 0 1 1.500 2.200A3 3 0 0 1 7 12a4 4 0 0 1-3-4.500A5 5 0 0 1 9.500 3 6 6 0 0 1 14 9", colour: HINDER },
  winded: { d: "M1.500 6H9a2 2 0 1 0-2-2M1.500 9h10.500a2 2 0 1 1-2 2M1.500 12H6", colour: HINDER },
  off_balance: { d: "M2 11.500 14 6.500M8 9l-2.500 5h5zM4 4.500a5 5 0 0 1 4-2.500M3.500 2v2.700h2.700", colour: HINDER },
  blinded: { d: "M1.500 8S4 3.500 8 3.500 14.500 8 14.500 8 12 12.500 8 12.500 1.500 8 1.500 8ZM2.500 14 13.500 2", colour: HINDER },
  rattled: { d: "M1.500 9.500 4 5l2.500 7L9 3.500l2.500 8 2-4.500", colour: HINDER },
  cornered: { d: "M2.500 1.500v12h12M12.500 3.500 6.500 9.500M6.500 5.500v4h4", colour: HINDER },
  pinned: { d: "M5 1.500h6M6 1.500v5l-2 2.500h8l-2-2.500v-5M8 9v5.500", colour: HINDER },
  hold: { d: "M7 9a3 3 0 0 0 4.300.3l2-2A3 3 0 0 0 9 3L8 4M9 7a3 3 0 0 0-4.300-.3l-2 2A3 3 0 0 0 7 13l1-1", colour: HINDER },
  compelled: { d: "M2 2.500h12v8H7.500L4.500 13.500v-3H2zM5 6.500h6M9 4.500l2 2-2 2", colour: HINDER },
  slowed: { d: "M3.500 3 8 7.500 12.500 3M3.500 8.500 8 13l4.500-4.500", colour: HINDER },
  rooted: { d: "M8 5v9.500M4.500 7.500h7M2 9.500a6 5 0 0 0 12 0M6.300 3.200a1.700 1.700 0 1 0 3.400 0 1.700 1.700 0 1 0-3.400 0", colour: HINDER },
  demoralized: { d: "M8 14 2.500 8.500a3.300 3.300 0 0 1 5-4.500L6.500 7l3 1.500L8 14l5.500-5.500a3.300 3.300 0 0 0-5-4.500", colour: HINDER },
  wet: { d: "M5.500 2C3.800 4.500 2.500 6 2.500 7.800a3 3 0 0 0 6 0C8.500 6 7.200 4.500 5.500 2ZM11.300 7.500c-1.100 1.600-2 2.700-2 3.900a2 2 0 0 0 4 0c0-1.200-.9-2.300-2-3.900Z", colour: "#5aa8e8" },
  // helped
  guarding: { d: "M8 1.500 13.500 3.500V8c0 3.500-2.500 5.500-5.500 6.500C5 13.500 2.500 11.500 2.500 8V3.500z", colour: HELP },
  bracing: { d: "M8 1.500 13.500 3.500V8c0 3.500-2.500 5.500-5.500 6.500C5 13.500 2.500 11.500 2.500 8V3.500zM8 4.500v7M5 7.500h6", colour: HELP },
  resist: { d: "M8 1.500 13.500 3.500V8c0 3.500-2.500 5.500-5.500 6.500C5 13.500 2.500 11.500 2.500 8V3.500zM5.500 8l2 2 3.500-4", colour: HELP },
  bolstered: { d: "M8 14V3M3.500 7.500 8 3l4.500 4.500", colour: HELP },
  hastened: { d: "M3 3.500 7.500 8 3 12.500M8.500 3.500 13 8l-4.500 4.500", colour: HELP },
  bloodlust: { d: "M2 3.500c2 1.500 10 1.500 12 0", fill: "M3.500 4.500 5 12.500 6.800 5.300zM12.500 4.500 11 12.500 9.200 5.300z", colour: "#f06060" },
  // neither
  holding: { d: "M4 8.500v-3a1.200 1.200 0 0 1 2.400 0V4a1.200 1.200 0 0 1 2.400 0v.8a1.200 1.200 0 0 1 2.400 0V6a1.100 1.100 0 0 1 2.200 0v4a4.500 4.500 0 0 1-9 .5L2.500 8.500A1.100 1.100 0 0 1 4 7.500", colour: NEUTRAL },
};

/** An icon for a name this client doesn't know (a newer server's condition): a ring with a dot. */
export const UNKNOWN: StatusIcon = {
  d: "M2.500 8a5.500 5.500 0 1 0 11 0 5.500 5.500 0 1 0-11 0",
  fill: "M7 8a1 1 0 1 0 2 0 1 1 0 1 0-2 0",
  colour: NEUTRAL,
};

const ICON = 16; // an icon's width (px), kit.css's .sicon
const GAP = 5; // between two icons, .ficons' gap
const DIGIT = 8; // a character of a count or of the "+3"

/** The icons that fit in `width` px and how many are left out: when some don't fit, room is kept for the "+3" that
 * says so (the card's tooltip has them all). */
export function fitIcons(icons: [string, number][], width: number): { shown: [string, number][]; more: number } {
  const wide = ([, count]: [string, number]) => ICON + (count > 1 ? 1 + DIGIT * String(count).length : 0);
  const total = (list: [string, number][]) => list.reduce((sum, icon) => sum + wide(icon) + GAP, -GAP);
  if (total(icons) <= width) return { shown: icons, more: 0 };
  let n = icons.length - 1;
  while (n > 0 && total(icons.slice(0, n)) + GAP + DIGIT * (1 + String(icons.length - n).length) > width) n--;
  return { shown: icons.slice(0, n), more: icons.length - n };
}

export const iconOf = (name: string): StatusIcon => STATUS_ICONS[name] ?? UNKNOWN;
