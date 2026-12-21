# Homework 3: Factory Scale Challenge

One storybook page for each child on a list. We stop the work partway, and a second Job finishes it
without drawing any picture twice.

> **LOCAL setup, and a short run.** We really drew **6 of the 200 orders**, on one NVIDIA GB10 (DGX
> Spark) with a simulated Nebius. Counts are real; the Job IDs come from the simulator, not from Nebius. **The minutes and the cost for 200 orders
> are estimates**, calculated from the 6. The calculation is below.

## What was asked

The [homework](https://github.com/DataTalksClub/production-ai-agents-for-media-generation/blob/main/cohorts/2026/homework/03-batch-media-generation-at-scale/homework.md):
draw one picture per order for 200 orders, stop a Job partway, and prove that its replacement does not
repeat finished pictures. Then a judge reviews the pictures, and `summary.json` records the run.

## What we did

[code/homework.ipynb](homeworks/03-batch-media-generation-at-scale/code/homework.ipynb) has every step with its output:

1. Wrote and checked all 200 orders ([data/orders.csv](homeworks/03-batch-media-generation-at-scale/data/orders.csv)). The names and gifts are the
   course's. Each picture shows one gift, the first on the child's list.
2. Set the limits before the start: $5, 90 minutes, at least 70% approved by the judge.
3. Started a Job with 6 orders and cancelled it after 2 pictures.
4. Started a second Job with only the 4 missing orders.
5. Compared the lists and the file fingerprints (SHA-256) from before and after.
6. Judged the 6 pictures, then calculated the time and cost of 200.

## Why

- **Only 6 pictures.** We share this GPU with other services, so we use it for a few minutes. Six are
  enough to test the interruption and to measure the speed.
- **Interruptible (Spot) Jobs** cost less, but the cloud can stop them at any time. So each finished
  picture is saved at once, and the second Job gets only the missing orders.
- **One Job at a time,** because there is one GPU.
- **Fingerprints** show that the finished files did not change. The worker's own log shows which
  pictures it drew.

## Results

| Question | Our result | Real or estimate |
|---|---|---|
| Q1. Minutes | 61.7 | Estimate for 200 orders |
| Q2. Jobs at the same time | 1 | Real |
| Q3. Cost in USD | $1.54 | Estimate for 200 orders |
| Q4. Pictures drawn again | 0 | Real |

The short run itself took 8.2 minutes and would cost $0.26 at cloud prices. The judge approved
1 of 6. The full record is in [summary.json](homeworks/03-batch-media-generation-at-scale/summary.json).

This was our second attempt. The first drew its 6 pictures, then stopped at the judge, because our local
model server accepts only one system message. We fixed that line and repeated the whole run from the
start. The numbers here are from the second attempt only.

### Our pictures

![The six storybook pages](homeworks/03-batch-media-generation-at-scale/assets/our-pictures.webp)

Lucas's train, Noah's robot kit, Sofia's paints and Mika's microscope match the orders, and so does Emma's
telescope. Aino asked for a plush reindeer and got one, but a big live reindeer stands beside it.

**Only 1 of 6 was approved (17%), far below our 70% limit.** Our brief forbids letters and logos. The
model often paints a small false signature in a corner, or labels on boxes and books, and the judge
rejected five pictures for that. The judge is not perfect either: the approved picture, Emma's, has a few
letter-like marks in the grass that it missed.

We did not loosen the rule to get a better number. In a real batch we would stop here, change the
prompt, and test again on a few pictures before paying for 200. Our estimate for 200 therefore covers one
drawing and one review per order, **not** the redraws that this pass rate would need.

## How we calculated the 200 orders

The plan is 8 Jobs of 25 orders, one after another. One Job is interrupted.

**Step 1. Measure.** The start is the course's measured time, which our simulator waits. The rest comes
from the second Job here, and from the course's own H100 run
([course-h100.json](homeworks/03-batch-media-generation-at-scale/assets/course-h100.json)).

| Seconds | Our GB10 | Course H100 |
|---|---|---|
| Start of the machine | 157.7 | 157.7 |
| Load the model | 33.5 | 89.9 |
| First picture, which is slow | 7.5 | 6.0 |
| Each other picture | 4.30 | 0.78 |

**Step 2. One Job.** The start, the load and the slow first picture happen once per Job, not once per
picture: `start + load + first + 24 x other`.

**Step 3. All Jobs.** Eight Jobs, plus one more start, load and first picture for the interruption.

**Step 4. Reviews.** Measured time and cost per review, times 200.

**Step 5. Cost.** GPU hours x $2.07 (the course's H100 Spot price), plus the reviews.

| For 200 orders | Our GB10 | Course H100 |
|---|---|---|
| GPU minutes | 43.6 | 40.5 |
| GPU cost | $1.50 | $1.40 |
| Reviews | 18.1 min, $0.03 | not calculated |
| **Total** | **61.7 min, $1.54** | |

**Is the formula right?** We used it to predict the second Job: 212 s. The measured time was 216 s.
That Job also supplied the timings, so this checks that no part is missing, not that all 200 would go
as well. Six pictures are a small sample.

## How it differs from Nebius

| Part | Course | Here |
|---|---|---|
| Orders drawn | 200 | 6 real, the rest calculated |
| GPU | H100 | One NVIDIA GB10, shared with other services |
| Jobs | Nebius Serverless AI, Spot | Containers on this machine, started by a simulator (`localcloud`) |
| Interruption | We cancel a cloud Job | We cancel a container |
| Storage | Nebius Object Storage | A local server with the same S3 interface |
| Judge | Gemma on Token Factory | Qwen3.8-27B on a local server, priced at the lesson's Gemma rates. Its instructions go in one system message |
| Price | Billed by Nebius | Not billed: local seconds x the course's price |

An H100 draws faster, but most of the time goes to the starts, so the totals are close. Changed lines in
the course's code are marked `LOCAL:`.

## Sources

- [Homework 3](https://github.com/DataTalksClub/production-ai-agents-for-media-generation/blob/main/cohorts/2026/homework/03-batch-media-generation-at-scale/homework.md)
- [Lesson 3.1](https://github.com/DataTalksClub/production-ai-agents-for-media-generation/blob/main/03-batch-media-generation-at-scale/01-batch-jobs.md): groups of orders as Jobs
- [Lesson 3.2](https://github.com/DataTalksClub/production-ai-agents-for-media-generation/blob/main/03-batch-media-generation-at-scale/02-spot-and-interruption.md): interrupt and resume
- [Lesson 3.3](https://github.com/DataTalksClub/production-ai-agents-for-media-generation/blob/main/03-batch-media-generation-at-scale/03-optimizing-cost.md): the judge and the costs
- [Lesson 3.4](https://github.com/DataTalksClub/production-ai-agents-for-media-generation/blob/main/03-batch-media-generation-at-scale/04-run-limits.md): limits
- [The course's order list](https://github.com/DataTalksClub/production-ai-agents-for-media-generation/blob/main/examples/mediafactory/data/kids.csv)
- [The course's H100 timings](https://github.com/DataTalksClub/production-ai-agents-for-media-generation/blob/main/01-consistent-media-generation-on-serverless-gpus/assets/example_runs/h100.json)
