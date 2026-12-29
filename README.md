# Tiki Data Collection

[Tiếng Việt](README.vi.md) · [Architecture](docs/architecture.md) · [Operations](docs/operations.md)

A Linux data engineering project that turns ordered product IDs into batches of normalized JSON. Two Python processes share the workload across Tiki V1 and V2. Each has its own thread pool, rate limit and SQLite checkpoint.

**The engineering problem** is keeping ownership stable when one worker finishes early. In one run with 600,000 distinct IDs, 540,769 had a product or a terminal error. Of the 59,231 remaining IDs, V1 took 29,615 and V2 kept 29,616. A saved handoff list preserved that split across restarts. These are historical queue counts, not a product success rate.

## Collection results

[Read the six-page report](reports/report.pdf) · [Explore the report source](reports/) · [Recovery lab](docs/recovery-404.md)

| Final outcome | Distinct IDs |
| --- | ---: |
| Products saved | 334,956 |
| HTTP 404 | 265,043 |
| HTTP 500 | 1 |
| Total processed | 600,000 |

The two partitions exported 336 JSON files. Each saved record matched its SQLite payload. Open **reports/index.html** locally to explore the aggregate snapshot without starting services. The 230 h 56 min interval measures the span between file timestamps. The full run start time is unknown. The last session processed 46,652 IDs at a combined 1.81 IDs/s.

## Execution experiments

The 600K run used two local Python processes. The final session used up to three threads and a shared start rate of one request per second per API. The [Docker and Redis experiment](docs/distributed.md) replays delays on one host and is separate from collection.

| 100-ID replay | Time | IDs/s |
| --- | ---: | ---: |
| Sequential | 53.863 s | 1.857 |
| Threads | 53.197 s | 1.880 |
| Processes | 53.314 s | 1.876 |
| Three Docker workers and Redis | 53.230 s | 1.879 |

One replay per strategy, using the same sample and per-API limits. Docker startup added 3.221 s. With 54 tasks in the longer queue, the rate limit alone forces at least 53 seconds between the first and last starts. The small timing differences do not establish a general speed advantage. No live recovery rate was measured.

## Try the pipeline offline

Run from the repository root on Linux. The original environment used Python 3.14. The worker test uses temporary files, four synthetic IDs and mocked HTTP and Discord clients.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python tests/test_workers.py
python tests/test_handoff.py
```

The first test splits four IDs into two sets, exports JSON and repeats the run. Expect **zero requests** on the second pass. The handoff test checks ownership before and after a restart, including a limited run.

## From CSV to JSON

```mermaid
flowchart LR
  CSV[Ordered CSV IDs] --> Plan[Partition and exclude completed IDs]
  H[handoff.json] --> Plan
  Plan --> V1[V1 thread pool]
  Plan --> V2[V2 thread pool]
  V1 --> DB1[(V1 SQLite)]
  V2 --> DB2[(V2 SQLite)]
  DB1 --> J1[V1 JSON batches]
  DB2 --> J2[V2 JSON batches]
  DB1 --> UI[Local dashboard]
  DB2 --> UI
```

- **Partitioning.** Both jobs read the same input in the same order. V1 owns odd positions and transferred IDs. V2 owns the remaining even positions. A changed CSV order can change ownership.
- **Concurrency.** Each process uses a bounded thread pool. The worker count limits concurrent work. The rate setting controls request starts across the pool. Actual throughput also depends on latency and retries.
- **Validation.** An HTTP 200 alone is insufficient. The response must parse as a product with the requested ID. HTML is rejected, descriptions are cleaned, duplicate image URLs are removed and missing images become an empty list.
- **Persistence.** SQLite commits every 100 results, on full batches and at controlled shutdown. Successes receive a sequence number. Each source publishes 1,000 successes per JSON file using temporary files and atomic replacement. A partial final file is written when the queue drains.
- **Recovery.** On restart, a job skips successes and terminal 404/500 results in both checkpoints. Uncommitted HTTP work can repeat after a crash. The managed jobs coordinate a pause on 403.

### Example output

Synthetic product. Each output file contains an array of objects.

```json
[
  {
    "id": 42,
    "name": "Sample notebook",
    "url_key": "sample-notebook-p42",
    "price": 25000,
    "description": "A5, 80 pages",
    "images": []
  }
]
```

## Using your own data

Provide a CSV with an integer column named **id**. Only use data and endpoints you are authorized to access. Check applicable quotas before any live run. Use the same input and output root for both commands. Run them in separate terminals for concurrent processing.

```bash
python process/extract_v1.py --input datasources/products.csv --output output/demo --workers 3 --rate 1 --limit 20
python process/extract_v2.py --input datasources/products.csv --output output/demo --workers 3 --rate 1 --limit 20
```

The limit applies before partitioning. The example stores both checkpoints and exports under **output/demo**. Managed services use different paths. Do not start a second writer on the same dataset.

## Repository map

| Directory | Responsibility |
| --- | --- |
| [tiki_pipeline](tiki_pipeline/) | Domain rules, application services, ports, adapters and dependency wiring |
| [process](process/) | Compatible command-line and systemd entry points |
| [deploy/recovery](deploy/recovery/) | Isolated Docker and Redis experiments |
| [reports](reports/) | Aggregate snapshots, browser report and PDF |
| [dashboard](dashboard/) | Local HTTP API and browser UI |
| [deploy/systemd/user](deploy/systemd/user/) | User services and watchdog timer |
| [scripts](scripts/) | Installation, backups, health and integrity checks |
| [tests](tests/) | Offline tests, resume verification and browser checks |
| [config](config/) | Example worker configuration |

See [managed deployment](docs/operations.md) for the local dashboard, prerequisites and backup procedure. [Troubleshooting](docs/troubleshooting.md) covers common failures.

## Verification

Install the dependencies above, Docker Compose and the browser test packages. From the repository root run the following commands.

```bash
python -m pip install -r tests/requirements.txt
python -m playwright install chromium
bash scripts/check_offline.sh
```

The checks use temporary data and mocked services. [Example GitHub Actions workflow](docs/examples/offline-checks.yml) is provided for review. Snapshot-based resume verification and browser tests against a running production dashboard require local data and are excluded. The dashboard requires a local CSV and the recovery benchmark requires a private sample. See [operations](docs/operations.md) and [node latency experiments](docs/node-lab.md).

## Scope and limits

This is a single-host pipeline. The endpoints can change or return unavailable products. The project does not guarantee exactly-once network requests. Production CSVs, product exports, HTTP logs, SQLite files and secrets are excluded from the repository.
