# FreshTrack

A household food expiry tracker designed to help people remember what they have, use food earlier, and reduce avoidable waste.

FreshTrack is Samson's DevOps, Cloud, and SRE portfolio project, with his own household as the first intended user. It connects a practical food-storage problem with hands-on work in testing, container security, continuous integration, Kubernetes, and operations.

**Current stage:** Milestones 1 and 2 are done: container CI publishes the api image to Docker Hub, and the Kubernetes basics run on Minikube, with the api Ready and connected to PostgreSQL. Milestone 3 (household tracking) is done on Minikube: the api's grocery routes (add, list, edit, mark used or discarded, history) are tested in CI against a real PostgreSQL, a Kubernetes Job creates the database table, and the web pages (a public landing page at `/`, the household app under `/app`) run in the cluster behind an internal-only Service (journal Entries 18 and 20). CI also validates the Kubernetes manifests (Entry 21). Email reminders are next; there is no outside access yet (TLS and basic authentication at the edge come first).

## Contents

- [Project status](#project-status)
- [Version 1 plan](#version-1-plan)
- [Architecture](#architecture)
- [Run locally](#run-locally)
- [Configuration and endpoints](#configuration-and-endpoints)
- [Run checks](#run-checks)
- [CI pipeline](#ci-pipeline)
- [Security and current limits](#security-and-current-limits)
- [Roadmap](#roadmap)
- [Repository layout](#repository-layout)
- [Project documentation](#project-documentation)

## Project status

| Area | Current state |
|---|---|
| API | Flask app with `/health` and database-aware `/ready` probes, plus grocery routes: `GET /items` (active, or `?status=closed`), `POST /items`, `GET /items/<id>`, `PUT /items/<id>`, `PATCH /items/<id>` |
| Web | Flask + HTML templates, no JavaScript: a public landing page at `/` (hard-coded sample data only) and the household app under `/app`: what's at home (a summary strip of date passed / next 3 days / later, grouped lists, filter by location, a food icon on every item), add, edit, and a used-and-discarded history. Calls the api only, never the database. CSRF-protected forms and browser security headers. Image built, scanned and shipped by CI; runs on Minikube (PR #35, Entry 20), reachable only inside the cluster for now |
| Tests | api: unit tests for validation, the routes (with a fake database) and the probes; integration tests against a real PostgreSQL, skipped unless `TEST_DATABASE_URL` is set. CI sets it and runs them on every push and pull request against a throwaway PostgreSQL service container (same pinned image as the Minikube StatefulSet). web: page, api-client and date tests against a fake api (no network) |
| Container | Both images: Gunicorn server, the same digest-pinned Python base image, hash-locked dependencies. api runs as non-root UID `10001`; web as non-root UID `10002`, with no database driver (197 MB vs the api's 216 MB) |
| CI | api: Ruff, pytest, Bandit, Trivy source scan, image build, startup smoke test, and image scans. web: the same in a separate `web-checks` job (the source scan already covers both folders). Kubernetes manifests: validated with kubeconform on every run; image jobs are skipped when only manifests change |
| Registry publishing | [`samayohub/freshtrack-api`](https://hub.docker.com/r/samayohub/freshtrack-api) and [`samayohub/freshtrack-web`](https://hub.docker.com/r/samayohub/freshtrack-web) on Docker Hub, tagged with the commit SHA, pushed only from `main` |
| Household features | Built on Minikube: add, list, edit, mark used or discarded, and history, through the web pages and the api, with tests (journal Entries 10, 14 and 20). Planned: the morning reminder |
| Platform add-ons | Calico is installed with the Minikube profile and enforces NetworkPolicies. Planned: Ingress with TLS and basic auth, NetworkPolicies, External Secrets Operator + Reloader with AWS Parameter Store (milestone 4); Prometheus, Grafana, Loki with Grafana Alloy, Alertmanager and Argo CD (milestone 6) |
| Deployment | Built on Minikube (PR #12): plain manifests in `deploy/k8s/` for the Namespace, api Deployment, api Service, and PostgreSQL 18 (headless Service + StatefulSet with a persistent volume), plus a database Secret created by hand (values not in Git), applied to a Minikube lab. The api Pod is Ready, `/ready` reaches the database through the Service, and data survived deleting the database Pod (journal Entry 9). A one-off `init-db` Job creates the `items` table (PR #20, journal Entry 13). web runs as a Deployment (1 replica) with a ClusterIP Service and its own hand-made Secret for `SECRET_KEY` (PR #35, Entry 20). web has a startup probe so slow boots are not killed by the liveness probe (PR #43, Entry 23). Then Helm, and later a short k3s trial on AWS |

The api, PostgreSQL and web run on Minikube. Nothing is reachable from outside the cluster yet: for a demo, use `kubectl port-forward`. There is no reminder worker yet. See the [architecture status rules](docs/architecture.md) for what qualifies as Built.

## Version 1 plan

The first release serves one household:

- Add food with a name, quantity, storage location (`fridge`, `freezer`, or `cupboard`), label date, and date type (`best_before` or `expiration`).
- Show active items with the closest label dates first.
- Mark items as used or discarded, retaining their records for the household trial.
- Send one morning email in `America/Toronto`, listing active items within three days of their label date or already past it.
- Use distinct wording for best-before and expiration dates.

FreshTrack organises reminders; it never determines whether food is safe to eat.

Account registration, multiple households, native mobile apps, barcode or receipt scanning, recipes, and automatic grocery ordering are outside version 1.

## Architecture

The following is the **planned application architecture**. Today web, the api and PostgreSQL run on Minikube, with no outside access yet; the edge (TLS + basic authentication), the expiry checker and Mailpit are planned. The [system map](docs/system-map.html) draws this, the delivery pipeline, the Kubernetes objects and the platform tools, each marked Built, In progress, or Planned.

```mermaid
flowchart LR
    household[Household browser] --> edge[TLS + basic authentication]
    edge --> web[Web: Flask + HTML templates]
    web --> api[API: Flask]
    api --> db[(PostgreSQL)]
    checker[Expiry checker: Kubernetes CronJob] --> api
    checker --> mail[Mailpit in development / email provider for trial]
```

Only the API will access PostgreSQL. The web app and expiry checker will call the API so validation and reminder rules stay in one place. Mailpit will capture development email without sending it to real recipients.

The deployment plan uses Minikube as the main lab, Helm for packaging, and Argo CD for deployment from Git. A short AWS trial will use k3s on EC2 in `ca-central-1`, with infrastructure managed in the separate `terraform-aws-platform` repository. Plain Kubernetes manifests were written first in `deploy/k8s/` as a Minikube rehearsal (milestone 2, done), to learn each object before packaging them with Helm. The Minikube profile matches the k3s trial: Kubernetes 1.36, containerd, and Calico so NetworkPolicies are enforced.

### Platform tools and where they run

Each tool gets its own namespace, so the application and the tools that look after it stay separate.

| Namespace | What runs there | Job | Status |
|---|---|---|---|
| `freshtrack` | web, api, PostgreSQL, expiry checker | The application | web, api and PostgreSQL built; expiry checker planned |
| ingress controller's own | Ingress controller (Traefik proposed, confirmed against current docs first) | TLS and basic authentication at the edge | Planned (milestone 4) |
| `external-secrets` | External Secrets Operator | Copies secrets from AWS Parameter Store into Kubernetes Secrets | Planned (milestone 4) |
| `openbao` | OpenBao | Learning comparison for ESO on Minikube | Planned (after v1.0.0) |
| `reloader` | Reloader | Restarts Pods when a Secret they use changes | Planned (milestone 4) |
| `monitoring` | Prometheus, Alertmanager, Loki, Grafana; Grafana Alloy as a DaemonSet on every node | Metrics (Prometheus), logs (Loki, collected by Alloy), dashboards (Grafana), alerts (Alertmanager) | Planned (milestone 6) |
| `argocd` | Argo CD | Deploys from Git (GitOps) | Planned (milestone 6) |
| every node | Calico CNI | Pod networking; enforces NetworkPolicies | Installed with the Minikube profile |

## Run locally

Run these commands from the repository root. The Docker option requires Docker; the Python option requires Python 3.12 with virtual-environment support.

### Option A: Docker

```bash
docker build -t freshtrack-api:local ./api
docker run --rm --name freshtrack-api -p 127.0.0.1:8000:8000 freshtrack-api:local
```

In another terminal:

```bash
curl -i http://localhost:8000/health
curl -i http://localhost:8000/ready
```

`/health` returns HTTP `200` with `{"status":"ok"}`. Without a configured PostgreSQL connection, `/ready` returns HTTP `503` with `{"status":"not ready"}`. This is expected: the process is running, but its database dependency is unavailable.

Press `Ctrl+C` in the container terminal to stop it. `--rm` removes the stopped container.

### Option B: Python virtual environment

```bash
python3.12 -m venv api/.venv
source api/.venv/bin/activate
python -m pip install --only-binary :all: --require-hashes -r api/requirements-dev.txt
python -m flask --app api/app.py run --host 127.0.0.1 --port 8000
```

This starts Flask's development server. The Docker image uses Gunicorn instead. Use the same curl commands above to check either option.

### The web pages

The web app needs a running api to show data. In a second terminal, with the api from option B on port 8000:

```bash
python3.12 -m venv web/.venv
source web/.venv/bin/activate
python -m pip install --only-binary :all: --require-hashes -r web/requirements-dev.txt
SECRET_KEY=local-dev-only API_URL=http://127.0.0.1:8000 COOKIE_SECURE=false \
  python -m flask --app web/app.py run --host 127.0.0.1 --port 5000
```

Open `http://127.0.0.1:5000` for the landing page and `http://127.0.0.1:5000/app` for the household app. `COOKIE_SECURE=false` is only for plain `http://` on your own machine; deployments keep the default (`true`) behind HTTPS.

Or build and start the web image (it refuses to start without `SECRET_KEY` and `API_URL`; these values are for a local test only):

```bash
docker build -t freshtrack-web:local ./web
docker run --rm -d --name ft-web -p 127.0.0.1:8001:8000 \
  -e SECRET_KEY=local-test-only -e API_URL=http://api.invalid freshtrack-web:local
curl -i http://localhost:8001/health   # 200
curl -i http://localhost:8001/ready    # 503: there is no api behind api.invalid
docker logs ft-web                     # read logs before stopping: --rm deletes the container
docker stop ft-web
```

## Configuration and endpoints

| Variable | Purpose | Default |
|---|---|---|
| `DATABASE_URL` | api: PostgreSQL connection string read when the app is created | Empty; readiness fails |
| `SECRET_KEY` | web: signs the session cookie (form tokens and messages). Comes from a Secret | None; web refuses to start |
| `API_URL` | web: base address of the api, `http://` or `https://` only (on Kubernetes: `http://api`) | None; web refuses to start |
| `TIMEZONE` | web: the household's time zone, used to decide what "today" is | `America/Toronto` |
| `COOKIE_SECURE` | web: send the session cookie over HTTPS only | `true` |

The API reads configuration from the process environment. It does not load `.env` files automatically. For Docker, pass an existing environment variable with `-e DATABASE_URL` before the image name. The database hostname must be reachable from inside the container; `localhost` there refers to the container itself.

On Minikube, PostgreSQL runs as a StatefulSet (see `deploy/k8s/`). The `items` table is defined in `api/schema.sql` and created by `python init_db.py` with `DATABASE_URL` set; it is safe to run again and never removes data. On Minikube it runs as a Kubernetes Job with the same image and Secret as the api: `kubectl apply -f deploy/k8s/init-db-job.yaml`, then `kubectl logs -n freshtrack job/init-db` shows `INFO Schema is ready`. The finished Job is deleted automatically after one hour. Readiness opens a connection and runs `SELECT 1`; it does not check that the table exists.

| Method | Path | Result |
|---|---|---|
| `GET` | `/health` | `200`, `{"status":"ok"}`; no database check |
| `GET` | `/ready` | `200`, `{"status":"ready"}` when PostgreSQL responds; otherwise `503`, `{"status":"not ready"}` |
| `GET` | `/items` | `200`, `{"items":[...]}`: active items, soonest label date first. `?status=closed`: used and discarded items, most recently closed first (up to 100). Any other `status` value: `400` |
| `POST` | `/items` | JSON with `name`, `quantity`, `location` (`fridge`, `freezer`, `cupboard`), `label_date` (`YYYY-MM-DD`) and `date_type` (`best_before`, `expiration`). `201` with the saved item, or `400` with every field error |
| `GET` | `/items/<id>` | `200` with one item, active or closed; `404` if there is no such item |
| `PUT` | `/items/<id>` | Fix the details of an active item. Same fields and checks as `POST`, all required. `200` with the updated item; `400` with every field error; `404` if there is no such item; `409` if it is used or discarded (closed items are trial records and never change) |
| `PATCH` | `/items/<id>` | JSON `{"status":"used"}` or `{"status":"discarded"}`. `200` with the closed item; `400` for a bad status, `404` if there is no such item, `409` if it is already closed. The row is kept, never deleted |

The web pages are `GET /` (the public landing page: sample data only, never calls the api) and, under `/app`, `GET /app` (active items; `?location=fridge|freezer|cupboard` filters), `GET`/`POST /app/add`, `GET`/`POST /app/items/<id>/edit`, `POST /app/items/<id>/status` (the Used and Discarded buttons) and `GET /app/history`. web also has `/health` (never checks the api) and `/ready` (`200` only when the api's own `/ready` answers `200`).

If PostgreSQL fails during a grocery request, the api returns `503`, `{"error":"Database unavailable."}`, and logs only the error type, never connection details.

Separating these checks lets a future Kubernetes deployment stop routing traffic during a database outage without restarting a healthy API process.

## Run checks

After installing the development dependencies and activating the virtual environment:

```bash
ruff check api/
ruff format --check api/
python -m pytest -v api/tests
bandit -r api/ -x api/tests
```

The same checks for web, with `web/.venv` active (the tests use a fake api, so they need no network or database):

```bash
ruff check web/
ruff format --check web/
(cd web && python -m pytest -v)
bandit -r web/ -x web/tests,web/.venv
```

The unit tests need no running PostgreSQL instance: they replace the database with fakes. The integration tests in `api/tests/test_db_integration.py` run only when `TEST_DATABASE_URL` points at a throwaway database. Each test works in its own temporary PostgreSQL schema, which is dropped afterwards:

```bash
docker run --rm -d --name ft-testdb \
  -e POSTGRES_PASSWORD=test -e POSTGRES_DB=freshtrack_test \
  -p 127.0.0.1:55432:5432 postgres:18.6-trixie
TEST_DATABASE_URL="postgresql://postgres:test@127.0.0.1:55432/freshtrack_test" \
  python -m pytest -q api/tests
docker stop ft-testdb
```

The password above is only for this disposable, local-only container. Never point `TEST_DATABASE_URL` at a database with real data.

Runtime dependencies are declared in `api/requirements.in` and `web/requirements.in`; development tools are declared in each folder's `requirements-dev.in`. The corresponding `.txt` files contain pinned versions and hashes and are used for installation by CI and the Docker build.

## CI pipeline

[`.github/workflows/ci.yml`](.github/workflows/ci.yml) runs on every branch push and every pull request, with six jobs. Two run first on every change: `manifest-checks` validates every file in `deploy/k8s/` with [kubeconform](https://github.com/yannh/kubeconform) (v0.8.0, checksum-verified, `-strict`, Kubernetes 1.36.4), and `changes` lists the changed files. If every change is under `deploy/k8s/`, the four image jobs below are skipped (a manifest-only run takes about 15 seconds); if the comparison is not possible, everything runs. The `checks` job runs the first four stages for the api in order. The `web-checks` job runs at the same time on its own runner: Ruff lint and formatting, pytest and Bandit for `web/`, then it builds the web image, starts it with throwaway `SECRET_KEY` and `API_URL` values and requires `/health`, and runs the same Trivy report and gate. It has no database, no network to the api and no secrets. The `ship` job (api) runs only after a push to `main`, once `checks` and `manifest-checks` have passed; the `ship-web` job does the same for web once `web-checks` and `manifest-checks` have passed, so each app ships on its own checks:

| Stage | Checks |
|---|---|
| Check | Ruff lint and formatting, pytest, Bandit, Trivy filesystem scan for vulnerabilities and secrets |
| Build | Build the API image tagged with the Git commit SHA |
| Prove | Start the image and require `/health` to respond successfully |
| Scan | Save the image to a tar file; run a full Trivy report, then a gate for fixable HIGH/CRITICAL vulnerabilities with secret scanning enabled |
| Ship | `main` only: receive the scanned image tar from `checks` as a one-day artifact, load it, tag it `samayohub/freshtrack-api:<commit SHA>`, log in with a token from the `main`-only `dockerhub` environment, push, log out. `ship-web` does the same with the web image, tagged `samayohub/freshtrack-web:<commit SHA>` |

A failed step blocks subsequent normal steps. Container logs are requested even after failure. The full image report shows findings at all severities; the vulnerability gate uses `--severity HIGH,CRITICAL --ignore-unfixed --exit-code 1`.

SonarCloud is documented as running separately through its GitHub app's Automatic Analysis. It is not a step in this workflow. Deployment is not automated yet: manifests are applied by hand with `kubectl` after a server-side dry run. Argo CD is planned.

The `main` branch is protected by a repository ruleset: changes need a pull request, the `checks` and `web-checks` jobs and SonarCloud must pass, the branch must be up to date, and force pushes and deletion are blocked, with no bypass. The image that ships is the exact file that was scanned; it is not rebuilt.

Both images built from one commit share that commit's SHA as their tag. That is not a clash: an image is identified by repository, tag and digest, and each Deployment names its own repository.

Known limitation: apart from manifest-only changes, `ship` and `ship-web` run on every push to `main`, so a commit that touches only docs or CI still publishes new api and web images under its commit SHA (same app code, new digests). GitHub counts a required check that was skipped by its `if:` condition as passed, which is why the skip only happens when every change is a manifest. Building each image only when its own folder changes is planned with the move to a reusable workflow, when the expiry-checker becomes the third image.

The [engineering journal](docs/journal.md) records a failure drill where an old base image passed the build and health check but failed the image vulnerability gate. Those historical scan results are evidence from that run, not a claim about today's vulnerability status.

## Security and current limits

- Both images use the same digest-pinned base, install hash-verified wheels, and run as non-root users (api `10001`, web `10002`) with Gunicorn's control socket disabled.
- Each image build installs every Debian update published so far (`apt-get upgrade`), because the official base image is rebuilt less often than Debian releases security fixes. Builds are therefore not byte-for-byte reproducible; what runs is fixed by deploying the digest of the exact image that was scanned (journal Entry 22).
- GitHub Actions are pinned to commit SHAs. The workflow token has read-only repository access, and checkout does not persist credentials.
- Trivy scans the saved image through a read-only file mount without receiving the Docker socket.
- The Docker Hub token (Read & Write, with an expiry date) is stored only in the GitHub environment `dockerhub`, which only the `main` branch can use. Feature branches and pull requests never receive it. Images are tagged only with the commit SHA, never `latest`.
- Secrets belong in environment variables or a secret store; never commit credentials or bake them into an image.
- In Kubernetes, the api is exposed only through a `ClusterIP` Service and PostgreSQL only through a headless Service, so neither can be reached from outside the cluster. Both run as non-root users with all Linux capabilities dropped, and the official PostgreSQL image is pinned by digest.
- The database credentials are a Kubernetes Secret created by hand from a file outside the repository; no Secret values are stored in Git. AWS Parameter Store with External Secrets Operator is planned to replace this manual step.
- The web forms are protected against cross-site request forgery (Flask-WTF `CSRFProtect`). Pages send a Content-Security-Policy that allows no scripts and no framing, and the session cookie is `HttpOnly`, `SameSite=Lax` and HTTPS-only by default.
- The API and the web pages currently have no user accounts. Before any public exposure, the deployment must provide TLS and basic authentication at the Ingress or Gateway.
- The filesystem dependency scan currently covers runtime requirements; development dependency scanning, Git history secret scanning, and misconfiguration scanning are not implemented.
- Image scans run on code changes. Unfixed vulnerabilities may pass the image gate and remain visible in the full report; scheduled rescanning is planned.

## Roadmap

These are planned milestones, not completed features or promised dates. Milestones 1 (ship the API image), 2 (Kubernetes basics on Minikube) and 3 (household tracking on Minikube) are done. The order was changed on 2026-10-31: the Kubernetes basics are rehearsed on Minikube before the household features, and sequencing can still be refined. The order was changed again on 2026-12-12: the first release, v1.0.0, aims to include the expiry checker (milestone 5), Ingress with TLS and basic authentication, a Helm chart, Argo CD, External Secrets Operator + Reloader with AWS Parameter Store (changed 2026-12-17) and a k3s deployment on AWS. NetworkPolicies, OpenBao (learning comparison on Minikube), monitoring, Dependabot and scheduled rescanning follow after the release.

| Milestone | Planned work | Completion evidence |
|---|---|---|
| 1. Ship the API image (**done**) | Publish to Docker Hub after successful checks, only on `main`, tagged with the commit SHA | Pull the published image and verify `/health` (verified 2026-10-24, see journal Entry 6) |
| 2. Kubernetes basics on Minikube (**done**) | Plain manifests: Namespace, api Deployment with probes and resource settings, ClusterIP Service, database Secret, PostgreSQL StatefulSet with persistent storage. Each container also has ephemeral-storage requests and limits. Merged in PR #12 |  api Pod Ready, `/health` reachable through the Service from inside the cluster, data kept after the database Pod is deleted (verified 2026-11-03, see journal Entry 9) |
| 3. Implement household tracking (**done**) | PostgreSQL schema, item validation, add/list/edit/status/history API routes, Flask HTML interface with a public landing page, integration tests, web Deployment and Service on Minikube | Add groceries, see date ordering, mark used/discarded, and verify retained records (journal Entries 10, 14 and 20) |
| 4. Package and protect | Helm chart with Minikube and AWS values, Ingress with TLS and basic authentication, NetworkPolicies, External Secrets Operator + Reloader (AWS Parameter Store) | Demo the application behind TLS and a login prompt, and verify recovery through failure drills |
| 5. Add reminders | Expiry checker as a CronJob, date-type wording, three-day window, Mailpit tests, morning schedule | Inspect captured emails for due, past-date, and no-due-item cases |
| 6. Add delivery and operations | Argo CD, Prometheus metrics, Loki logs collected by Grafana Alloy, Grafana dashboards, Alertmanager alerts, scheduled image rescanning, resource sizing | Demonstrate a Git-driven rollout and a failed-reminder alert |
| 7. Run the household trial | Short k3s/AWS hosting window within a two-week household trial | Record reminder accuracy, ease of use, and real examples of food remembered; remove AWS resources after the trial |

Failure drills (including the CHECK-stage drills for Ruff, pytest, Bandit, and Trivy secret scanning) are grouped into a game-day stage once FreshTrack is fully deployed with monitoring and the api runs 3 replicas. Open decisions include the edge networking implementation, trial email provider, exact morning send time, and whether days with nothing due should produce an email. See [architecture decisions](docs/architecture.md#12-open-decisions).

## Repository layout

```text
freshtrack/
├── .github/workflows/ci.yml  # manifest validation; api and web: checks, image build, smoke test, scans, ship
├── api/
│   ├── app.py                # Flask application factory, probes and grocery routes
│   ├── validation.py         # Checks request data and returns plain-language errors
│   ├── db.py                 # All PostgreSQL queries, with values passed as parameters
│   ├── schema.sql            # items table, its rules (CHECK constraints) and index
│   ├── init_db.py            # Creates the table; safe to run more than once
│   ├── Dockerfile            # API image served by Gunicorn
│   ├── .dockerignore         # Excludes local files from the build context
│   ├── requirements.in       # Runtime dependency declarations
│   ├── requirements.txt      # Runtime dependency lock file
│   ├── requirements-dev.in   # Development dependency declarations
│   ├── requirements-dev.txt  # Development dependency lock file
│   └── tests/                # Unit tests, plus integration tests for a real PostgreSQL
├── web/
│   ├── app.py                # Flask pages, CSRF protection, security headers, probes
│   ├── api_client.py         # The only file that calls the api (no database access)
│   ├── dates.py              # Date wording and past / soon / later grouping
│   ├── icons.py              # Food icon by keyword (fallback: storage place); name display
│   ├── templates/            # HTML pages (no JavaScript); _icons.html holds the inline SVG icons
│   ├── static/               # style.css (shared), landing.css (landing page only), pattern.svg
│   ├── Dockerfile            # web image: same pinned base as the api, non-root UID 10002
│   ├── .dockerignore         # Keeps tests, dev tools and local files out of the build
│   ├── requirements*.in/.txt # Declared and hash-locked dependencies
│   └── tests/                # Page, api-client and date tests against a fake api
├── deploy/k8s/               # Plain Kubernetes manifests for the Minikube rehearsal
│   ├── namespace.yaml        # freshtrack Namespace
│   ├── api-deployment.yaml   # api Deployment: digest-pinned image, probes, resources, security context
│   ├── api-service.yaml      # api ClusterIP Service (internal only)
│   ├── init-db-job.yaml      # One-off Job that creates the items table (safe to rerun)
│   ├── web-deployment.yaml   # web Deployment: digest-pinned image, probes, resources, Secret for SECRET_KEY
│   ├── web-service.yaml      # web ClusterIP Service (internal only, until the edge exists)
│   ├── postgres-service.yaml # PostgreSQL headless Service (stable DNS name)
│   └── postgres-statefulset.yaml # PostgreSQL 18 StatefulSet with a 1Gi PVC
├── docs/
│   ├── architecture.md       # Design, status, deployment plans, decisions
│   ├── journal.md            # Implementation evidence and lessons
│   └── system-map.html       # Illustrated overview for demos and interviews
└── CLAUDE.md                 # Project scope and collaboration guidance
```

## Project documentation

- [Architecture](docs/architecture.md): component boundaries, proposed data model, Kubernetes design, tool choices, and open decisions.
- [Engineering journal](docs/journal.md): problems, decisions, implementation, verification, troubleshooting, lessons, and next steps.
- [System map](docs/system-map.html): illustrated overview of how FreshTrack works and how code reaches the cluster, with each part marked Built, In progress, or Planned. Download and open it in a browser; GitHub shows HTML as source.

Keep status claims tied to merged, verified work. Develop changes on small feature branches and require CI to pass before merging.
