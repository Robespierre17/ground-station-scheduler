![Helios week, across networks](examples/schedule.png)

Live demo: https://robespierre17.github.io/ground-station-scheduler/

Helios Imaging, 18-24 Jan 2027. `gss plan timeline.json` prices any gsda 1.1.0 file. This demo is the vendored week; [fixtures/helios-two-day.json](fixtures/helios-two-day.json) is a shorter one. Not a booking service.

Recommended **$118,991** against booked **$128,239**. The gap is four lines: command cadence **$3,702** (an operator choice, not a network win); 20 passes **$4,686** for 113.36 GB at $41/GB, left on the recorder; one invoice **$858**; maintenance trim **$3**. Expected payload 3,816.16 GB against 3,920.73 GB. With hindsight (the AWS carrier-lock failure), recommended delivers 3,795 GB, booked 3,920 GB. Conflict 8 minutes to 0. On time 99%: 1 missed, 20 pending at week end against 15 booked. Latency 6.8 h against 5.5 h.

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
