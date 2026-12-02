# AtomLine: design notes

## Brief
Single-page marketing site for AtomLine, a hackathon startup: AI agents that take a plastic pipe
manufacturer from customer order to stable production. Audience: plant owners, process
engineers, hackathon judges. Job: look like a credible early-stage industrial AI company and
send people to the live demo. Stack fixed by the brief: Next.js App Router + TS + Tailwind +
Framer Motion, static export, all copy in `content/site.ts`.

## Direction change (user, mid-build)
The site is not pipe-oriented. AtomLine is a general materials-to-production AI company; pipe
extrusion is only the worked example (live line, passport, first market). Structure and rhythm
follow arda.ai: full-bleed blue hero with a generative field, off-white body, numbered columns
split by vertical rules, one dark block, blue footer. No text or branding copied.

## Concept card (current)
```
Idea:        Atoms in, lines out: scattered inputs become ordered production.
Metaphor:    The company name. A field of atoms drifts left to right and locks into lines.
Signature:   Hero AtomField (canvas, Framer frame loop) + seven-station pulse chain.
             Showpiece: live line, camera catches a wall defect, you approve the fix.
Emotion:     Calm control. Measured, technical, not hype.
Motion verb: Flow left to right, then lock into line.
Screenshot:  Blue hero, atoms resolving into lines above the station chain, "Order in. Product out."
```

## Original concept card (superseded)
```
Idea:        The order flows through the plant like melt through a line, one station at a time.
Metaphor:    An extrusion line: one horizontal pipe, stations along it, readouts in mono.
Signature:   Hero station chain: a pulse fills the pipe station by station, each chip printing its readout.
             Showpiece: the live line, a camera catches a wall defect and you approve the fix.
Emotion:     Calm control room. Nothing shouts; everything is measured.
Motion verb: Flow left to right, at line speed. Things enter from the left, fill, then settle.
Screenshot:  "Order in. Pipe out." over the chain with the pulse at "Trial, Trial passed".
```

## System
- Palette: ground #F6F5F1, ink #141414, muted #5C5B56 (AA on ground), line #D8D6CE,
  pipe #E7E5DE, accent water blue #1F6FEB. Blue is only for flow (pulse, filled pipe, primary
  button fill, focus ring). Never blue text on ground (4.2:1), white on blue is 4.6:1.
- Type: Geist (display + body), Geist Mono (labels, numbers, readouts). Display tracking
  -0.055em at hero size, -0.04em at h2. Body 17px / 1.55.
- Grid: 12 columns, max 1320px, 20px/40px page padding. Text columns never span 12.
- Shape: 8px radius on chips/cards, 1px rules everywhere, no shadows, no gradients.
- Motion: one ease `[0.22, 1, 0.36, 1]`. Line speed constant (linear) for pipe flow.
  Hover verb: arrows and underlines travel left to right.
- Rhythm: light sections, one ink section (the live line) as the control-room screen.

## Sections (layout family)
1. Hero: giant two-line display left, subhead + buttons right-bottom, chain full width below.
2. Problem: wide heading, three columns split by rules, figure on top. Source footnote.
3. How it works: step list left, sticky Material Passport right that fills as steps scroll by.
4. Live line: full-bleed ink panel, SVG line, alert card slot reserved (no CLS).
5. Proof: full-width table from `content/evals.json`; empty means "Results updating".
6. Open models: one large statement, stack as a ruled list.
7. Responsible AI: sticky heading left, principles right.
8. Team: four-up text grid, no photos.
9. Footer: display-size "Talk to us" mailto.

## Reduced motion
CSS animations off globally; JS loops stop. Hero chain shows the full chain filled with all
readouts listed; live line is still, defect and alert visible, Approve still works.

## Decisions vs the awwwards defaults
- No loader, no WebGL, no smooth scroll: a product landing page that must deploy fast.
- Framer Motion instead of GSAP: named by the brief.
- Hero headline animates with CSS (not JS) so LCP text paints before hydration.
