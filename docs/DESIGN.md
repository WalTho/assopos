# Caisse Asso — design system "Carnet à souches"

## Idea
Warm and friendly without being childish: a book of tickets. White ticket paper, plum ink, marigold yellow. The receipt metaphor shows up as function (cart = receipt with tear-off total) and as a few quiet details (dotted leaders, punched notches, zigzag edge, number plates).

## Colour (restrained + one saturated signal)
| Token | Value | Use |
|---|---|---|
| --ink | #23122f | text, borders of primary actions |
| --ink-2 / --muted | #4a3556 / #655570 | secondary text (>= 5:1 on ground) |
| --ground | #f7f3f1 | page |
| --paper / --paper-2 | #fff / #fbf8f6 | tickets, cards / inset areas |
| --line / --line-2 | #e8dfe3 / #d3c6cd | hairlines / control borders |
| --sun | #ffc22e (hi #ffd05c, lo #eba800, wash #fff2c9, ink #5b3d00) | primary action, current nav, number plates, tokens |
| --ok | #17744a (wash #dcf1e4) | paid, ready, success |
| --bad | #bf2a3b (wash #fbe3e6) | late, cancelled, destructive |
Product category colours (from data) tint tiles at 11% over paper; text always ink; the coloured dot stays so colour is never the only cue. Dark themes: see "Palettes sombres" (plum night was dropped: too saturated, tiring to read).

## Type (self-hosted variable fonts, no CDN)
- Bricolage Grotesque 700/800: titles, totals, ticket numbers, kitchen numerals.
- Figtree 400-800: all UI. Tabular numerals everywhere.
- Red Hat Mono: only inside receipts/recaps (the "printed" voice).
Scale: 1.0 base, labels .92, titles 1.4-1.9, totals 2.3, kitchen number 2.3.

## Shape and depth
Radius 10/14/20; pills for chips. Primary button: yellow, 2px ink border, 2px ink under-edge (pressable). Soft two-layer shadows only. Notches via CSS mask; zigzag via gradients.

## Components
Nav: light rail (232px; 84px icon rail <1100; bottom bar + "Plus" sheet <900). Tiles >= 124px high, quantity badge when in cart. Receipt panel sticky on desktop/tablet-landscape, bottom sheet below 900px. Segmented payment choice (hidden select kept for logic). Stat strip (till tape) instead of metric cards. Kitchen cards = numbered tickets, urgency white/yellow/red, 60px actions. Tables: sticky header, 14px rows, yellow-wash hover. Modals: ticket paper; bottom sheets on phones. Toasts: icon + message, errors stay longer.

## Motion
Quick (80-260ms), ease-out expo: tile press, quantity pop, line-in, sheet rise, toast. Disabled by prefers-reduced-motion.

## Icons
Inline SVG sprite in base.html (stroke 2, round), `ic(name)` helper in common.js. No emoji.

## PDF ticket
80mm roll, Figtree + Red Hat Mono (OFL) embedded from static/fonts/pdf/*.ttf (static instances cut from the variable fonts; falls back to Helvetica/Courier if missing): yellow header band, perforation with notches, number plate, dotted rules, mono amounts, zigzag foot (utils/pdf_ticket.py). Checked rendered at 203/300 dpi with tools/ticket_check.py (long words hard-wrapped, long association name wrapped in footer, greys darkened for thermal printing).

## Known gaps
Minor: PDF qty prefix can orphan on its own line before an unbreakable long word; yellow band is dithered on 1-bit thermal printers. Ventes switches to stacked cards below 1100px (no horizontal scroll); Rapports has self-written SVG charts (--c1..--c6 categorical palette and --chart-bar, all >= 3:1 on paper in both themes; values always also in text; "Voir les données" tables for day and hour charts; months grouping beyond 92 days; local-day/hour grouping server-side).

## Themes (light + two dark palettes)
Three themes: `light`, `ink` (Vert encre, default dark, same family as the portfolio) and `graphite` (Graphite chaud). `<html>` carries `data-theme` (light|ink|graphite) and `data-mode` (light|dark); shared dark rules key on `data-mode="dark"`, palettes on `data-theme`. Order: device choice (localStorage `pos-theme`; legacy `dark` = `ink`) > Paramètres default (auto/clair/ink/graphite) > prefers-color-scheme (dark = Vert encre). Resolved by an inline head script before first paint (no flash) + static/js/theme.js. Nav button cycles Clair -> Vert encre -> Graphite; its icon (sun / moon / half-disc) and label name the CURRENT theme, aria-label says "Thème actuel : X. Passer à Y". Paramètres > Affichage > "Thème par défaut" select: Automatique / Clair / Vert encre / Graphite. `color-scheme: dark` per dark mode so native pickers and scrollbars follow.

### Palettes sombres
| Token | Vert encre | Graphite chaud |
|---|---|---|
| --ground / --paper / --paper-2 | #0a110f / #0f1815 / #141f1b | #1b1a18 / #232220 / #2b2a27 |
| --ink / --ink-2 / --muted | #ece6d8 (bone) / #cdc7b8 / #9aa39b | #ece8e1 / #cdc8bf / #a39e95 |
| --line / --line-2 | #1f2e28 / #3a4f45 (green tinted) | #353330 / #4c4944 |
| --sun (primary action) | brass #c9a45c (hi #d8b66f, lo #a98443, wash #272313, ink #e3c37e) | marigold #ffc233 kept (wash #38321f) |
| --ok / --bad | #7bc99b / #e8938f | #86cba4 / #ec9692 |
| charts --c1..c6 | #62c2c0 #c9a45c #9acb7a #e58b86 #8ab0e0 #a8aea6 | #7cc5c0 #ffc233 #9fcb82 #ea928d #92b4d8 #b0aba1 |
Helper tokens: --on-sun / --on-ok / --on-bad (text on filled actions/badges, dark in dark themes), --shade-rgb (shadow tint, black in dark), --backdrop. Category tiles in dark: `--tc` = tile colour mixed 55% (oklch) with a neutral (--tile-neutral), so the data hues become muted tints; dot + label still carry the category. Receipt notch/zigzag, modals, toasts, drawer, login ticket, kitchen columns, badges all read these tokens (no hard-coded plum left).

Checked with tools/contrast_check.js (scripted WCAG AA text pass over every page, modal, toast, cart drawer and "Plus" sheet) at 375/768/1280 in all 3 themes.
