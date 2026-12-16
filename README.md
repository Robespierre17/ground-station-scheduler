![Helios week, across networks](examples/schedule.png)

Live demo: https://robespierre17.github.io/ground-station-scheduler/

Helios Imaging, 18-24 Jan 2027. `gss plan timeline.json` prices any gsda 1.1.0 file. This demo is the vendored week; [fixtures/helios-two-day.json](fixtures/helios-two-day.json) is a shorter one. Not a booking service.

Recommended **$123,201** against booked **$128,239**. Of the **$5,038** gap, **$861** is the network decision (one invoice, maintenance trim), **$475** is deferred downlink, **$3,702** is operator cadence. At full duty the win is the conflict fix and the de-dup. At 60% duty the saving is **$34,772**, 13 minutes more latency. Expected payload 3,915.26 GB against 3,920.73 GB. With hindsight (the AWS carrier-lock failure), recommended delivers 3,894 GB, booked 3,920 GB. Conflict 8 minutes to 0. On time 99%: 1 missed, 16 pending at week end against 15 booked. Latency 5.6 h against 5.5 h.

## Run it

Python 3.11+.

```bash
uv sync --group dev
uv run gss summary
uv run gss plan timeline.json --html /tmp/plan.html
uv run gss plan --collect-duty 0.6 --max-latency-hours 4
uv run pytest
```

The page is [examples/helios-schedule.html](examples/helios-schedule.html).

AWS Punta Arenas wideband is $25/min, usage type `SAE1-PuntaArenas1-Contact-Wideband-Minute`, [price list](https://pricing.us-east-1.amazonaws.com/offers/v1.0/aws/AWSGroundStation/current/sa-east-1/index.json) version 20260911124556. KSAT prices are illustrative. Accounted loss stays 25.33 GB. Actually missing stays 1.06 GB.
