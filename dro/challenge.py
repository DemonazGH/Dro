"""The same spoiler-free daily challenge on the front page and in the archive.

The answer, run log and post stay readable without JavaScript. The browser
adds predictions, a local score and sharing without sending guesses anywhere.
"""

from __future__ import annotations

import datetime as dt

from .logs import SHOWS
from .pages import NEURONS, text as _escape


def _name(option: str) -> str:
    # Keep the actual picture (including the case it was drawn in) unchanged.
    return _escape({"json": "JSON", "yaml": "YAML"}.get(option, option))


def _tile(run: dict, side: str, base: str) -> str:
    stem, name = _escape(run["stem"]), _name(run[side])
    priority = ' fetchpriority="high"' if side == "a" else ""
    return f"""
        <div class="stimulus">
          <span class="letter" aria-hidden="true">{side.upper()}</span>
          <img width="96" height="96" src="{_escape(base)}stimuli/{stem}-{side}.png" alt=""{priority}>
          <span class="option-label">{name}</span>
          <button type="button" class="pick" data-pick="{side}" aria-controls="outcome" hidden>Pick {name}</button>
        </div>"""


def spikes(run: dict) -> str:
    """Keep the label and number together, even when the second option wins."""
    most = max(run["toward_a"], run["toward_b"], 1)
    rows = []
    for side in ("a", "b"):
        count = int(run[f"toward_{side}"])
        rows.append(
            f'<div><dt>{_name(run[side])}</dt><dd>'
            f'<span class="bar" style="--share: {count / most:.3f}" aria-hidden="true"></span>'
            f'{count} {"spike" if count == 1 else "spikes"}</dd></div>'
        )
    return '<dl class="spikes">' + "".join(rows) + "</dl>"


def contrast_note(run: dict) -> str:
    baseline = run.get("by_input")
    if baseline == "tie":
        return "The contrast rule predicted a tie."
    if baseline not in ("a", "b"):
        return "This early run has no recorded contrast prediction."
    favourite = f"“{_name(run[baseline])}”"
    if run["choice"] == "undecided":
        return f"Contrast favoured {favourite}. The steering counts were equal."
    agreement = "matched" if baseline == run["choice"] else "didn’t match"
    return f"Contrast alone predicted {favourite}. It {agreement} Dro’s turn."


def _evidence(run: dict, base: str, repo: str) -> str:
    graph, quote = "", ""
    if run.get("picture"):
        name, width, height = run["picture"]
        src = _escape(f"{base}runs/{name}")
        graph = f"""
        <figure class="picture">
          <img src="{src}" width="{int(width)}" height="{int(height)}" loading="lazy"
            alt="Activity across both trials, with the left and right steering neurons at the top.">
          <figcaption>Each dot marks a spike. The pictures switched sides for the second trial.
            <a href="{src}">Open the full plot</a></figcaption>
        </figure>"""
    # A missing disclosure must never make a post appear without its footer.
    if run.get("post") and run.get("footer"):
        paragraphs = "".join(
            f'<p class="shows">{_escape(p)}</p>' if p.startswith(SHOWS) else f"<p>{_escape(p)}</p>"
            for p in run["post"]
        )
        footer = "".join(f"<li>{_escape(line)}</li>" for line in run["footer"])
        quote = f'<blockquote class="post">{paragraphs}<ul>{footer}</ul></blockquote>'
    inputs = ""
    if run.get("input_a") is not None and run.get("input_b") is not None:
        inputs = (
            f'<p class="small">Average input from the contrast calculation '
            f'· {_name(run["a"])} {_escape(run["input_a"])} Hz '
            f'· {_name(run["b"])} {_escape(run["input_b"])} Hz</p>'
        )
    measured = (
        f'<p class="small">{_escape(run["repeatability"])}</p>' if run.get("repeatability") else ""
    )
    log = ""
    if repo:
        log = f'<a href="{_escape(repo)}/blob/main/runs/{_escape(run["stem"])}.json">Read the run log</a>'
    if not any((graph, quote, inputs, log, measured)):
        return ""
    provenance = ("Both pictures match the pixel hashes in the log." if run.get("picture_hashes")
                  else "Pictures reconstructed from the labels. This early log contains no pixel hashes.")
    return f"""
      <details class="evidence">
        <summary>Inside this run</summary>
        <p class="small">{provenance}</p>
        {inputs}
        <div class="split">{graph}{quote}</div>
        {measured}
        {log}
      </details>"""


def challenge(
    decision: dict,
    *,
    base: str = "",
    url: str,
    next_url: str = "",
    upcoming: str | None = "",
    channel: str = "",
    repository: str = "",
    today: bool = False,
    related_url: str = "",
    latest_date: str | None = None,
) -> str:
    """Render a recorded decision. The stable URL also identifies the run for sharing."""
    run = decision
    date = dt.date.fromisoformat(run["date"])
    number = int(run.get("run", 1))
    when = f"{date.day} {date:%B %Y}" + (f" · Run {number}" if number > 1 else "")
    title = "Daily challenge" if today else "Archive challenge"
    if run["choice"] == "undecided":
        verdict = "Dro was <strong>undecided</strong>. Ties don’t count toward your score."
    else:
        verdict = f'Dro turned towards <strong>{_name(run[run["choice"]])}</strong>.'
    next_up = f'<p>Next in the queue: “{_escape(upcoming)}”</p>' if upcoming else ""
    rematch = f'<a href="{_escape(related_url)}">Compare rematches</a>' if related_url else ""
    more = f'<a class="play-next" href="{_escape(next_url)}">Try another question →</a>' if next_url else ""
    follow = f'<a href="{_escape(channel)}">Follow on Telegram</a>' if channel else ""
    suggest = (
        f'<a href="{_escape(repository)}/issues/new?template=suggest-question.yml">Suggest a question</a>'
        if repository else ""
    )
    return f"""
<section id="today" class="decision" aria-labelledby="today-title"
    data-run="{_escape(run['stem'])}" data-answer="{_escape(run['choice'])}"
    data-daily="{date if today else ''}" data-latest="{_escape(latest_date or (date if today else ''))}"
    data-contrast="{_escape(run.get('by_input') or '')}" data-url="{_escape(url)}">
  <div class="wrap">
    <div class="decision-grid">
      <div class="prompt">
        <p class="eyebrow">{title} · <time datetime="{date}">{when}</time></p>
        <h1 id="today-title" class="question">{_escape(run['question'])}</h1>
        <p class="lede">Can you predict which picture a simulated fruit fly turned toward?</p>
        <p class="hint">Dro has {NEURONS:,} simulated neurons and can’t read. The picture with more contrast usually wins.</p>
      </div>
      <div class="options" role="group" aria-labelledby="today-title">
        {_tile(run, "a", base)}
        {_tile(run, "b", base)}
      </div>
    </div>
    <details id="outcome" class="outcome">
      <summary>Reveal the result</summary>
      <div data-nosnippet>
        <div class="result-grid">
          <div>
            <p class="prediction" role="status"></p>
            <p class="verdict">{verdict}</p>
            <p class="small">{contrast_note(run)}</p>
          </div>
          {spikes(run)}
        </div>
        {_evidence(run, base, repository)}
      </div>
    </details>
    <div class="scoreline" hidden>
      <p class="score" aria-live="polite"></p>
      <details class="score-info">
        <summary>How scoring works</summary>
        <p>Each run counts once. Your win streak counts consecutive correct guesses, including archive rounds.
          Ties and skipped questions don’t affect it. Contrast plays when a prediction is available.</p>
        <p>Your daily streak counts consecutive release dates when you guessed the latest question.
          Ties count as playing. Archive guesses and reveals don’t add days.</p>
        <p id="storage-note">Scores stay in this browser. No sign-in or tracking.</p>
      </details>
    </div>
    <div class="challenge-links">
      {more}
      <button type="button" data-share="invite" hidden>Challenge a friend</button>
      <button type="button" data-share="score" hidden>Copy my score</button>
      <a class="permalink" href="{_escape(url)}">Permanent link</a>
      {rematch}
    </div>
    <p class="share-status" role="status"></p>
    <textarea class="share-text" rows="3" readonly aria-label="Select and copy this message" hidden></textarea>
    <div class="up-next">{next_up}{follow}{suggest}</div>
  </div>
</section>"""
