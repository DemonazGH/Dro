"""Editorial content and shared labels for the public site."""

from __future__ import annotations

import datetime as dt
import html

REPOSITORY = "https://github.com/DemonazGH/Dro"
ADDRESS = "https://demonazgh.github.io/Dro/"
CHANNEL = "https://t.me/dro_flycorp"  # the Telegram channel; no link is shown if this is empty
NEURONS = 165_122
# Measured in experiments 21 and 22 of docs/CALIBRATION_NOTES.md.
PAIRS_MEASURED, PAIRS_REPEATING, PAIRS_FOLLOWING_CONTRAST = 42, 34, 30
NOTES = REPOSITORY + "/blob/main/docs/CALIBRATION_NOTES.md"
# What was wrong, how it was found and what was done about it. Each entry
# must match the calibration notes; the last item names the experiments.
MISTAKES = (
    (
        "The first simulator left out one step",
        "In the published model a neuron's input is cleared when it fires. The first version here did not do "
        "that. The missing reset produced nearly 70 times as many spikes in the controlled test. "
        "Early choices varied with the random seed.",
        "Found by reading the authors' code line by line and repeating their first experiment: sugar-sensing "
        "neurons should make the fly's proboscis motor neuron fire.",
        "The simulator now follows the published code step by step, and that experiment is a test anyone can "
        "run.",
        "Experiments 6 and 7",
    ),
    (
        "One constant was fitted to a different fly",
        "The strength of a synapse in the published model was tuned on another dataset, from a female fly, "
        "in which synapses are counted differently. With that value even the corrected model ran away on "
        "this dataset.",
        "Found with the same sugar experiment: thousands of neurons fired where a few hundred should.",
        "The constant was fitted again here, with the published experiment and before looking at any "
        "decision: 0.10 millivolts per synapse instead of 0.275.",
        "Experiments 8 to 10",
    ),
    (
        "The picture never left the eye",
        "Once the model was correct, a picture shown to the first cells of the eye was lost two cells later. "
        "Nothing reached the steering neurons, and every decision came out undecided. The cells of a fly's eye "
        "work with graded signals and timing that this simple neuron does not have.",
        "Found by following the activity cell type by cell type from the eye inwards.",
        "The rig now does the early vision itself and hands the result to the object-detecting cells. Every "
        "post says so.",
        "Experiments 11 to 15",
    ),
    (
        "The right side wins",
        "When both eyes see something, the right steering neuron usually fires more than the left. The dataset "
        "holds about 20 % more synapses in the right half of the visual system than in the left, and one "
        "neuron on each side silences the steering neuron of the other side.",
        "Found by switching that neuron off in the simulation: the two sides then answer alike.",
        "A correction was tried and thrown out, because it failed its own test. Instead every question is "
        "asked twice with the sides swapped.",
        "Experiments 18 and 19",
    ),
    (
        "A sure thing that was not",
        "“Call” won all 20 preliminary tests. On 15 November 2026 the daily run gave “text”, by "
        "one spike.",
        "A replay on another machine gave the same spikes. Another 20 test seeds all gave “call”.",
        "Nothing was changed. Measured does not mean certain, and the log of that day says both what was "
        "measured and what happened.",
        "Experiment 24",
    ),
)
GATE_EXAMPLE = """name: Fly Gate
on: pull_request
permissions:
  contents: read
  pull-requests: write
jobs:
  fly-gate:
    runs-on: ubuntu-latest
    steps:
      - uses: DemonazGH/Dro@v1"""


def text(value) -> str:
    """Escape anything that goes into the page."""
    return html.escape(str(value), quote=True)


def long_date(day: str) -> str:
    date = dt.date.fromisoformat(day)
    return f"{date.day} {date:%B} {date.year}"


def contrast_score(decisions: list[dict]) -> tuple[int, int]:
    judged = [r for r in decisions if r["by_input"] in ("a", "b") and r["choice"] in ("a", "b")]
    return sum(r["choice"] == r["by_input"] for r in judged), len(judged)


def home(decisions: list[dict]) -> str:
    """Keep long-standing section links usable, with deeper pages behind them."""
    agreed, judged = contrast_score(decisions)
    return f"""
<section id="gate" class="journal lead-story">
  <div class="wrap story-grid">
    <div>
      <p class="eyebrow">Fly Gate · GitHub Action</p>
      <h2 class="section-title">We gave Dro a job in CI.</h2>
      <p>Its first comment asked for changes to the pull request that gave it the job.
      Dro preferred the old lines by 24 steering spikes to 7. The old picture also had more contrast.</p>
      <a class="read-more" href="fly-gate/">See both comments and try Fly Gate →</a>
    </div>
    <a class="gate-note" href="{REPOSITORY}/pull/1#issuecomment-6839705543">
      <span>Pull request #1 · Fly Gate</span>
      <strong>“Changes requested. I did not read it.”</strong>
      <span>Old lines 24 · New lines 7</span>
    </a>
  </div>
</section>
<section class="journal" id="how">
  <div class="wrap">
    <p class="eyebrow">Field notes</p>
    <h2 class="section-title">What can a picture tell us?</h2>
    <div class="reading-grid">
      <div id="trust"><span class="figure">{agreed} of {judged}</span>
        <p>comparable runs followed the contrast prediction. What happened in the others?</p>
        <a href="contrast/">When contrast loses →</a></div>
      <div id="who"><span class="figure">Two trials</span>
        <p>Each picture gets a turn on each side. Follow the signal from the image to a steering neuron.</p>
        <a href="how-it-works/">Who did what →</a></div>
      <div id="mistakes"><span class="figure">70×</span>
        <p>The first simulator left out one step. In one test the missing reset multiplied the spike count by nearly 70.</p>
        <a href="what-went-wrong/">What we got wrong →</a></div>
    </div>
    <p id="portraits" class="small"><a href="portraits/">Portrait through a fly’s eyes</a> · See how Dro responded to a photo of Grace Hopper.</p>
  </div>
</section>"""


def article(kicker: str, heading: str, lead: str, content: str) -> str:
    return f"""
<article class="wrap journal feature">
  <p class="eyebrow">{kicker}</p>
  <h1>{heading}</h1>
  <p class="intro">{lead}</p>
  {content}
  <p class="more-links"><a href="../">Try today’s challenge →</a> <a href="../archive/">Explore the archive</a></p>
</article>"""


def fly_gate() -> str:
    return article(
        "Fly Gate · GitHub Action", "A fruit fly in your pull requests.",
        "The first time we gave Dro a job in CI, it asked for changes to the code that gave it the job.",
        f"""
  <div class="pair">
    <a class="gate-note" href="{REPOSITORY}/pull/1#issuecomment-6839705543">
      <span>Pull request #1 · Adding Fly Gate</span>
      <strong>“Changes requested. I did not read it.”</strong>
      <span>Old lines 24 · New lines 7</span>
    </a>
    <a class="gate-note" href="{REPOSITORY}/pull/2#issuecomment-7494688012">
      <span>Pull request #2 · Search verification</span>
      <strong>“LGTM. I did not read it.”</strong>
      <span>New lines 19 · Old lines 0</span>
    </a>
  </div>
  <h2>What Dro actually sees</h2>
  <p>Fly Gate renders a small sample of the added lines and a sample of the removed lines as two pictures.
    It runs the simulation twice, swapping sides, then adds up the steering spikes. Both of these results
    favoured the higher-contrast image. The simulated fly can’t read code or judge whether it works.</p>
  <h2>Try it on a pull request</h2>
  <p>Save this workflow as <code>.github/workflows/fly-gate.yml</code> in a repository you maintain.
    The comment is for fun. Leave Fly Gate optional and keep your usual review and test checks.</p>
  <pre role="region" aria-label="Non-blocking Fly Gate workflow" tabindex="0"><code>{text(GATE_EXAMPLE)}</code></pre>
  <p>Each cache miss downloads about 1.1 GB of public data. The action needs read access
    to the code and write access to pull requests to update its own comment. For a read-only token, look in
    the run summary. The comment itself is never an approval or a formal request for changes.</p>
  <p><a href="{REPOSITORY}#fly-gate">Installation and release details</a> ·
    <a href="{REPOSITORY}/blob/main/azure-pipelines/fly-gate.yml">Azure Pipelines template</a>
    (tested with a simulated API only).</p>""")


def science() -> str:
    return article(
        "Inside the model", "How Dro makes a decision.",
        f"A public map of a male fruit fly’s nervous system supplies the wiring. A Python simulation models "
        f"{NEURONS:,} traced neurons and about 10.4 million connections. Each question takes two seconds of simulated time.",
        f"""
  <div class="pair">
    <div class="card"><h2>What people supply</h2><p>The question, two options, how they’re drawn,
      how contrast becomes input, how to read a turn and every word of the post.</p></div>
    <div class="card"><h2>What the model supplies</h2><p>The wiring determines where object-detecting
      cells look and which cells influence one another. The simulation produces the steering spikes.</p></div>
  </div>
  <h2>From two pictures to one count per option</h2>
  <ol class="steps">
    <li>Each option becomes a 96 × 96 greyscale image. A word becomes a pattern of light and dark.</li>
    <li>Code calculates local contrast for about 140 object-detecting cells on each side, called LC10a.
      This shortcut bypasses early vision. A picture sent into the model’s eye originally disappeared downstream.</li>
    <li>The simulated network runs for one second, then for another second with the images swapped.
      Swapping reduces the influence of a bias toward the right side.</li>
    <li>For each picture, add up the spikes of the DNa02 steering neuron on its side across both trials.
      More spikes wins. Equal counts are logged as undecided.</li>
  </ol>
  <h2>How much repeats?</h2>
  <p>Of {PAIRS_MEASURED} original test pairs, {PAIRS_REPEATING} produced the same winner at least 16 times in 20 trials
    with different random seeds. For {PAIRS_FOLLOWING_CONTRAST} of those {PAIRS_REPEATING} pairs, the winning picture
    had higher contrast. That is a prediction the code can make before the network runs.</p>
  <p>The daily question comes from a screened queue. Its seed is fixed by the date and the question.
    You can check the input rates, the two trials and the seed in each public log.</p>
  <p><a href="../contrast/">Compare the contrast prediction with actual turns</a> ·
    <a href="../what-went-wrong/">How the model was checked</a></p>
  <h2>Where the model comes from</h2>
  <p>The <a href="https://male-cns.janelia.org/download/">MaleCNS release</a> supplies the anatomy.
    The simulation uses a simple leaky integrate-and-fire neuron model based on Shiu et al. (2024).
    We fitted one parameter on a test of the sugar response. That test reproduced the expected response on the
    right side only. It cannot establish how a living fly would choose between these images.</p>
  <p><a href="{NOTES}">Read every calibration experiment</a> · <a href="{REPOSITORY}#quick-start">Reproduce a run</a></p>""")


def contrast(decisions: list[dict]) -> str:
    agreed, judged = contrast_score(decisions)
    examples = []
    for stem, title, explanation in (
        ("2026-12-12", "Squash or merge commit?", "The stronger input also got more steering spikes."),
        ("2026-12-06", "YAML or JSON?", "YAML had the stronger input. JSON won the turn in this run and in 19 of 20 preliminary tests."),
    ):
        r = next((r for r in decisions if r["stem"] == stem and r["question"] == title), None)
        if r is not None:
            rows = "".join(
                f'<tr><th scope="row">{text(r[s])}</th><td>{text(r["input_"+s])} Hz</td><td>{r["toward_"+s]}</td></tr>'
                for s in ("a", "b"))
            examples.append(f"""
    <h2>{title}</h2>
    <table><caption>Two trials on {long_date(r['date'])}</caption>
      <thead><tr><th scope="col">Picture</th><th scope="col">Mean input</th><th scope="col">Steering spikes</th></tr></thead>
      <tbody>{rows}</tbody></table>
    <p>{explanation} <a href="../decisions/{stem}/">Inspect the run</a></p>""")
    return article(
        "The contrast experiment", "Can contrast predict Dro’s turn?",
        f"In {agreed} of {judged} comparable runs, the picture with stronger visual input won. "
        "That simple rule is a tough opponent when you play.",
        f"""
  <p>Before the simulation begins, the code measures how much light and dark vary across each picture.
    It uses that contrast to set input rates. Predicting the image with the higher mean rate takes no
    knowledge of the steering circuit. The score on the challenge compares your guesses with this rule.</p>
  {''.join(examples)}
  <h2>What a surprise means</h2>
  <p>The mean discards where the contrast falls. Different cells connect to different targets and the input
    spikes vary with the random seed. A disagreement alone cannot tell us which effect mattered.
    It gives us no evidence that the fly understands the words.</p>
  <p>These counts include only runs where both the contrast rule and the simulated circuit picked a side.
    We leave out ties and records without a prediction. Rematches count as separate runs.
    The queue favours repeatable pairs, so this is a description of the archive, not an estimate for arbitrary pictures.</p>
  <p><a href="{NOTES}">Calibration experiments 21 and 22</a> · <a href="{REPOSITORY}/tree/main/runs">All raw logs</a></p>""")


def mistakes() -> str:
    items = "".join(
        f'<li class="card"><h3>{text(title)}</h3><p>{text(what)}</p><p>{text(found)}</p>'
        f'<p>{text(done)}</p><p class="source">{text(source)}</p></li>'
        for title, what, found, done, source in MISTAKES)
    return article(
        "Checking the simulation", "What we got wrong.",
        "A missing line changed the result by nearly two orders of magnitude. The clue came from a sugar response test.",
        f"""
  <h2>The missing reset</h2>
  <p>When a simulated neuron fires, the reference code clears its accumulated input. We initially left that
    step out. We isolated its effect by keeping the same seed, 100 Hz sugar input on the right and a strength
    of 0.1375 mV per synapse. With the reset, the network produced 7,779 spikes. Without it, 542,539.
    That is the source of the 70-fold figure. Today’s model uses 0.10 mV per synapse.</p>
  <p>Our check asks whether stimulating sugar-sensing cells makes a motor neuron called MN9 fire.
    The response on the right helped us calibrate the model. The same test on the left still fails.</p>
  <h2>Five lessons from the lab book</h2>
  <ol class="mistakes">{items}</ol>
  <p><a href="{NOTES}">Check all the numbers in the lab book</a></p>""")


def portraits() -> str:
    return article(
        "Through a fly’s eyes", "Grace Hopper in 32 × 32 points of light.",
        "A portrait becomes a pattern of edges and textures. The simulation has no way to recognise a face.",
        f"""
  <div class="split">
    <figure class="portrait">
      <a href="../portrait.png"><img src="../portrait.png" width="1080" height="1350"
        alt="Pixelated Grace Hopper portrait, maps of cell responses and the spike plot for one second."></a>
      <figcaption>Based on a public-domain photograph of Grace Hopper. Open the poster for a larger view.</figcaption>
    </figure>
    <div><h2>Read the poster</h2>
      <p>The first panel reduces the photograph to 32 × 32 samples. The dots map where the two sides’
      object-detecting cells look. Larger dots indicate stronger local contrast.</p>
      <p>Below them is a record of the neurons that fired when both eyes got the same picture for one simulated second.</p>
      <p>Images can be processed locally. The Telegram portrait feature remains limited to channel administrators.</p>
      <a href="{REPOSITORY}#portrait-through-a-flys-eyes">Make a portrait on your computer</a>
    </div>
  </div>""")


def features(decisions: list[dict]):
    yield "fly-gate/", "Fly Gate · A fruit fly GitHub Action", "Give a simulated fruit fly a non-blocking comment on your pull request. Read two real examples and copy the workflow.", fly_gate()
    yield "how-it-works/", "How the fruit fly simulation works", "Follow a pair of pictures through a Drosophila connectome simulation, from image contrast to the DNa02 steering spikes.", science()
    yield "contrast/", "Can image contrast predict a simulated fly’s choice?", "Compare the contrast rule with recorded steering spikes and see why JSON beat YAML despite a weaker input.", contrast(decisions)
    yield "what-went-wrong/", "How one missing reset changed a fly simulation", "A missing input reset produced almost 70 times as many spikes in a controlled test. See how the error was isolated.", mistakes()
    yield "portraits/", "A portrait through a simulated fly’s eyes", "Explore a map of visual responses to a public-domain portrait of Grace Hopper in Dro’s model of a fruit fly.", portraits()
