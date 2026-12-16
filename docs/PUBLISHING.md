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
either order. A measured pair joins `questions.json` only if the same
option wins at least 16 times and leads by at least five steering spikes
in at least 11 of the 20 trials. Ties count toward the 20 trials. A
large win by the other option never helps the winner pass. The workflow
summary lists the outcomes. A change to the queue refreshes the site
without contacting Telegram.

The first threshold measures repeatability. The second is an editorial
choice. It asks for a majority of trials outside the small margin the
post describes as noise. Averages can hide many narrow wins. Neither
threshold predicts the outcome of an individual daily run. The same
checks apply to `python -m dro.repeat --add-to`, which requires 20 trials.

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
results and applies [both checks](#measure-approved-suggestions). New
screening records include wins, ties and the counts of wins by at least
five spikes for each option (`clear_wins_a` and `clear_wins_b`).
The history also retains the original measurements for the two pairs
deferred on 2026-12-16. Their spike arrays follow seed order from 10 to
200. Deferred pairs stay out of automatic refills.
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

The [OpenAI workflow](../.github/workflows/ideas.yml) can draft new
personality questions even when the queue is full. It has read-only
repository access. It never writes to the bank, chooses a winner or
publishes to Telegram. The automatic refill still works independently.

1. In GitHub Settings → Environments, restrict `dro-ideas` to the
   `main` branch. Store a dedicated project key as the environment
   secret `OPENAI_API_KEY`. Limit it to Responses write access and
   set a small monthly key limit. Only the drafting step uses it.
2. In Actions → **Draft personality questions with OpenAI**, choose
   **Run workflow** on `main`. The default makes one request for up
   to five drafts. Set the repository variable `DRO_OPENAI_IDEAS` to
   `on` for up to ten requests every Monday at 05:23 UTC. Set it to
   `off` to pause the schedule. Manual runs remain available.
3. Read the run summary or download **ideas-for-review** within 14 days.
   The drafts are public. Keep personal information out. Copy approved
   rows as an array of up to five triples into the **batch** field in
   [Add a question](../.github/workflows/add-question.yml). Review for
   humor, clear alternatives and suitability. The same
   [screening rules](#measure-approved-suggestions) apply. To keep ideas
   for later, add reviewed rows to the relevant bank file instead.

The workflow sends only fixed instructions and five distinct local
themes per request to [GPT-5.4 mini](https://developers.openai.com/api/docs/models/gpt-5.4-mini)
via the Responses API. It sets `store` to false, enables no tools and
caps each response at 1,400 tokens. The model supplies scenes and labels.
Dro formats each question from those labels, skips invalid entries, filters
duplicate questions and reversed pairs, and stops on a network or API
error without retrying. Fewer than 50 questions may pass in a week.
API usage consumes credits and may incur costs. Billing and usage limits
belong to the API organization.

To try a single batch locally, set `OPENAI_API_KEY` in the environment
and run `python -m dro.brainstorm --out drafts/ideas.json` with a new
file name. With only `ANTHROPIC_API_KEY` and the optional `anthropic`
package, this command uses Anthropic. A failed OpenAI call never
switches providers. The separate refill option `DRO_AI_IDEAS=on`
uses Anthropic for one batch during an actual refill. Its optional
`DRO_IDEA_MODEL` override applies only to Anthropic ideas.

## What goes out automatically

Keep GitHub Pages configured with **GitHub Actions** as the source.
The [daily job](../.github/workflows/decide.yml) has five scheduled
attempts. It checks the current UTC time on the runner. Before 06:00 UTC
or when today's log already exists, it skips the simulation, deployment
and Telegram jobs. A late start cannot reserve tomorrow's question.
The selected date stays fixed through graph setup and simulation. After
Pages verification, every scheduled Telegram request, including a retry,
must start on that same UTC date from 06:00 onward. If deployment or a
retry delay crosses midnight, check the workflow and the channel before
recovering the original post manually. A manual **Dro decides** run asks a
new question at any hour, even if an earlier run exists that day.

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
   Both formats include a **Try the interactive demo** button linking to
   [the English demo](https://demonazgh.github.io/Dro/interactive/?lang=en).
   The button sits outside the caption and opens eight archived examples.

The simulation and measurement jobs can write repository contents.
The reusable site build has read access, and only its deploy job needs
`pages: write` and `id-token: write`. The publisher has `contents: read`
and `statuses: write`. It uses the workflow's built-in GitHub token.

## Delivery alerts

If Pages or publication fails after the daily commit, the
[alert workflow](../.github/workflows/owner-alert.yml) asks the existing
bot to send the channel owner a private Telegram message. It includes
the decision identifier, the failed stage and links to the run and
recovery instructions. Skipped attempts and successful retries are quiet.

The owner must have started a private conversation with the bot. On each
alert the bot verifies `@dro_flycorp`, looks up its single current owner
(`creator`) and checks that the destination is that user's private chat.
If ownership changes, alerts follow the new owner. The workflow never
stores a personal chat ID, reads private messages or prints API responses.
It cannot create issues and has no fallback to another admin or the channel.

The bot makes one send request on the first attempt of the daily workflow.
A lost response may mean the alert arrived, so rerunning the workflow
does not repeat it. If Telegram is unavailable or the destination cannot
be verified, the failed job remains visible in Actions.

The repository owner can run **Actions → Dro private delivery alert** on
`main` to verify access without sending anything. Tick **send_test** to
request one clearly marked private test. Neither operation runs a new
decision or publishes a channel post.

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
