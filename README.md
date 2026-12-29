# nrp-gpu-dashboard

Shows which GPUs on the National Research Platform (NRP Nautilus) are free to use right now, with the CPU cores and memory free on the same nodes: [checkavailgpus.web.app](https://checkavailgpus.web.app) (the old address, nrp-gpus.web.app, forwards there). It is linked from [sriramdashboards.web.app](https://sriramdashboards.web.app).

## Using the page

Each card is one GPU type, with how many are free, the most on one node, and the CPU cores and RAM free on those nodes. The two filters narrow the cards by GPU memory and by how many GPUs you need together on one node. Select a card for its details: every node that has it, and a ready-to-copy Kubernetes job that requests it.

## What counts as available

The list comes from the public node list behind the [NRP resources page](https://nrp.ai/viz/resources/). A GPU is counted when all of these are true:

- the GPU is free
- the node has no blocking taint (`NoSchedule` or `NoExecute`)
- the node has no `nautilus.io/reservation` taint
- the node is online and accepts new work
- the node has at least 1 CPU core and 2 GiB of memory free, because a pod cannot start without them

Nearly every NRP GPU node also has a `PreferNoSchedule` marker. It keeps CPU-only work away and never blocks a GPU pod, so it is ignored, as it is on NRP's own page. The page footer says how many idle GPUs were left out and why.

Some GPUs must be requested by their own resource name, for example `nvidia.com/a40`. The page shows the name for those; all others use `nvidia.com/gpu`. The names come from the [NRP GPU guide](https://nrp.ai/documentation/userdocs/running/gpu-pods/).

## How it updates

The page shows a live list that refreshes every 10 seconds while it is on screen (it pauses in hidden tabs). The Auto-refresh box next to the time can change that to 30 seconds, 1 minute or off; the choice is kept in that browser. The list comes from a small Cloudflare Worker, `nrp-gpus-live` (source in [`gpu_worker/` of krameshuno/bsu-enrollment-dashboard](https://github.com/krameshuno/bsu-enrollment-dashboard/tree/main/gpu_worker), deployed by that repository's `chat_worker.yml`, which holds the Cloudflare secrets). NRP's node list can't be read from other websites, so the Worker reads it and applies the same rules as `nrp.py`; keep the two in step. It caches each answer for 10 seconds at Cloudflare, so NRP is asked at most about once every 10 seconds per location however many people are looking, and it stores nothing in KV. Each page refresh is one Worker request; the free plan allows 100,000 a day for the whole account, about 11 pages left open all day.

A backup copy of the list (`data.json`) is still published, once a day, along with the page itself. The page falls back to it if the Worker is down, and the health monitor checks both.

1. cron-job.org starts the workflow [`nrp_gpus.yml` in krameshuno.github.io](https://github.com/krameshuno/krameshuno.github.io/blob/master/.github/workflows/nrp_gpus.yml) once a day at 7:23 AM ET, and GitHub's own schedule runs it again at 19:23 UTC as a backup. A change to the page goes live at the next run, or sooner if the workflow is started by hand.
2. The workflow checks out this repository and runs `update.py`, which reads the node list and publishes the page and `data.json` to Firebase Hosting.
3. An open page looks for new data every 20 seconds and shows how old the list is and when the next update is due.

The workflow lives there because that repository already holds the `FIREBASE_SERVICE_ACCOUNT` secret. If NRP does not answer, the last list stays up with its age, and the page shows a warning after 15 minutes.

## Files

- `nrp.py`: reads the node list and decides what is available
- `hosting.py`: publishes to Firebase Hosting
- `update.py`: one update, start to finish
- `site/index.html`: the page
- `tests/`: run `python -m pytest tests`

To try it on your computer:

```bash
pip install -r requirements.txt
python update.py --local
python -m http.server -d site
```
