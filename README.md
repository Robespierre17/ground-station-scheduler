![Helios week, across networks](examples/schedule.png)

Live demo: https://robespierre17.github.io/ground-station-scheduler/

Helios Imaging, 18-24 Jan 2027. One optimizer across the networks in the [gsda](https://github.com/Robespierre17/ground-system-data-adapter) timeline, not a booking service owned by one provider. Recommended **$121,817** against the booked week **$128,239**. Expected payload 3,882.61 GB against 3,920.73 GB. Conflict 8 minutes to 0. Paid twice 2 to 0. The Troll overlap that would have dropped 8.13 GB moves onto the free dish.

## Run it

Python 3.11+.

```bash
uv sync --group dev
uv run gss summary
uv run gss plan --html /tmp/helios-schedule.html
uv run pytest
```

The page is [examples/helios-schedule.html](examples/helios-schedule.html).

AWS Punta Arenas wideband is the published on-demand rate, $25 per minute. KSAT prices are an illustrative Helios contract, not a KSAT tariff. Accounted loss stays 25.33 GB. Actually missing stays 1.06 GB. Synthetic passes, not for operations.
