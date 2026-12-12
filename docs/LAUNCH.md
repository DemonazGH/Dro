# Sharing Dro with developers

These are drafts for a person to review and publish. Nothing here schedules a post.
Check the links on the deployed site first. Pick one audience and one question
at a time so there is room to answer people who try it.

## LinkedIn

Use the [Fly Gate preview](https://demonazgh.github.io/Dro/cards/fly-gate.png).
Suggested alt text is “Dro’s amber fly logo beside its pull request comment,
‘LGTM. I did not read it.’”

> A simulated fruit fly asked for changes to the pull request that gave it a job.
>
> The job is called Fly Gate. It draws a few lines of added code as one
> picture and removed code as another. Dro sees both pictures, then sees
> them again with the sides swapped.
>
> On the very first pull request, the old lines won 24 steering spikes to 7.
> They also had more visual contrast. That usually predicts the winner.
>
> Dro can’t read code. Its comment is a joke, and by default it has no say
> in whether a pull request merges.
>
> What would you put in front of a reviewer that only sees light and dark?
>
> https://demonazgh.github.io/Dro/fly-gate/

The [first comment](https://github.com/DemonazGH/Dro/pull/1#issuecomment-6839705543)
and [later LGTM](https://github.com/DemonazGH/Dro/pull/2#issuecomment-7494688012)
come from different pull requests.

## DEV article draft

The author should check the numbers against [experiment 7](CALIBRATION_NOTES.md),
add their own debugging experience, and select the disclosure level appropriate
to the final text. See [DEV’s AI guidelines](https://dev.to/guidelines-for-ai-assisted-articles-on-dev)
and [the disclosure options](https://dev.to/devteam/introducing-ai-disclosure-on-dev-tools-for-nuance-clarity-and-better-feeds-34mk).
Suggested tags are `python`, `debugging` and `testing`.

### The missing reset that turned 7,779 spikes into 542,539

When a simulation produces a spectacular plot, how do you tell whether
you’ve found something interesting or written a spectacular bug?

Dro runs a simple neuron model on the wiring diagram of a fruit fly.
Usually the input is two pictures. One day it might be YAML versus JSON.
The output is a count of steering spikes toward each option. The fly
can’t read, so most days you can predict its turn from visual contrast.

That makes for a terrible correctness test. Who knows which file format
a fruit fly should prefer?

The useful test came from a different circuit. A published fly model had
already shown how stimulating sugar-sensing cells could drive a motor neuron
involved in feeding. That gave Dro a small, testable target. Stimulate the
candidate cells on one side, then measure both the motor response and how
much of the network fires.

The first Python implementation differed from the reference in four places.
One involved the value `g`, which tracks incoming synaptic drive. After a
neuron fires, the reference clears that value. The original implementation
let it carry over. A cell could keep responding to drive it had already used.

Here’s the line to look for in [the simulation loop](https://github.com/DemonazGH/Dro/blob/main/dro/sim.py).
`fired` holds the indices of the neurons that just produced a spike.

```python
g[fired] = 0.0
```

Changing four things at once could hide which one mattered. So the test
started with the reference behavior and reversed just one change at a time.
With the same right-side stimulus, seed 1, 100 Hz input and 0.1375 mV per
synapse, a one-second run produced these counts.

| Variant | Total spikes | Neurons that fired |
| --- | ---: | ---: |
| Reset the synaptic drive | 7,779 | 239 |
| Carry it forward | 542,539 | 7,328 |

The missing reset alone multiplied the spike count by nearly 70 in that
test. The number of active neurons grew by a different factor. Keeping
both counts helped distinguish repeated firing from the spread of activity.

That experiment isolated a programming error. Calibration was a separate job.
The current simulator uses 0.10 mV per synapse. Running the current sanity
check will test that setting, so expect different numbers from the historical
experiment above. The feeding check also works better on one side than the
other. It cannot validate how the fly sees.

The debugging trick I’d carry to another project is to find one input with
a known response, hold the seed fixed and vary one implementation detail at
a time. Then keep a second count that can tell you when the mechanism behind
the result has changed.

[What else went wrong](https://demonazgh.github.io/Dro/what-went-wrong/)
includes the day the pictures never got past the eye.

*Drafted with AI from the project’s published code and calibration notes.*

## YouTube Shorts

Create the [captioned video](MEDIA.md) from the YAML versus JSON run.

```sh
python -m pip install "Pillow>=10.1" imageio-ffmpeg
python -m dro.media --run 2026-12-06 --video drafts/press/dro-yaml-or-json.mp4
```

**Title**  YAML or JSON? A simulated fruit fly gets two seconds to decide

**Description**

> Pick a side before Dro does. A simulated fruit fly sees the two words as
> pictures. Each one spends a second on each side. Which one draws more
> steering spikes?
>
> Play the daily challenge through the link on the channel profile.
>
> Data from MaleCNS v1.0 by the FlyEM Project Team at HHMI Janelia, the
> Cambridge Connectomics Group, the MRC Laboratory of Molecular Biology
> and Google Research. Berg et al., Cell (2026), CC BY 4.0.
> Neuron model adapted from Shiu et al., Nature (2024). Dro renders
> the inputs and plots the simulated activity.
>
> https://male-cns.janelia.org/download/ · https://creativecommons.org/licenses/by/4.0/

Set a channel profile link to [the challenge](https://demonazgh.github.io/Dro/)
before using that description. [YouTube’s link guide](https://support.google.com/youtube/answer/13748639?hl=en)
explains why URLs in Shorts descriptions are plain text. The
[recorded run](https://demonazgh.github.io/Dro/decisions/2026-12-06/) and
[contrast comparison](https://demonazgh.github.io/Dro/contrast/) are useful
references for a follow-up discussion.

## Hacker News

Read [Show HN](https://news.ycombinator.com/showhn.html) and the
[community guidelines](https://news.ycombinator.com/newsguidelines.html)
before deciding whether to submit. Try the public challenge in a fresh
browser first. A visitor should be able to make a guess and see the evidence
without signing up. The builder should write the title, submission and
responses personally and be available to discuss the work. Avoid generated
or AI-edited text, automated posting and requests for votes.

## A ten-minute weekly check

Keep a private note with the week ending date and the one change made that
week. Compare complete seven-day windows. Save aggregate counts only.

| Where to look | What to record | What it can tell you |
| --- | --- | --- |
| [Google Search Console](https://support.google.com/webmasters/answer/7576553?hl=en) | Search impressions and clicks by page | Which pages appear in Google and earn visits from search |
| [GitHub Traffic](https://docs.github.com/en/repositories/viewing-activity-and-data-for-your-repository/viewing-traffic-to-a-repository) | Repository visitors and top referring sites | Interest in the code over GitHub’s rolling 14-day window. Save that window separately. |
| Public suggestions | Number of new pair suggestions and number accepted | Whether readers help supply the queue |
| Fly Gate | Number of independent maintainers confirming they kept it enabled for a week | Whether the comment stays welcome after the first laugh |
| Each channel | Native views, subscribers and comments about a result | Which format starts a conversation on that channel |

Repository traffic does not count website sessions. Clones can include CI
jobs. Browser-local scores provide no central count of players or completed
challenges. If a number is unavailable, leave it blank.
