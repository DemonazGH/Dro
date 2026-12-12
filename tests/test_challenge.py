"""Contract between the static decision and the progressively enhanced controls."""

import html

from dro.challenge import challenge


URL = "https://example.com/Dro/decisions/2026-11-12-2/"
LOG = {
    "stem": "2026-11-12-2",
    "run": 2,
    "date": "2026-11-12",
    "question": "YAML or JSON?",
    "a": "yaml",
    "b": "json",
    "choice": "b",
    "toward_a": 1,
    "toward_b": 14,
    "by_input": "a",
    "input_a": 51.7,
    "input_b": 40.4,
    "picture": ("2026-11-12-2.png", 1200, 744),
    "post": ["The office has spoken."],
    "footer": ["Decided by the fly: JSON", "Done by the rig: pictures and contrast."],
}


def test_static_page_can_be_played_without_scripts_and_keeps_results_collapsed():
    page = challenge(LOG, base="../../", url=URL)
    prompt, answer = page.split('<details id="outcome" class="outcome">')
    assert "YAML or JSON?" in prompt
    assert "The office has spoken." not in prompt and "spikes" not in prompt
    assert "Reveal the result" in answer and "The office has spoken." in answer
    assert all(line in answer for line in LOG["footer"])
    assert "data-run=\"2026-11-12-2\"" in prompt
    assert 'src="../../stimuli/2026-11-12-2-a.png"' in prompt
    assert 'src="../../stimuli/2026-11-12-2-b.png"' in prompt
    assert 'src="../../runs/2026-11-12-2.png"' in answer
    assert prompt.count('hidden>Pick ') == 2
    assert "<script" not in page
    assert f'data-url="{URL}"' in prompt and f'href="{URL}"' in answer


def test_winner_second_counts_are_labelled_and_independent_of_contrast():
    page = challenge(LOG, url=URL)
    assert "Dro turned towards <strong>JSON</strong>" in page
    assert "<dt>YAML</dt>" in page and "<dt>JSON</dt>" in page
    assert page.index("YAML</dt>") < page.index("1 spike</dd>") < page.index("JSON</dt>") < page.index("14 spikes</dd>")
    assert "Contrast alone predicted “YAML”" in page
    assert "YAML 51.7 Hz" in page and "JSON 40.4 Hz" in page


def test_archive_tie_with_missing_baseline_post_or_graph():
    run = dict(LOG, choice="undecided", toward_a=0, toward_b=0, by_input=None,
               input_a=None, input_b=None, picture=None, footer=[])
    page = challenge(run, url=URL, latest_date="2026-12-12")
    assert 'data-answer="undecided"' in page and 'data-contrast=""' in page
    assert 'data-daily="" data-latest="2026-12-12"' in page
    assert page.count("0 spikes") == 2 and "no recorded contrast prediction" in page
    assert "The office has spoken." not in page and "full plot" not in page
    assert "Hz" not in page and "None" not in page


def test_daily_round_handles_equal_contrast_and_links_to_another_question():
    page = challenge(
        dict(LOG, by_input="tie"),
        url=URL, next_url="../2026-11-11/", related_url="../../archive/#group",
        today=True, upcoming="Do <more>?", channel="https://t.me/dro",
        repository="https://example.com/repo",
    )
    assert 'data-daily="2026-11-12" data-latest="2026-11-12"' in page
    assert "contrast rule predicted a tie" in page
    assert 'href="../2026-11-11/"' in page and 'href="../../archive/#group"' in page
    assert 'href="https://t.me/dro"' in page and "issues/new?template=suggest-question.yml" in page
    assert "Do &lt;more&gt;?" in page


def test_no_trusted_markup_from_questions_labels_or_logs():
    payload = '"><script>alert(1)</script>'
    page = challenge(
        dict(LOG, question=payload, a=payload, b=payload, post=[payload], footer=[payload]),
        url=URL + payload, next_url=payload, channel=payload,
    )
    assert "<script" not in page and html.escape(payload) in page
