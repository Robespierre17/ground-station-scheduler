![Helios week, across networks](examples/schedule.png)

Live demo: https://robespierre17.github.io/ground-station-scheduler/

Helios Imaging, 18-24 Jan 2027. `gss plan timeline.json` prices any gsda 1.1.0 file. This demo is the vendored week; [fixtures/helios-two-day.json](fixtures/helios-two-day.json) is a shorter one. Not a booking service.

Recommended **$122,328** against booked **$128,239**. The gap is four lines: command cadence **$3,702** (an operator choice, not a network win); 8 short passes **$1,348** for 31.86 GB at $42/GB, left on the recorder; one invoice **$858**; maintenance trim **$3**. Expected payload 3,896.03 GB against 3,920.73 GB. Conflict 8 minutes to 0. On time 96% either way. Latency 5.8 h to 6.1 h. HELIOS-2 ends at 144 GB versus 131 GB booked, both under the 173 GB start.

## Run it

Python 3.11+.

```bash
uv sync --group dev
uv run gss summary
uv run gss plan timeline.json --html /tmp/plan.html
uv run gss plan --collect-duty 0.6
uv run pytest
```

The page is [examples/helios-schedule.html](examples/helios-schedule.html).

AWS Punta Arenas wideband is $25/min, usage type `SAE1-PuntaArenas1-Contact-Wideband-Minute`, [price list](https://pricing.us-east-1.amazonaws.com/offers/v1.0/aws/AWSGroundStation/current/sa-east-1/index.json) version 20260911124556. KSAT prices are illustrative. Accounted loss stays 25.33 GB. Actually missing stays 1.06 GB.
