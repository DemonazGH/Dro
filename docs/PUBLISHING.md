# Questions, Pages and Telegram

## Propose a question

Use the [question form](https://github.com/DemonazGH/Dro/issues/new?template=suggest-question.yml).
Write a short question and two distinct labels in English. Dro is shown
pictures of those labels. Anyone can read the issue, so leave out private
details and links.

A maintainer reviews suggestions for clarity, suitability and duplicates.
Opening or commenting on an issue never runs the simulator, changes the
queue or grants access to a workflow.

## Measure approved suggestions

In **Actions → Add a question → Run workflow**, select `main`. Fill in
the question and both labels. To measure several pairs, leave those three
fields blank and paste a JSON array into **batch** instead. For example,

```json
[["Merge or rebase?", "merge", "rebase"], ["Retry or abort?", "retry", "abort"]]
```

Each batch accepts one to five triples. Keep questions to 120 characters
and labels to 24 characters. Use plain text. The workflow loads the graph
once and tests each new pair with 20 seeds. It skips duplicate pairs in
either order. A measured pair joins `questions.json` only if one option
wins at least 16 times. The workflow summary lists the outcomes. A change
to the queue refreshes the site without contacting Telegram.

## Automatic refills

The [refill workflow](../.github/workflows/refill.yml) has a daily check
at 02:41 UTC. Count unplayed pairs by comparing the queue with the logs.
Below 30, plan a batch immediately. Otherwise wait at least seven days
from the last screening. At 38 or more, skip the feeds, simulation and
commit. These are targets. Schedules can slip and some pairs fail.

The starting bank contains 547 evergreen questions across 13 themes
and 80 topical questions. Each line in a category is a reviewed triple
of question, first picture and second picture. Add more lines in
[people](../prompts/people.json), [culture](../prompts/culture.json),
[life at FlyCorp](../prompts/flylife.json) or [topical
questions](../prompts/spotlight.json). Keep the wording playful,
specific and suitable for all ages. Both choices should be plausible.
Keep the question under 106 characters and each answer to three words
and 18 characters or fewer. Tests check format and duplicates.

The planner prefers less represented themes and alternates which label
is shorter when possible. This helps vary the two pictures without
choosing a seed or rewriting an outcome. It checks both orders of the
labels against the queue, past runs and [screening history](../prompts/screened.json).
It includes about 25% extra candidates to allow for rejections, capped
at 24 pairs per refill. Every qualifying pair stays in the queue, so
the reserve can occasionally exceed 38.

Up to six workers each handle a group of up to four pairs. Each pair
uses the original 20 decisions with seeds 10 through 200 in steps of
10. The workflow retains raw results as artifacts for 14 days. The final
job checks the plan against the latest bank, validates the twenty
results and records the totals for both accepted and rejected pairs.
One label must win at least 16 times. Ties still use a trial.
The daily result is computed separately with its original date and
question seed. The regular job still chooses a rematch if the queue
ever runs dry.

Use **Actions → Refill personality questions → Run workflow** on
`main` to see a preview. Leave **preview** ticked for a plan without
measurements, API calls to an AI service or writes. Untick it to
screen a batch. A manual run bypasses the week between batches and
respects the upper target. An accepted batch refreshes Pages. Refills
never send messages or ask an extra daily question.

For a local preview using only the standard library, run
`python -m dro.refill --offline`. Leave out `--offline` to include topics.

### Topical questions

At most one topical candidate every seven days can come from tags on
the Guardian's [World](https://www.theguardian.com/world/rss) and
[International](https://www.theguardian.com/international/rss) feeds.
The planner only counts a [small list of categories](../dro/topics.py)
in the first 30 entries per feed dated within the previous 48 hours.
This is a sample from one publisher. It cannot measure global popularity.
Only broad themes such as sport, music or space select a question.
Headlines, story text, people, links and arbitrary tags stay out of the
question, the AI prompt, the site and Telegram.

For example, sport might suggest “Your team wins in the last second.
Hug a stranger or call home?” A qualifying topical question follows the
already announced next question. A pending topical question prevents
another from being added. Stale, unreadable or irrelevant feeds leave
the slot available for an evergreen question. To disable topic selection,
set the repository variable `DRO_TOPICS` to `off` or tick **offline** on
a manual run.

### Optional AI drafts

The automatic queue uses the reviewed files without a paid API. For
additional ideas, set the Actions variable `DRO_AI_IDEAS` to `on` and
configure the optional Anthropic key. An actual refill then requests up to
five original dilemmas with a separate read-only job. API charges may
apply. The same `ANTHROPIC_API_KEY` also enables optional wording of the
daily post. Set `DRO_IDEA_MODEL` to override the default for ideas only.

Review the **ideas-for-review** artifact, remove anything unsuitable,
and paste a chosen batch into **Add a question**. The language model has
no queue access and receives only fixed instructions and theme names.
Drafts are public workflow artifacts in this public repository. Keep
private material out. The same utility is available locally with the
optional `anthropic` package and
`python -m dro.brainstorm --out drafts/ideas.json`.

## What goes out automatically

Keep GitHub Pages configured with **GitHub Actions** as the source.
The [daily job](../.github/workflows/decide.yml) still has five scheduled
attempts. A scheduled attempt that finds today's log exits before the
simulation, deployment and Telegram jobs. A manual **Dro decides** run
asks a new question, even if an earlier run exists that day.

1. Commit the new log, activity plot and post together. Multiple runs on
   the same date keep their own suffixes, for example `2026-11-12-4`.
2. Call [Site](../.github/workflows/site.yml) to build the latest `main`
   and deploy it to the `github-pages` environment. A direct site change
   on `main` or a manual **Site** deployment also builds the pages. Those
   standalone builds never announce a decision.
3. After successful deployment, [the publisher](../.github/workflows/publish.yml)
   uses the new run's exact identifier. If either `TELEGRAM_BOT_TOKEN` or
   `TELEGRAM_CHAT_ID` is missing, it does nothing. Otherwise it checks for
   a previous delivery, then waits for HTTP 200 on the final decision URL
   and a matching `dro-run` meta tag. This also catches stale responses
   during a Pages rollout.
4. Send one message with the permanent link and complete disclosure.
   The activity plot accompanies posts that fit the photo caption limit.
   Longer posts use one text message so a second failed call cannot leave
   the channel with an unexplained photo. Editor notes stay out of Telegram.

The simulation and measurement jobs can write repository contents.
The reusable site build has read access, and only its deploy job needs
`pages: write` and `id-token: write`. The publisher has `contents: read`
and `statuses: write`. It uses the workflow's built-in GitHub token.

## Recover a missing post

1. Check the original log and post in `runs/`. Use the filename without
   the extension as the run identifier. If the deployment failed, run
   **Site** manually on `main` first and check the exact decision page.
2. Check the Telegram channel for that decision. Telegram may have
   accepted a message even if its response or the runner was lost.
   If the post is present, leave it alone.
3. If the post is missing, use **Actions → Send the latest post again →
   Run workflow** on `main`. Enter the identifier in **stem**, or leave it
   blank for the latest post. Tick the confirmation that you checked the
   channel. This workflow never asks another question.

GitHub serializes publishing jobs. Each records a
[`dro/telegram/<stem>` commit status](https://docs.github.com/en/rest/commits/statuses)
on the commit that introduced the run log. A success skips all later
attempts, including manual retries. A pending or failed attempt requires
the manual check above. Older posts may predate these receipts. Keep the
full history checkout in the publisher to find the original commit.

Temporary Telegram errors still have up to four attempts with bounded
waits. Receipts protect against repeated workflow sends, but a lost
network response can leave the outcome of an individual call uncertain.
The local `python -m dro.publish` command checks the public page and
disclosure, but runs outside the serialized workflow and by default
does not check GitHub statuses. Use Actions for recovery.

## Channel introduction

The manual **Dro channel introduction** workflow runs on `main` only.
Use **check** to verify the configured destination is @dro_flycorp and
inspect bot permissions. **description** adds the site link only when the
original bio is intact. **publish** sends the introduction from
`dro/channel.py` and verifies the pin. It skips an identical pinned post.

If publication stops after a send, inspect the channel and the message
link in the job log. Pin that existing message in Telegram. Sending the
introduction again could create a duplicate. The workflow never runs on
a schedule or as part of the daily delivery.
