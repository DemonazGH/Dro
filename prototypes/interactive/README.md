# Interactive demonstration: three drafts

This folder is a draft for discussion. It is not part of the website, no
workflow touches it, and it lives on the branch `interactive-draft` only.

The task: show Dro with an interactive demonstration of the fly's choice,
next to a description of the simulation and of the automation through
GitHub Actions. These are three candidate interactives for that page.

## How to look at it

- `index.html` is the whole page in one file (about 2.5 MB). Download it
  and open it in a browser; it needs no server and asks no other server
  for anything.
- `screenshots/` shows the three drafts on a desktop and on a phone.
- `src/` is the page's source: `page.html`, `styles.css`, `app.js`.

## The three drafts

1. **Replay** (`#replay`). Pick a recorded day and press play. Two runs of
   one simulated second each: what each eye was shown, the LC10a cells of
   each side placed where they look, the activity of the rest of that half
   of the brain, every spike of the two DNa02 steering neurons, and the
   heading of the fly. Between the runs the pictures swap eyes.
2. **Fly's eyes** (`#eyes`). Type two options. The page draws them as the
   rig does and shows what each LC10a cell would report. Pointing at a dot
   shows the patches of the picture that cell looks at.
3. **Pocket card** (`#card`). One question, two pictures, a guess, then the
   recorded steering spikes pull a marker one way or the other. Small
   enough to sit inside another page.

## What is real and what is drawn

- Drafts 1 and 3 replay eight recorded decisions. `export.py` runs each of
  them again with the seed from its log and stops unless the steering
  spikes, the choice and the spike totals equal the log.
- The pictures, the place each LC10a cell looks at, its input rate, the
  activity curves and the time of every steering spike are data from those
  runs.
- The flicker of the dots in draft 1 is drawn at each cell's real input
  rate, not at recorded moments.
- Draft 2 runs no brain. It computes only the rig's part: the picture and
  the contrast rule of `dro/stimulus.py`. The 165,122-neuron run is not
  done in a browser. The page says so, and says that of the 34 measured
  pairs that repeat, 30 go to the picture with more contrast.
- Draft 2 draws text from the glyph bitmaps of the rig's own font library
  (`tables/ink.json`), because a browser draws the same font with thinner
  strokes and the contrast number came out up to 9 Hz off. It covers basic
  Latin letters, digits and punctuation only.

Dro is a simulation of a wiring diagram (MaleCNS v1.0, CC BY 4.0). It is
not alive and it cannot read.

## What was checked

On 2026-12-16, with `check.js` in headless Chromium at 1280 and 390 px:

- no page errors and no horizontal overflow in any of the three drafts;
- draft 2 against the Python rig on 322 texts (every option in
  `questions.json` and in `prompts/`, and awkward and random strings):
  every picture the same pixel for pixel, the mean input rate within
  0.03 Hz.

Not checked: other browsers, a screen reader, and how the page behaves on
a slow phone.

## Rebuilding

From the repository root, with the graph built in `data/compiled`:

```bash
python prototypes/interactive/export.py prototypes/interactive/tables --reference /tmp/reference
python prototypes/interactive/build.py
node prototypes/interactive/check.js /tmp/reference
```

`tables/` holds what `export.py` writes: `runs.json` (the eight runs and
the cells' positions), `lens.json` (each cell's weight over the 32 x 32
patches), `glyphs.json`, `spacing.json` and `ink.json` (the font library's
metrics and bitmaps) and `trunc.json` (the rig's float round trip).

## Open questions

- Which draft becomes the interactive, and where the page will live.
- Draft 2 costs 2.3 MB of tables. On a site they would be loaded only when
  that view opens.
- The descriptions of the simulation and of the automation are not
  written yet.
