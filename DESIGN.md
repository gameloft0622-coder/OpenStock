---
version: alpha
name: OpenStock
description: OpenStock's design language — a dark, warm "dashboard-craft" workspace for market data. A floated app shell sits on a near-black page, with browser-style tabs, hatched frames around raised cards, and bento stat tiles. Two hues carry everything: a warm neutral (OKLCH hue 95) and OpenStock teal (hue 176). Up and down share one lightness so neither shouts.

# Source of truth: app/globals.css (OKLCH). Hex values here are sRGB conversions for tools
# that cannot read OKLCH. When the two disagree, globals.css wins — update this file.
colors:
  page: "#080705"          # oklch(0.13 0.006 95) — behind the floated app, sidebar bg
  side: "#0f0e0b"          # oklch(0.165 0.007 95) — app frame + tab chrome
  frame: "#14130f"         # oklch(0.185 0.007 95) — hatch shell (recessed)
  canvas: "#181714"        # oklch(0.205 0.007 95) — workspace; active tab
  card: "#1f1e1a"          # oklch(0.235 0.008 95) — raised inner card
  hover: "#282622"         # oklch(0.27 0.008 95)
  line: "#2c2b27"          # oklch(0.29 0.008 95)
  line-strong: "#3f3d37"   # oklch(0.36 0.01 95)
  text: "#f0eeea"          # oklch(0.95 0.006 95)
  muted: "#adaba3"         # oklch(0.74 0.012 95)
  faint: "#88867e"         # oklch(0.62 0.012 95)
  brand: "#47d9bb"         # oklch(0.80 0.13 176) — fills + icons only
  brand-strong: "#37bda2"  # oklch(0.72 0.12 176)
  brand-ink: "#6ae7cb"     # oklch(0.85 0.12 176) — the ONLY brand colour allowed as text
  brand-soft: "#0d382f"    # oklch(0.31 0.05 176) — brand fill behind text
  on-brand: "#01201a"      # oklch(0.22 0.04 176) — text on brand fills
  up: "#3eba65"            # oklch(0.70 0.164 150)
  up-soft: "#17351f"       # oklch(0.30 0.055 150)
  down: "#f2706a"          # oklch(0.70 0.162 25)
  down-soft: "#462220"     # oklch(0.30 0.055 25)
  warn: "#e1a356"          # oklch(0.76 0.119 70)

typography:
  page-title:
    fontFamily: Plus Jakarta Sans
    fontSize: 24px
    fontWeight: 700
    lineHeight: 1.2
    letterSpacing: -0.04em
  stat:
    fontFamily: Plus Jakarta Sans
    fontSize: 28px
    fontWeight: 700
    lineHeight: 1
    letterSpacing: -0.04em
  section-title:
    fontFamily: Plus Jakarta Sans
    fontSize: 15px
    fontWeight: 700
    lineHeight: 1.3
    letterSpacing: -0.02em
  body:
    fontFamily: Plus Jakarta Sans
    fontSize: 14px
    fontWeight: 400
    lineHeight: 1.45
    letterSpacing: 0
  ui:
    fontFamily: Plus Jakarta Sans
    fontSize: 14px
    fontWeight: 600
    lineHeight: 1
    letterSpacing: 0
  tile-label:
    fontFamily: Plus Jakarta Sans
    fontSize: 13.5px
    fontWeight: 600
    lineHeight: 1.2
    letterSpacing: 0
  caption:
    fontFamily: Plus Jakarta Sans
    fontSize: 12.5px
    fontWeight: 400
    lineHeight: 1.4
    letterSpacing: 0
  pill:
    fontFamily: Plus Jakarta Sans
    fontSize: 12px
    fontWeight: 700
    lineHeight: 1
    letterSpacing: 0
  kicker:
    fontFamily: Plus Jakarta Sans
    fontSize: 11px
    fontWeight: 700
    lineHeight: 1
    letterSpacing: 0.06em
  mono:
    fontFamily: IBM Plex Mono
    fontSize: 11px
    fontWeight: 600
    lineHeight: 1
    letterSpacing: 0

rounded:
  sm: 6px
  md: 8px
  btn-icon: 9px
  btn: 10px
  lg: 12px
  card: 14px
  app: 16px
  hatch: 17px
  full: 999px

spacing:
  hatch-pad: 3px
  bento-gap: 3px
  xs: 4px
  sm: 8px
  md: 12px
  lg: 14px
  xl: 16px
  xxl: 20px
  empty: 36px

components:
  app-shell:
    backgroundColor: "{colors.page}"
    layout: "grid 248px sidebar + 1fr; 10px outer gap; app panel floated with rounded.app"
  app-panel:
    backgroundColor: "{colors.side}"
    rounded: "{rounded.app}"
    shadow: "0 0 0 1px oklch(1 0 0 / 0.04), 0 12px 40px oklch(0 0 0 / 0.45)"
  sidebar-item:
    textColor: "{colors.muted}"
    typography: "{typography.ui}"
    rounded: "{rounded.btn-icon}"
    height: 34px
    padding: "0px 10px"
    activeBackground: "oklch(1 0 0 / 0.08)"
  sidebar-cta:
    backgroundColor: "{colors.brand}"
    textColor: "{colors.on-brand}"
    rounded: 11px
    height: 40px
  tab:
    textColor: "oklch(1 0 0 / 0.55)"
    activeTextColor: "{colors.text}"
    activeBackground: "{colors.canvas}"
    height: 36px
    rounded: "{rounded.lg} {rounded.lg} 0 0"
  workspace:
    backgroundColor: "{colors.canvas}"
    padding: "{spacing.xl}"
    maxWidth: 1680px
  hatch:
    backgroundColor: "{colors.frame}"
    pattern: "repeating-linear-gradient(-45deg, oklch(0.4 0.01 95 / 0.22) 0 1px, transparent 1px 5px)"
    rounded: "{rounded.hatch}"
    padding: "{spacing.hatch-pad}"
  card:
    backgroundColor: "{colors.card}"
    rounded: "{rounded.card}"
    shadow: "inset 0 1px 0 oklch(1 0 0 / 0.05), 0 0 0 1px oklch(0 0 0 / 0.25)"
  bento-tile:
    backgroundColor: "{colors.card}"
    rounded: "{rounded.card}"
    padding: "14px 14px 12px"
    valueTypography: "{typography.stat}"
    labelTypography: "{typography.tile-label}"
  button-primary:
    backgroundColor: "{colors.brand}"
    hoverBackground: "{colors.brand-ink}"
    textColor: "{colors.on-brand}"
    rounded: "{rounded.btn}"
    height: 36px
    padding: "0px 14px"
  button-ghost:
    textColor: "{colors.muted}"
    border: "inset 0 0 0 1px {colors.line}"
    rounded: "{rounded.btn}"
    height: 36px
  icon-button:
    textColor: "{colors.faint}"
    rounded: "{rounded.btn-icon}"
    size: 32px
  pill-up:
    backgroundColor: "{colors.up-soft}"
    textColor: "{colors.up}"
    typography: "{typography.pill}"
    rounded: "{rounded.full}"
    height: 22px
  pill-down:
    backgroundColor: "{colors.down-soft}"
    textColor: "{colors.down}"
    typography: "{typography.pill}"
    rounded: "{rounded.full}"
    height: 22px
  pill-brand:
    backgroundColor: "{colors.brand-soft}"
    textColor: "{colors.brand-ink}"
    rounded: "{rounded.full}"
  data-table:
    headerBackground: "{colors.card}"
    headerTypography: "{typography.kicker}"
    headerTextColor: "{colors.faint}"
    headerHeight: 38px
    rowHeight: 58px
    cellPadding: "0px 14px"
    rowBorder: "oklch(1 0 0 / 0.04)"
    numeric: "tabular-nums, right-aligned (.is-num)"
  logo-well:
    backgroundColor: "oklch(0.96 0.004 95)"
    rounded: "{rounded.full}"
    size: 34px
  empty-state:
    textColor: "{colors.faint}"
    padding: "{spacing.empty} {spacing.xxl}"
    iconSize: 44px
  tv-frame:
    backgroundColor: "{colors.card}"
    rounded: "{rounded.card}"
---

## Overview

OpenStock is a market terminal that feels like a well-made desktop app, not a marketing site. The page is near-black (`{colors.page}`). On it floats one rounded app panel (`{colors.side}`, `{rounded.app}`) holding browser-style tabs and a slightly lighter workspace (`{colors.canvas}`). Content sits in **hatch shells**: a recessed frame (`{colors.frame}`) with a faint 45° hatch, wrapping a raised card (`{colors.card}`) 3px inside. Depth comes from four close steps of the same warm neutral, never from large shadows or borders.

Colour is rationed. Teal (`{colors.brand}`) marks the one primary action on screen, active states and icons. Market direction uses green/red at **identical lightness and chroma** (`{colors.up}` / `{colors.down}`), so a sea of red reads as information, not alarm.

**Key characteristics**
- Dark only. Every surface sits on hue 95 (warm). No pure greys, no pure black.
- One accent hue (176). `brand-ink` is the only teal allowed as text; `brand` is for fills and icons.
- Hatch shell → card nesting for every panel. Bento grid of stat tiles with a 3px gap.
- Numbers are always `tabular-nums`; tables right-align numeric columns.
- Compact density: root font-size 14px, 36px buttons, 58px table rows.
- Small, physical motion: 150ms `--ui-ease` hovers, press scale 0.94–0.97, tab glider 240ms `--tab-ease`.

## Colors

> Source of truth: `app/globals.css` `:root`. Tailwind exposes each as `bg-*`, `text-*`, `border-*` (e.g. `bg-card`, `text-faint`, `text-brand-ink`, `bg-up-soft`).

### Surfaces (darkest → lightest)
- **Page** `{colors.page}` — body and sidebar background.
- **Side** `{colors.side}` — floated app panel and tab chrome.
- **Frame** `{colors.frame}` — hatch shell frame (recessed).
- **Canvas** `{colors.canvas}` — workspace and the active tab.
- **Card** `{colors.card}` — raised cards, bento tiles, popovers, sticky table headers.
- **Hover** `{colors.hover}` — hover fills, secondary buttons.

### Lines
- **Line** `{colors.line}` — default borders, ghost button outline.
- **Line strong** `{colors.line-strong}` — inputs, scrollbar thumb.
- Inside cards prefer white-alpha hairlines (`oklch(1 0 0 / 0.04–0.05)`) over `line`.

### Text
- **Text** `{colors.text}` — primary.
- **Muted** `{colors.muted}` — secondary, sidebar items, tile labels.
- **Faint** `{colors.faint}` — captions, kickers, table headers, empty states.

### Brand
- **Brand** `{colors.brand}` — primary button, sidebar CTA, focus ring, icons.
- **Brand ink** `{colors.brand-ink}` — teal text and hover state of brand fills.
- **Brand soft** `{colors.brand-soft}` — fill behind teal text (`.pill.is-brand`, toggled ghost button).
- **On brand** `{colors.on-brand}` — text on brand fills. Never white.

### Market
- **Up** `{colors.up}` on **Up soft** `{colors.up-soft}`; **Down** `{colors.down}` on **Down soft** `{colors.down-soft}`.
- **Warn** `{colors.warn}` — stale data, delayed quotes, market-closed notes.
- Direction is never colour alone: pair with an arrow icon or sign (+/−).

## Typography

- **Plus Jakarta Sans** (`--font-jakarta`, Tailwind `font-sans`) for everything.
- **IBM Plex Mono** (`--font-plex-mono`, `.mono`) for tickers, keyboard hints (`.kbd`) and code.
- **IBM Plex Sans Arabic** (`--font-arabic`) for RTL locales.
- Root size is **14px**; rem-based Tailwind sizes are relative to that.

| Token | Size | Weight | Tracking | Use |
|---|---|---|---|---|
| `{typography.stat}` | 28px | 700 | -0.04em | Bento values, prices |
| `{typography.page-title}` | 24px | 700 | -0.04em | `.page-title` |
| `{typography.section-title}` | 15px | 700 | -0.02em | `.section-title`, empty-state heading |
| `{typography.body}` | 14px | 400 | 0 | Body copy, line-height 1.45 |
| `{typography.ui}` | 14px | 600–700 | 0 | Buttons, tabs, sidebar |
| `{typography.tile-label}` | 13.5px | 600 | 0 | `.bento-head` |
| `{typography.caption}` | 12.5px | 400 | 0 | `.section-sub`, `.bento-foot` |
| `{typography.pill}` | 12px | 700 | 0 | `.pill` change chips |
| `{typography.kicker}` | 11px | 700 | 0.06em UPPER | `.kicker`, `.side-label`, table `th` |

**Principles**
- Headings h1–h3 get `letter-spacing: -0.02em` and `text-wrap: balance`; paragraphs get `text-wrap: pretty`.
- Bold (700) for titles, values and actions; 600 for navigation; 400 for prose. Nothing lighter.
- Uppercase only for 11px kickers and table headers.
- Any changing number uses `.num` / `tabular-nums` so columns don't jitter on tick.

## Layout

- **Shell**: CSS grid `248px | 1fr`, full `100dvh`, no page scroll. The app panel is inset 10px (top/right/bottom). Under 1024px the sidebar collapses and the panel goes full-bleed with no radius.
- **Workspace**: scrolls on its own; `.workspace-inner` is a 12px-gap column, 16px padding (12px on mobile), max width 1680px.
- **Bento**: 12-column grid, 3px gap; tiles span 3 (span 6 under 1024px).
- **Page head**: title + sub on the left, actions on the right, wraps on narrow screens.

## Elevation & Depth

Depth is nesting, not drop shadows:

1. `page` → floated `app` panel (only real shadow in the system: `0 12px 40px oklch(0 0 0 / 0.45)`).
2. `side` chrome → `canvas` workspace.
3. `frame` hatch shell (recessed, faint 45° hatch) → `card` 3px inside it.
4. Cards get a 1px top inner highlight (`inset 0 1px 0 oklch(1 0 0 / 0.05)`) to read as raised.

Radii are concentric: hatch radius = card radius (14px) + shell padding (3px) = 17px. Keep that rule when nesting anything new.

## Components

Use the existing classes in `app/globals.css` before writing new styles:

| Need | Class / component |
|---|---|
| Panel wrapper | `.hatch` > `.card` (or `components/Panel.tsx`) |
| Panel header | `.section-head` with `.section-title` + `.section-sub` |
| Stat tile | `.bento` > `.bento-tile` with `.bento-head`, `.bento-ico`, `.bento-value`, `.bento-foot` (`components/PulseTile.tsx`) |
| Price change chip | `.pill.is-up` / `.pill.is-down` (`components/ChangePill.tsx`) |
| Price tick flash | `.flash-up` / `.flash-down` (`components/PriceFlash.tsx`) |
| Primary action | `.btn.btn-primary` — one per view |
| Secondary action | `.btn.btn-ghost` (toggle: `.is-on`) |
| Icon action | `.icon-btn` (`.is-danger`, `.is-on`) |
| Quote table | `.data-table`, numeric cells `.is-num` |
| Ticker logo | `.logo-well` (`.is-empty` fallback initials) |
| Empty list | `.empty-state` with `.empty-icon` |
| Chart embed | `.tv-frame` around TradingView widgets |
| Dialogs, menus, selects | shadcn primitives in `components/ui/*` (already mapped onto the tokens) |

## Motion

- Hover/press: 150ms `cubic-bezier(0.2, 0, 0, 1)` (`--ui-ease`) on background and colour.
- Press feedback: `transform: scale(0.94)` icon buttons, `0.96` buttons, `0.97` sidebar rows.
- Tab glider and workspace corner: 180–240ms `cubic-bezier(0.32, 0.72, 0, 1)` (`--tab-ease`).
- Price flash: 900ms soft-fill pulse in up/down soft colours.
- `prefers-reduced-motion` disables all of it globally. Don't bypass that.

## Do / Don't

**Do**
- Use semantic tokens (`bg-card`, `text-faint`, `text-up`) — never raw hex or Tailwind palette colours in new code.
- Wrap every new panel in `.hatch` > `.card`.
- Right-align and tabular-align numbers; show sign and arrow with up/down colour.
- Keep one `btn-primary` per view.

**Don't**
- Don't introduce a light theme, white cards, or new hues. Purple, blue and yellow accents are out.
- Don't put `brand` (fill teal) on text; use `brand-ink`.
- Don't use white text on `brand`; use `on-brand`.
- Don't add borders to separate cards — the 3px hatch gap does that.
- Don't use heavy drop shadows inside the workspace.
- Don't make red louder than green, or vice versa.

## Agent Prompt Guide

> Build this screen for OpenStock. Follow `DESIGN.md` at the repo root. Dark warm workspace only. Wrap each panel in `.hatch` > `.card` with a `.section-head`. Use Tailwind token classes (`bg-card`, `text-muted`, `text-faint`, `text-brand-ink`, `bg-up-soft text-up`, `bg-down-soft text-down`) and the component classes in `app/globals.css`. Plus Jakarta Sans for text, IBM Plex Mono for tickers. Numbers are tabular and right-aligned. One teal primary button per view. Reuse `components/ui/*` for dialogs, menus and selects.
