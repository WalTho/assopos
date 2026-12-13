# Caisse Asso — product notes (this app only)

Not related to the developer portfolio PRODUCT.md at the repo root.

## What it is
A point of sale for a volunteer-run association (bar, food stall, event tickets). Flask + SQLite, French UI.
Pages: Caisse, En attente, Cuisine (+ historique), Ventes, Produits, Clients, Rapports, Paramètres, Login.

## Users and scene
- Volunteers at a stall or bar, on a phone or tablet held in one hand, often outdoors in daylight, queue in front of them. Speed and no mistakes matter more than features.
- Kitchen screen (tablet or wall display) read from 1-2 m.
- One or two admins on a desktop for products, reports and settings.

## Mode
Operate. Scanability, big touch targets, clear states.

## Constraints
Zero external requests (fonts and icons self-hosted/inline). Light theme is primary; dark theme stays available (setting). Logic, routes and data model are untouched by the redesign.

## Direction contract (development only)
- THESIS: a till that feels like a book of tickets, not SaaS. Refuses dark-navy sidebar + coral Bootstrap.
- OWN-WORLD: white ticket paper on a soft warm-grey ground, plum ink, marigold yellow (airport-sign yellow) for everything touched or current; perforation lines, punched notches, zigzag tear edge.
- STORY: the volunteer taps tiles, sees the receipt grow, pays in two taps, hands over tokens; the kitchen sees numbered order tickets age from white to yellow to red.
- FIRST VIEWPORT: tiles left (category-tinted, quantity badge), receipt right with a monumental total and one dominant "Encaisser" button; phone: tiles + a bottom "Voir le ticket" bar that opens the receipt as a sheet.
- FORM: ticket stub book (concept-seed assigned airport wayfinding; kept its discipline: monumental numerals, yellow plates with dark type, one message per band).
- FINISH: self-review in thread (no finish-review subagent was spawned: cost); DESIGN.md written.
