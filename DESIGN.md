---
name: GuardTax
description: A statistical yearbook for comparing model deployments and checking published results.
colors:
  paper: "#fcfcfa"
  surface: "#fff"
  tint: "#f0f1ee"
  rule: "#dcdfdd"
  line: "#c5c9c9"
  ink: "#17191d"
  ink-secondary: "#393e46"
  ink-muted: "#5a6069"
  blue: "#264ae5"
  blue-dark: "#1d3dc3"
  blue-wash: "#eaf0ff"
  orange: "#f25322"
  orange-dark: "#bc370b"
  pass: "#306f63"
  refusal: "#d44423"
  block: "#ad6d10"
  wrong: "#7164b7"
  withheld: "#768292"
  track: "#eaece9"
typography:
  display:
    fontFamily: "Schibsted Grotesk, system-ui, sans-serif"
    fontSize: "3.625rem"
    fontWeight: 600
    lineHeight: 1.04
    letterSpacing: "-0.04em"
  headline:
    fontFamily: "Schibsted Grotesk, system-ui, sans-serif"
    fontSize: "2.25rem"
    fontWeight: 600
    lineHeight: 1.12
    letterSpacing: "-0.038em"
  title:
    fontFamily: "Schibsted Grotesk, system-ui, sans-serif"
    fontSize: "1.38rem"
    fontWeight: 600
    lineHeight: 1.12
    letterSpacing: "-0.025em"
  body:
    fontFamily: "Schibsted Grotesk, system-ui, sans-serif"
    fontSize: "1rem"
    fontWeight: 400
    lineHeight: 1.55
  label:
    fontFamily: "Schibsted Grotesk, system-ui, sans-serif"
    fontSize: "0.88rem"
    fontWeight: 550
    lineHeight: 1.55
  action:
    fontFamily: "Schibsted Grotesk, system-ui, sans-serif"
    fontSize: "0.9rem"
    fontWeight: 600
    lineHeight: 1.55
  rate:
    fontFamily: "Schibsted Grotesk, system-ui, sans-serif"
    fontSize: "2.35rem"
    fontWeight: 550
    lineHeight: 1
    letterSpacing: "-0.04em"
  count:
    fontFamily: "Spline Sans Mono, ui-monospace, monospace"
    fontSize: "1.09rem"
    fontWeight: 500
rounded:
  swatch: "2px"
  key: "4px"
  segment: "5px"
  control: "6px"
  track: "8px"
  panel: "12px"
spacing:
  label: "8px"
  cell: "12px"
  group: "16px"
  column: "24px"
  section: "62px"
components:
  paper-link:
    backgroundColor: "{colors.ink}"
    textColor: "{colors.paper}"
    rounded: "{rounded.control}"
    padding: "9px 16px"
    typography: "{typography.action}"
  paper-link-hover:
    backgroundColor: "{colors.blue}"
    textColor: "{colors.surface}"
  secondary:
    backgroundColor: "{colors.surface}"
    textColor: "{colors.ink}"
    rounded: "{rounded.control}"
    padding: "8px 13px"
  text-action:
    textColor: "{colors.ink}"
    typography: "{typography.action}"
  menu-toggle:
    width: "40px"
    textColor: "{colors.ink}"
  navigation:
    backgroundColor: "{colors.paper}"
    textColor: "{colors.ink-secondary}"
    height: "72px"
  search:
    backgroundColor: "{colors.surface}"
    rounded: "{rounded.control}"
    padding: "9px 14px"
  segment:
    textColor: "{colors.ink-secondary}"
    rounded: "{rounded.segment}"
    padding: "8px 14px"
  segment-selected:
    backgroundColor: "{colors.surface}"
    textColor: "{colors.ink}"
  inspector:
    backgroundColor: "{colors.surface}"
    rounded: "{rounded.panel}"
    padding: "{spacing.column}"
  outcome:
    typography: "{typography.count}"
    textColor: "{colors.blue-dark}"
  outcome-b:
    textColor: "{colors.orange-dark}"
    typography: "{typography.count}"
---

# Design System: GuardTax

## Overview

**Creative North Star: "Statistical yearbook"**

GuardTax gives researchers a continuous sheet of near-white paper. Bold questions and fine horizontal rules divide
the report into sections. Dense tables share their margins with the plots so readers can check a number by eye.

The mark borrows its crossing curves from the comparison. Each outcome has two printed counts, one for each
deployment. A reader can follow a single outcome while keeping both runs in view.

**Key Characteristics:**

- Paired readings with explicit A and B labels
- Fine rules between rows and generous space between sections
- Direct controls beside the evidence they change

## Colors

Two bright inks carry the comparison. Small, separately labelled swatches explain the outcome breakdown.

### Primary

**Cobalt** identifies A, the mark, keyboard focus and the active navigation line. Deep cobalt carries links and A's
readings. A pale blue wash joins an expanded table row to its details.

### Secondary

**Vermilion** traces B. Deep vermilion carries B's key and readings. The darker shade keeps white lettering legible.

### Tertiary

Stacked bars use pine for passed, red for refused, ochre for blocked, violet for wrong and slate for withheld.
Keep the legend with its bars.

### Neutral

Paper fills the viewport. White distinguishes fields, selected segments and the inspector. A grey tint picks out
headers and hovered rows. Use the darker line around fields and the lighter rule between rows. Ink carries headings,
secondary ink carries explanations and muted ink carries providers and captions.

**The Pair Rule.** Keep A cobalt and B vermilion across pickers, paths and counts, whichever run scores higher.

## Typography

Schibsted Grotesk sets the question, section heads, controls and prose. Spline Sans Mono sets paired counts, template
identifiers, matrix values and code. Both families load locally.

### Hierarchy

- **Display** balances the question over short lines. Headline and title step down through sections and subsections.
- **Body** uses open leading. Section introductions generally stop at 74ch.
- **Label** sits above a field. **Action** distinguishes links and buttons from adjacent explanations.
- **Rate** uses tabular figures in the display family. **Count** keeps digits aligned in the narrower mono columns.

**The Reading Rule.** Align numeric columns on the right and keep a measure beside its unit.

## Layout

Center the report within 1320px. Outer margins follow `clamp(20px, 5vw, 88px)`, then 3.5vw at 1220px, 4vw at
1024px and `max(16px, 5vw)` at 740px. Align the sticky masthead with the content. Use 62px of vertical padding
for regular sections, dropping to 40px at 1024px. Keep filters closer to their tables than to the preceding text.

The comparison uses a flexible middle column between deployment labels and counts. At 740px and below, keep the
two runs side by side and turn the flow downward. Each outcome now heads a column with A and B on separate lines.
The matrix inspector moves below its table at 1100px. The deployment table progressively moves detail into
expandable rows and exposes a separate sort control. At 1100px and below, deployment filters use 10px of left
padding and 28px on the right. Framing and sort selects retain their intrinsic widths in the tablet row.

## Elevation & Depth

Sections sit flat on paper. Rules, tint and a blue wash show grouping. A small shadow lifts the selected segment
inside its grey track. The open mobile menu casts a shadow along its lower edge.

## Shapes

Keep plots open and tables square. Small rounded corners distinguish swatches, letter keys and controls. The
inspector and figure viewer have the broadest corners. Use the four crossing strokes of the SVG mark at masthead scale.

## Components

### Navigation and actions

The current section carries a cobalt underline (2px) on desktop. At 1024px the masthead shrinks to 64px and
a menu button reveals the links. The active link retains its darker color and heavier weight. The paper link uses
solid ink and turns cobalt on hover. Compact secondary actions have a thin outline. Copy and download actions pair
text with an inline SVG. Keyboard focus uses a cobalt outline (3px) with an equal offset.

### Fields and framing

White search fields and selects have a 42px minimum height and a darker border on hover. A deployment picker puts a
native select over its name and chevron. Show focus around the full picker. A pressed framing segment gains a white
surface and heavier text. Framing choices fill the width on phones.

### Comparison

Divide each deployment band in proportion to response counts. Align its endpoints with the outcome labels.
Crossings convey the shape of the bands. They do not establish matches between individual responses.
Selecting a row underlines its label, mutes other counts and fades unrelated paths to 9% opacity over 240ms.
Reduced motion applies the change immediately.

### Results and inspector

A tinted header holds the sort buttons. The active arrow points in the sort direction. Expand a row in place and
keep the row and its detail on the same wash. The template inspector uses a white surface, a single fine rule
and 24px of padding, reduced to 18px on phones.

## Do's and Don'ts

### Do

- **Do** keep model names, providers and pass rates together when the layout changes.
- **Do** preserve keyboard focus on both native controls and the visible labels of deployment pickers.
- **Do** keep the exact counts available when a path is too thin to compare visually.

### Don't

- **Don't** use a deployment's color to imply success or failure.
- **Don't** hide the paired counts behind hover or rely on color alone to identify a run.
- **Don't** draw a band for an outcome with zero responses.
