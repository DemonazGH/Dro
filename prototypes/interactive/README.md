# Dro · an interactive day with a simulated fly

Try the [published demo](https://demonazgh.github.io/Dro/interactive/) or open [index.html](index.html) directly in a modern browser for offline use. The page starts in Russian. Use the language switch or append `?lang=en` for English. The lettering on each stimulus stays exactly as shown in the original experiment. External links to source files, past editions and Telegram only open on request.

The Pages build (`python -m dro.site`) writes the demo to `interactive/` with the same code and tables as the offline file. Its separate script is downloaded only on the demo page. After editing the source or tables, rebuild the standalone file and include it in the change.

## A walkthrough

- **[Guess](index.html#card)**. Choose a picture or press A or B. The marker follows the cumulative steering counts by picture. The card order is fixed, starting with cat and dog. Each answer counts once. Undecided outcomes are shown separately. Scores last until the page closes, reloads or the game is reset.
- **[Replay](index.html#replay)**. Open the dark strip or use the action after a guess. Watch, pause, reset or scrub the two one-second trials. During playback the angle illustrates the steering balance of the current trial. The final table replaces that view and adds each image’s counts across both sides. Closing the panel or leaving the page pauses playback.
- **[Fly’s eyes](index.html#eyes)**. Type two basic Latin strings. Inspect the same input cell in both images by pointer or with the slider. Switching eyes changes the cell map. The two displayed means each include both eyes. The words are rendered and compared on this device. No brain simulation runs in the browser.
- **[A day with Dro](index.html#day)**. Follow the selected question through the queue, simulation, website and Telegram post. The excerpts come from the corresponding public edition in `runs/`. The walkthrough shows the publication process. Clicking a step never dispatches a workflow or sends a message.

![Guess the turn](screenshots/3-pocket-card-desktop.png)

## What is measured

The eight examples are historical decisions. The queue’s 20-run screening and the daily two-trial decision are separate. The screening rules can evolve without changing the historical sample. In the initial experiment, 34 of 42 pairs had the same winner at least 16 times in 20 runs. The more contrasting picture won for 30 of those 34.

[export.py](export.py) runs each example from its original seed and checks the graph, settings, per-trial counts, inputs and outcome against its log. The daily logs store totals. The spike times and 20 ms activity bins come from the reconstructed simulations. The shimmer is illustrative, generated from the cell input rate. The drawing of the fly shows the direction of the signal, not a biomechanical heading measurement.

The eye preview uses the rig’s bitmap font, original patch weights and two rounds of rounding. It uses the logged mean for an exact match to an archived pair. Both raw eye means and the final rounded values are tested separately from this lookup. Blank, unsupported or oversized input does not produce a verdict.

The MaleCNS v1.0 wiring dataset is licensed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) by the FlyEM Project Team at HHMI Janelia, Cambridge Connectomics Group, MRC Laboratory of Molecular Biology and Google Research. See [data, credits and licences](../../README.md#data-credits-and-licences) for the connectome and neuron model.

## Rebuild and check

From the repository root, rebuild the standalone HTML from the versioned tables, illustrations, recorded posts and source files with Python 3.10+.

```sh
python prototypes/interactive/build.py
```

With Playwright and Chromium available to Node, run the interaction checks.

```sh
node prototypes/interactive/check.js
```

To regenerate the tables and Python references, install the project dependencies and prepare the graph in `data/compiled` as described in the main README. Keep the temporary reference directory out of version control.

```sh
python prototypes/interactive/export.py prototypes/interactive/tables --reference /tmp/dro-reference
python prototypes/interactive/build.py
node prototypes/interactive/check.js /tmp/dro-reference
```

The check accepts `PLAYWRIGHT_EXECUTABLE_PATH` to select an installed Chromium browser and `NODE_PATH` to find Playwright. The reference set includes the queue, all four prompt catalogs, boundary cases and reproducible random strings. It contains 1,520 distinct strings in this version. Tests compare all pixels, both unrounded eye means within 1e-8 Hz and every displayed tenth of a hertz.
