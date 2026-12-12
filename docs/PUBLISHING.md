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
