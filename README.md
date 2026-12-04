# Closed-loop intent-based network automation

A modular starter framework for rendering network intent, approving and applying
changes, detecting drift, and recording operational metrics. Mock mode is the
default path for local VS Code development; NAPALM mode is intended for a
reachable lab device such as an EVE-NG router.

## Project layout

```text
.
├── automation/             # Approval, rendering, deployment, restore, verification
├── drift/                  # Structured drift detection and experiment injection
├── .github/workflows/      # GitHub Actions test workflow
├── intent/                 # YAML source of truth and device inventory
├── metrics/                # JSONL event log and MTTD/MTTR/accuracy/coverage
├── state/                  # Runtime mock device state (ignored by Git)
├── telemetry/              # Telegraf, InfluxDB, Grafana local stack
├── templates/              # Jinja2 device configuration templates
├── tests/                  # Focused behavior tests
├── app.py                  # Streamlit operator dashboard
├── Dockerfile              # Container deployment
├── render.yaml             # Render Blueprint for GitHub-connected deployment
├── requirements-web.txt    # Minimal dashboard runtime dependencies
└── requirements.txt        # CLI, Nornir, and NAPALM dependencies
```

## Setup and local mock workflow

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt

# Launch the operator dashboard.
python -m streamlit run app.py

# Push the YAML intent into the simulated device state (prompts for approval).
python -m automation.deploy --mode mock
Copy-Item state\mock_devices.json state\known-good.json

# Inject a change, detect it, then compute the recorded metrics.
python -m drift.inject --kind ip-address
python -m drift.detect
python -m metrics.report

# Restore the snapshot after testing.
python -m automation.restore --mode mock --backup state\known-good.json

# Repeat drift scans every 30 seconds; use Ctrl+C to stop.
python -m drift.detect --interval-seconds 30

# Run focused tests.
python -m unittest discover -s tests
```

Mock state is initialized from the intent the first time a mock command runs.
It is stored in `state/mock_devices.json`; event records are appended to
`metrics/events.jsonl`. Both are runtime data and are excluded from Git.
`--yes` explicitly bypasses the interactive approval prompt and should only be
used when approval has already been obtained.

## Lab device mode

Edit `intent/hosts.yaml` for the lab device address and platform, then provide
credentials through `NAPALM_USERNAME` and `NAPALM_PASSWORD`. Review intent and
the rendered candidate before connecting:

```powershell
python -m automation.deploy --mode napalm
python -m automation.restore --mode napalm --backup C:\path\to\known-good.cfg
```

NAPALM mode requires a supported platform driver and reachable devices. The
starter's post-change verification checks that rendered configuration lines
are present in the running configuration; platform-specific normalization may
be needed for a particular lab. The restore command applies the supplied
configuration as a replacement candidate. Always test against an isolated lab
before using real equipment.

## Approval and telemetry

Deployment and restore prompt for a human confirmation by default. Set
`APPROVAL_WEBHOOK_URL` to send a notification to a Slack incoming webhook or
Teams workflow before the CLI prompt; the webhook notifies but does not approve.
Webhook failures are surfaced rather than silently ignored.

Start the local metrics stack with Docker Compose after creating the event log:

```powershell
New-Item -ItemType File -Force metrics\events.jsonl
docker compose -f telemetry\docker-compose.yml up -d
```

The stack provides Telegraf JSON event ingestion, InfluxDB, and Grafana. The
Grafana UI is available at `http://localhost:3000` (local development defaults
are configured in Compose; change them before exposing the services). Telegraf
ships event fields into InfluxDB for dashboards. The event log is the source
for the included reproducible metrics report.

## Metrics definitions

`python -m metrics.report` reports:

* **MTTD**: mean `detected_at - drift_started_at` for annotated drift events.
* **MTTR with approval**: mean drift start to successful remediation completion.
* **MTTR excluding approval delay**: the same duration minus the recorded
  approval-request-to-grant interval.
* **Detection accuracy**: precision, recall, and accuracy from labeled
  `drift_assessment` records. Mock injection supplies ground truth; real-world
  detection accuracy requires independently labeled observations.
* **Automation coverage**: automated changes divided by eligible changes in
  successful remediation records.

Durations are reported in seconds. Metrics with no eligible observations are
`null`, not fabricated zeroes.

## Dashboard and GitHub deployment

The Streamlit dashboard is available locally at `http://localhost:8501`. It
provides inventory and latest scan status, the YAML intent and rendered
configuration, structured drift differences and mock device state, complete
filterable event records, MTTD/MTTR and detection metrics, and telemetry stack
configuration. The web interface has no device deployment controls. Network
configuration changes remain in the separate CLI workflow described above.
Avoid publishing sensitive inventory, intent, or event data on a public service.

The repository includes a GitHub Actions test workflow and a Render Blueprint.
The dashboard container installs only `requirements-web.txt`; the full
`requirements.txt` is for local CLI access to Nornir/NAPALM.
GitHub Actions runs tests; Render hosts the running Python app and connects
deployments to the GitHub repository:

1. Push the project to a GitHub repository using the commands below.
2. In Render, choose **New > Blueprint** and connect the repository.
3. Render reads `render.yaml`, builds the Docker image, and deploys the
   dashboard. Future commits to the linked branch trigger redeployment.

The Blueprint selects Render's free web-service plan where available. Free
services may spin down when idle and have an ephemeral filesystem, so mock state
and event logs can be lost on restart/redeploy. This public dashboard has no
device-deploy controls and should be treated as a demo. Keep private lab access
and NAPALM credentials off the public service.

Vercel is not the deployment target for this existing Streamlit app: its Python
runtime expects a supported WSGI/ASGI application, while Streamlit runs its own
long-lived server. Use Render for the current project; a Vercel deployment would
require a separate frontend/API architecture.

To publish this workspace to a new GitHub repository, create an empty
repository on GitHub, then run these commands from the project folder (replace
the URL with your repository URL):

```powershell
git init
git add .
git commit -m "Add network automation dashboard"
git branch -M main
git remote add origin https://github.com/USERNAME/REPOSITORY.git
git push -u origin main
```

GitHub Actions runs the unit tests on pushes and pull requests. To host a
mock/demo dashboard, create a Streamlit Community Cloud app, select this
repository and the `main` branch, and set the main file to `app.py`. Keep
NAPALM UI settings disabled there. For live lab deployment, run the app from a
trusted machine/container with access to the lab and set credentials as
environment variables; do not commit credentials or put them in the repo.
