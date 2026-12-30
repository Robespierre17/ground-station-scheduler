![Compare upcoming passes across networks](examples/schedule.png)

Live demo: https://robespierre17.github.io/ground-station-scheduler/

Neutral marketplace demo for any satellite operator. Pick a catalog craft or a custom orbit, compare upcoming AWS Ground Station and KSAT passes, and open a demo booking. Passes come from skyfield against station coordinates. AWS prices are published on-demand rates. KSAT prices are illustrative. Not a real booking service.

The Helios Imaging week, 18-24 Jan 2027, stays in the planner: recommended **$123,201** against booked **$128,239**. `gss plan timeline.json` still prices any gsda 1.1.0 file.

## Run it

Python 3.11+.

```bash
uv sync --group dev
uv run gss summary
uv run gss plan --html examples/helios-schedule.html
uv run pytest
```
