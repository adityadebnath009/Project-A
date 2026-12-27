---
name: 'PR Intelligence — Modern Terminal'
description: 'Modern Terminal design system for PR Intelligence: near-black charcoal surfaces, pale lime accent, 1px hairline borders, and Bricolage Grotesque + Geist + JetBrains Mono typography.'
title: 'PR Intelligence — Modern Terminal'
version: 2.0.0
generated: true
colors:
  primary: '#dafa9c'
  on-primary: '#0f0f0f'
  primary-hover: '#c8ec84'
  secondary: '#605e62'
  accent: '#4ade80'
  neutral: '#f2f3f5'
  surface: '#17181a'
  on-surface: '#f2f3f5'
  on-surface-variant: '#90949c'
  surface-dim: '#0f0f0f'
  surface-container: '#1f2023'
  background: '#0f0f0f'
  text-primary: '#f2f3f5'
  text-secondary: '#90949c'
  text-muted: '#90949c'
  border: '#2f3033'
  outline: '#2f3033'
  border-subtle: '#1f2023'
  error: '#f87171'
  success: '#4ade80'
typography:
  display-lg:
    fontFamily: 'Bricolage Grotesque'
    fontSize: 76px
    fontWeight: 500
    lineHeight: 0.98
  display-lg-mobile:
    fontFamily: 'Bricolage Grotesque'
    fontSize: 48px
    fontWeight: 500
    lineHeight: 1.05
  headline-lg:
    fontFamily: 'Bricolage Grotesque'
    fontSize: 48px
    fontWeight: 500
    lineHeight: 1.05
  headline-md:
    fontFamily: 'Bricolage Grotesque'
    fontSize: 28px
    fontWeight: 500
    lineHeight: 1.2
  headline-sm:
    fontFamily: 'Bricolage Grotesque'
    fontSize: 24px
    fontWeight: 500
    lineHeight: 1.25
  title-lg:
    fontFamily: 'JetBrains Mono'
    fontSize: 16px
    fontWeight: 500
    lineHeight: 1.4
  body-md:
    fontFamily: 'Geist'
    fontSize: 16px
    fontWeight: 400
    lineHeight: 1.6
  body-sm:
    fontFamily: 'Geist'
    fontSize: 14px
    fontWeight: 400
    lineHeight: 1.6
  label-sm:
    fontFamily: 'JetBrains Mono'
    fontSize: 12px
    fontWeight: 400
    lineHeight: 1.5
rounded:
  sm: 2px
  DEFAULT: 4px
  md: 6px
  lg: 8px
  xl: 12px
  full: 9999px
spacing:
  unit: 8px
  xs: 4px
  sm: 8px
  md: 16px
  lg: 24px
  xl: 32px
motion:
  fast:
    duration: 150ms
    timingFunction: ease-out
  standard:
    duration: 250ms
    timingFunction: ease-in-out
---

# Design System Specification

## Overview
Modern Terminal dark-mode visual system for **PR Intelligence**. Hierarchy is built from alternating near-black charcoal bands (`#0f0f0f` and `#17181a`), crisp `1px` hairline borders (`rgba(242, 243, 245, 0.14)` / `#2f3033`), and a restrained pale lime accent (`#dafa9c`) paired with classic macOS terminal window controls.

## Colors
- **Primary**: `#dafa9c`
- **Primary Hover**: `#c8ec84`
- **On-Primary**: `#0f0f0f`
- **Secondary**: `#605e62`
- **Neutral Ink**: `#f2f3f5`
- **Accent / Verified**: `#4ade80`

### Color Palette
| Role | Token | Hex | Usage |
| :--- | :--- | :--- | :--- |
| Primary Brand | `colors.primary` | `#dafa9c` | Main CTA buttons, `$` prompt symbol, active tab underline, selected row left bar, blinking cursor |
| On-Primary | `colors.on-primary` | `#0f0f0f` | High-contrast text inside `#dafa9c` primary buttons |
| Primary Hover | `colors.primary-hover` | `#c8ec84` | Hover states for primary interactive elements |
| Secondary | `colors.secondary` | `#605e62` | Auxiliary badges, muted tags |
| Neutral Ink | `colors.neutral` | `#f2f3f5` | Primary headlines, readable copy, active navigation |
| Accent / Verified | `colors.accent` | `#4ade80` | Verified badges, `✓ completed`, `+` diff lines |
| Surface (Panel) | `colors.surface` | `#17181a` | Terminal window cards, agent trace cards, finding list, detail pane |
| Surface Dim (Ground) | `colors.surface-dim` | `#0f0f0f` | Page background, fixed header, footer, inner diff background |
| Surface Container | `colors.surface-container` | `#1f2023` | Terminal frame titlebars, selected finding rows, active filter pills |
| Page Background | `colors.background` | `#0f0f0f` | Main viewport canvas background |
| Primary Text | `colors.text-primary` | `#f2f3f5` | Headlines, primary readable content |
| Secondary Text | `colors.text-secondary` | `#90949c` | Subtitles, metadata, inactive nav links, line numbers |
| Muted Text | `colors.text-muted` | `#90949c` | Disclaimers, placeholders, helper labels |
| Border | `colors.border` | `#2f3033` | Hairline borders (`rgba(242, 243, 245, 0.14)` over `#0f0f0f`) |
| Outline | `colors.outline` | `#2f3033` | Input outlines and card dividers |
| Border Subtle | `colors.border-subtle` | `#1f2023` | Internal row dividers |
| Error / Drop | `colors.error` | `#f87171` | `DROP` gates, `-` diff deletions, critical alerts |
| Success | `colors.success` | `#4ade80` | `PASS [verified]`, `status: complete` |

### Severity Colors
| Meaning | Hex | Usage |
| :--- | :--- | :--- |
| **Verified / Pass / Addition** | `#4ade80` | `✓ completed`, `PASS [verified]`, `status: complete`, `+` diff lines |
| **High Severity** | `#fb923c` | `[high]` badges, filter pills, inline SQL injection finding border |
| **Medium Severity** | `#fbbf24` | `[med]` / `medium` badges and filter pills |
| **Low Severity** | `#60a5fa` | `[low]` / `low` badges and filter pills |
| **Critical / Drop / Deletion** | `#f87171` | `DROP [...]` gates, `-` diff removals, deleted line tint (`#f87171` at 15% opacity) |

### macOS Terminal Window Control Dots
| Dot | Hex | Spec |
| :--- | :--- | :--- |
| **Close (Red)** | `#ff5f57` | `10px × 10px` circle (`rounded-full`) |
| **Minimize (Yellow)** | `#febc2e` | `10px × 10px` circle (`rounded-full`) |
| **Maximize (Green)** | `#28c840` | `10px × 10px` circle (`rounded-full`) |
| **Spacing** | `gap-[7px]` | `7px` horizontal gap between dots, `12px` (`gap-3`) before title text |

## Typography
- **Display / Headline Font**: `Bricolage Grotesque` (`letter-spacing: -0.04em`)
- **Body Font**: `Geist`
- **Mono / UI Label Font**: `JetBrains Mono` (`font-variant-numeric: tabular-nums`)
- **Base Size**: `16px`

| Level | Font Family | Size | Weight | Line Height | Usage |
| :--- | :--- | :--- | :--- | :--- | :--- |
| Display | Bricolage Grotesque | `76px` (`48px` mobile) | `500` | `0.98` | Hero landing headline |
| Headline Lg | Bricolage Grotesque | `48px` | `500` | `1.05` | Band section headings |
| Headline Md | Bricolage Grotesque | `28px` | `500` | `1.2` | Workspace PR title |
| Headline Sm | Bricolage Grotesque | `24px` | `500` | `1.25` | Finding detail title |
| Input H1 | Bricolage Grotesque | `44px` | `500` | `1.08` | Review input heading |
| CTA H2 | Bricolage Grotesque | `56px` | `500` | `1.05` | Closing CTA heading |
| Title | JetBrains Mono | `16px` | `500` | `1.4` | Terminal brand mark, card titles |
| Body | Geist | `16px` | `400` | `1.6` | Main paragraph text, recommendations |
| Body Sm | Geist | `14px` | `400` | `1.6` | Secondary descriptions, technical notes |
| Label / Mono | JetBrains Mono | `12px–13px` | `400` | `1.5` | Terminal diffs, pills, timestamps, nav |

## Layout & Spacing
- **Base Grid**: `8px`
- **Desktop Container**: `max-w-7xl` (`1280px`) with `px-6 lg:px-20` gutters
- **Focused Input Container**: `max-w-[720px]` centered

## Elevation & Depth
- **Flat Surface (`shadow-none`)**: No drop shadows anywhere. Depth is communicated solely via alternating `#0f0f0f` and `#17181a` bands and `1px` hairline borders.

## Shapes
- **Terminal Windows & Cards**: `rounded-md` (`6px`) or `rounded-xl` (`12px` on input screen)
- **Buttons, Pills & Nodes**: `rounded` (`4px`)
- **macOS Window Dots**: `rounded-full` (`10px × 10px` circles, `7px` gap, `#ff5f57`, `#febc2e`, `#28c840`)

## Motion & Micro-interaction
- **Fast (`150ms ease-out`)**: Button hover states, `active:scale-95` press feedback, nav link color transitions.
- **Standard (`250ms ease-in-out`)**: Panel/tab transitions.
- **Cursor Blink (`1.2s` step)**: `#dafa9c` block cursor on brand mark and bottom CTA typewriter prompt (`opacity: 1` → `0.25`).

## Voice & Content Strategy
- **Clarity First**: Concise, terminal-native labels (`$ pr-review`, `status: complete`, `PASS [verified]`).
- **Evidence-Grounded**: Always pair findings with verbatim diff lines and line numbers.
- **Honest Scope**: Read-only automated review summary and findings — never claim merge approvals, CI checks, or guideline compliance until implemented.

## Do's and Don'ts
- **Do**: Use `1px` hairline borders, flat surfaces, and `#dafa9c` sparingly for primary actions and active indicators.
- **Don't**: Add drop shadows, gradient backgrounds, violet/purple accents, or legacy slate-blue surfaces.

## Component Guidelines
- **Buttons**: Primary buttons use `bg-primary text-on-primary rounded font-label font-medium px-5 py-2.5` (hover `#c8ec84`). Secondary buttons use `bg-transparent text-text-primary border border-border rounded font-label px-5 py-2.5`.
- **Terminal Cards**: Surface containers use `bg-surface border border-border rounded-md overflow-hidden` with a `1px` bottom-bordered titlebar (`#1f2023`) containing the three macOS control dots.
- **Inputs**: Form fields use `bg-surface-dim border border-border focus:border-primary text-text-primary font-label rounded-lg px-4`.

## Page Layout Specifications

### A. Modern Terminal Landing Page
Alternating full-bleed bands separated by `1px` horizontal hairlines (`max-w-7xl` inner container):
1. **Hero Band (`#0f0f0f`, `py-20 lg:py-28`)** — 12-col grid (`5` cols left copy + `7` cols right terminal with macOS 3-dot titlebar, `$ pr-review`, line-numbered diff, `[high]` finding box, agent trace bar).
2. **Live Workspace Preview Band (`#17181a`, `py-20 lg:py-24`)** — full-width terminal frame (`pallets/flask#5660 — consolidated report`), 12-col split (`5` cols severity summary + clickable findings | `7` cols verbatim code evidence + recommendation + verification footer).
3. **Architecture Band (`#0f0f0f`, `py-20 lg:py-24`)** — horizontal protocol flow card (`Orchestrator` → `[A2A]` → `Code Review Agent (:8001)` & `Security Agent (:8002)` → `[MCP]` → `MCP Server (:8003)` → `GitHub API`) + 4-col feature strip below.
4. **Safety & Verifier Band (`#17181a`, `py-20 lg:py-24`)** — 12-col split (`6`/`6`): numbered `01–04` list left | `verifier — RawFinding gates` 3-dot terminal card right.
5. **Bottom CTA Band (`#0f0f0f`, `py-24 lg:py-28`)** — `max-w-4xl`, `56px` `$ ready to review a pull request?` with blinking `#dafa9c` block cursor + `Review a PR` button.

### B. Review Workspace Input (Modern Terminal)
Centered `max-w-[720px]` (`pt-32 pb-20`):
1. `44px` `Bricolage Grotesque` H1 + `18px` `Geist` subline.
2. Input Terminal Card (`#17181a`, 3-dot titlebar `pr-review — bash`): `$ pr-review` prompt, URL input + `Run review` button.
3. Example PR chips (`pallets/flask#5660`, `fastapi/fastapi#12000`, `encode/httpx#3100`).
4. 3-column hairline-divided note strip (`Read-only GitHub MCP`, `Concurrent A2A agents`, `Verified evidence`).
5. In-Progress Preview Terminal Card (`#17181a`, 3-dot titlebar `orchestrator — trace`): 3 step rows (`✓` green, `●` lime, `○` muted).

### C. Review Workspace Results (Modern Terminal)
`max-w-[1280px]` (`px-6 lg:px-20 pt-24 pb-12 space-y-6`):
1. PR Command & Header Panel (`#17181a`, 3-dot titlebar with `$ pr-review <url>`, `status: complete` badge, `export.json`; `28px` PR title + mono metadata strip).
2. Agent Execution Trace Strip (`grid-cols-1 md:grid-cols-2 gap-6`): `code-review-agent` and `security-agent` cards.
3. Tab & Filter Bar: `[1] findings`, `[2] markdown`, `[3] json` | `all`, `crit`, `high`, `med`, `low`, `info`.
4. Split Findings Pane (`12`-col grid): `5` cols scrollable list (`#1f2023` + `#dafa9c` left bar on active) | `7` cols detail pane with title, verification badges, file/line path, `#0f0f0f` verbatim diff evidence box, and recommendation.
