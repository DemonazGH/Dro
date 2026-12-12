# Dro images and video

The site build creates the sharing images and the two option tiles for each
decision. It reads the logs and uses Pillow. It does not download the graph,
simulate another decision or post anywhere.

```sh
python -m pip install "Pillow>=10.1"
python -m dro.site --out _site
```

| Output inside the site | Purpose |
| --- | --- |
| `cards/home.png` | Evergreen 1200 × 630 site preview |
| `cards/fly-gate.png` | 1200 × 630 Fly Gate preview |
| `cards/github.png` | 1280 × 640 repository social preview |
| `cards/2026-12-06.png` | An example 1200 × 630 challenge preview without the result |
| `stimuli/2026-12-06-a.png`, `stimuli/2026-12-06-b.png` | Example 96 × 96 inputs, before measuring contrast |

Use the whole run stem, including any suffix for another run on the same day.
The images use the existing fly mark. Typesetting uses DejaVu, common system
fonts or Pillow's embedded fallback. The simulation and the site share the
same option renderer. These pictures are reconstructions from the labels and
the current renderer. The original logs contain no pixel hashes.

The repository preview is a separate image in GitHub settings. When the
artwork changes, use the new `cards/github.png` there. Generated PNGs and
videos can stay out of version control.

## A 20-second vertical clip

This optional command creates a silent 1080 × 1920 H.264 video at 24 fps and
a matching SubRip caption file. It leaves the original logs and plots alone.

```sh
python -m pip install "Pillow>=10.1" imageio-ffmpeg
python -m dro.media --run 2026-12-06 --video drafts/press/dro-yaml-or-json.mp4
```

Use the clip with the link to the
[recorded decision](https://demonazgh.github.io/Dro/decisions/2026-12-06/).
Add the data credits from the log when sharing. Video metadata carries the
same attribution, but an upload service may strip it.

Each scene lasts four seconds. Viewers see the question, contrast-derived
input rates, both arrangements, the steering totals and the original spike
plot. The growing bars compare totals. Their animation does not reproduce
spike timing. The plot is the record of when neurons fired.

For another example, supply its run stem and a new filename. The run must
have two one-second trials, a recorded contrast comparison and an activity
plot. Choose an output name you are happy to replace along with its companion
`.srt` file. No video encoder is required on the daily runner.
