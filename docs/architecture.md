# FreshTrack — Architecture

Last updated: 2026-12-28

**Status rule:** a part is marked **Built** only when it is merged to `main` and verified.
Everything else is **Planned**. Built so far: the CI stages CHECK, BUILD, PROVE, SCAN and SHIP for the api and web
(section 9), Kubernetes manifest validation in CI (PR #38, Entry 21), and the `main` branch ruleset.
The api is Built: `/health`, `/ready` and the items endpoints (`GET /items`, `POST /items`, `PATCH /items/<id>`), PR #14, verified on Minikube (Entry 10);
plus `GET /items/<id>`, `PUT /items/<id>` and `GET /items?status=closed`, PR #22, running on Minikube (PR #24, Entry 14).
Built on Minikube (PR #12): plain Kubernetes manifests for the Namespace, api and PostgreSQL, see section 7.
web is Built: a public landing page at `/` and the household app under `/app` (PR #32, Entry 18), running on Minikube
behind a ClusterIP Service (PR #35, images promoted in PR #39, Entry 20). It is reachable only inside the cluster;
the edge (TLS + basic auth) is Planned.

---

## 1. What FreshTrack does (plain language)

A household writes down the food it buys: what it is, how much, where it is stored
(fridge, freezer or cupboard) and the date on the label. FreshTrack shows the list
with the soonest dates at the top. Every morning it emails the household the items
that are within 3 days of their date or already past it.

FreshTrack **organises reminders**. It never says whether food is safe to eat.

## 2. Version 1 scope

| In scope | Out of scope (ask Samson first) |
|---|---|
| Add an item: name, quantity, location, label date, date type (best before / expiration date) | Account registration |
| Active list, closest date first | Multiple households |
| Mark an item as used or discarded (it stays in the database as trial data) | Native mobile app |
| One morning email (America/Toronto) to one household address | Barcode or receipt scanning |
| Wording that distinguishes best before from expiration date | Recipes, automatic grocery ordering |

## 3. Components

| Component | What it is | Job | Status |
|---|---|---|---|
| **web** | Flask + HTML templates, no JavaScript framework | The pages people see. Has no database access; it calls the api. | Built (Minikube; PR #35, verified Entry 20). Landing page at `/` public, app under `/app` (PR #32, Entry 18) |
| **api** | Flask (JSON over HTTP) | All the rules, and the only component that reads or writes the database. | Built (Minikube; PR #14, verified Entry 10) |
| **expiry-checker** | Python script run by a Kubernetes CronJob | Every morning, asks for due items and sends one email. | **Built** (Minikube CronJob `expiry-checker`, 7:00 America/Toronto): image PR #60, manifests PR #61. Manual run `checker-manual-1` verified 2026-12-24 (Entry 30); first scheduled 7:00 run not yet verified |
| **PostgreSQL** | Database | Stores items, including used and discarded ones. | Built (Minikube StatefulSet; verified Entry 9) |
| **Mailpit** | Fake mail server (dev/test only) | Catches emails so no real email is sent while we test. | **Built** (Minikube, PR #61, Entry 30): v1.35.1 pinned by digest, non-root 10001:10001, ClusterIP only. Its inbox has no login, so it is never exposed |

Every app exposes `/health` (am I alive?) and `/ready` (can I reach what I need?
For the api, that means the database).

## 4. How the parts talk (planned)

```mermaid
flowchart LR
    user([Household member<br/>browser]) -->|HTTPS + basic auth<br/>before any public exposure| gw[Ingress / Gateway]
    gw --> web[web<br/>Flask + templates]
    web -->|HTTP JSON| api[api<br/>Flask]
    api -->|SQL| db[(PostgreSQL)]
    cron[expiry-checker<br/>CronJob, mornings Toronto time] -->|HTTP JSON:<br/>items due in 3 days| api
    cron -->|SMTP| mail[Mailpit in dev<br/>SES or Gmail on trial]
```

Kitchen analogy: **web** is the waiter, **api** is the kitchen, and **PostgreSQL** is the
walk-in fridge. Only the kitchen goes into the fridge. **expiry-checker** is the
morning prep cook who asks the kitchen "what needs using up?" and pins a note on
the board (the email).

### Flow A — adding an item
1. The user fills in the form on **web**.
2. **web** sends the data to **api** (`POST /items`).
3. **api** checks it (valid location, valid date type, date present) and saves it to **PostgreSQL**.
4. **web** shows the updated list.

### Flow B — the morning reminder
1. The Kubernetes CronJob starts **expiry-checker** each morning, America/Toronto time.
2. **expiry-checker** asks **api** for active items whose date is within 3 days or already past.
3. If there are any, it builds one email with separate "Best before" and "Expiration date" wording
   and sends it to the configured household address.
4. It exits. Success or failure shows in the Job status and logs.

#### Reminder rules (Planned; decided 2026-12-15)

| Rule | Decision |
|---|---|
| Schedule | `0 7 * * *` with `timeZone: America/Toronto`: 07:00 every day, Toronto time, correct across daylight-saving changes |
| "Today" | The Toronto calendar date, worked out by the script too (cluster nodes usually run on UTC, which is already "tomorrow" on Toronto evenings) |
| Which items | Active items with `label_date` from today to today + 3, inclusive, **plus** every active item already past its date. A past item stays in every email until it is marked used or discarded (no cut-off) |
| Empty day | No email. The checker always logs one summary line, for example `0 items due, no email sent`, so a quiet day can be told apart from a broken Job (`kubectl get cronjob`, `kubectl get jobs`, `kubectl logs`) until Alertmanager alerts on a failed run |

Email wording per item (FreshTrack never says whether food is safe):

| Date type | Due in 1–3 days | Due today | Already passed |
|---|---|---|---|
| Best before | "Best before date in N day(s)" | "Best before date is today" | "Best before date passed N day(s) ago. Check it before using." |
| Expiration date | "Expiration date in N day(s)" | "Expiration date is today" | "Expiration date passed N day(s) ago. Follow the guidance on the label." |

Why the two "passed" lines differ: in Canada a best before date is about quality, while an
expiration date carries stronger meaning. FreshTrack points to the label and the manufacturer
instead of giving food-safety advice itself.

## 5. Data model (one table; Built, PR #14, `api/schema.sql`)

`items`

| Column | Type | Notes |
|---|---|---|
| id | integer, primary key | |
| name | text | e.g. "Greek yogurt" |
| quantity | text | Free text such as "2 cartons" or "500 g", kept simple for v1 |
| location | `fridge` / `freezer` / `cupboard` | Enforced by the database |
| label_date | date | The date printed on the package |
| date_type | `best_before` / `expiration` | Changes the reminder wording ("Best before" / "Expiration date") |
| status | `active` / `used` / `discarded` | Rows are never deleted |
| created_at | timestamp | |
| closed_at | timestamp, empty while active | When it was used or discarded |

The household email address is **not** stored in the database. It comes from config or a Secret.

## 6. Where it runs

| Environment | Purpose | Email | Status |
|---|---|---|---|
| Laptop (WSL Ubuntu) | Write and test code | Mailpit | In use for code and tests (api and web virtual environments); Mailpit: one manual test, 2026-12-23 (Entry 28) |
| Minikube (main lab, multi-node when useful) | Learn and practise Kubernetes, failure drills | Mailpit | **Built** for the api and PostgreSQL (PR #12) and web (PR #35): single-node profile `freshtrack` (Kubernetes 1.36, containerd, Calico); Mailpit and the expiry-checker CronJob (PR #61, Entry 30); default-deny NetworkPolicies enforced by Calico (PR #63, Entry 31) |
| k3s on AWS EC2, ca-central-1 (about 1 week) | Household trial and demo | Amazon SES sandbox or Gmail App Password (to decide) | Planned |

AWS infrastructure is defined in a separate repo, `terraform-aws-platform`.
**Cost rule:** destroy AWS resources after demo days.

## 7. Kubernetes objects: where each one fits FreshTrack (planned)

**Rehearsal status (2026-12-09):** the objects below are **Built** on Minikube: merged to `main` in PR #12
and verified (journal Entry 9), plus the `init-db` Job (PR #20, Entry 13) and web (PR #35, Entry 20). Every other row in the table after this one is still Planned.
Every container has CPU, memory and ephemeral-storage requests and limits. Every manifest is validated in CI with kubeconform (PR #38, Entry 21).

| Object | What exists on Minikube | Verified |
|---|---|---|
| Namespace | `freshtrack` | Entry 7 |
| Deployment, ReplicaSet, Pod | api, 1 replica, digest-pinned image, startup/readiness/liveness probes, requests and limits, non-root | Rolling update finished; old ReplicaSets scaled to 0 (Entry 9) |
| Service (ClusterIP) | `api`, port 80 → named port `http` | `/health` and `/ready` 200 through the Service from inside the cluster (Entry 9) |
| Secret | `postgres-credentials`, created by hand from a file outside the repo | Key sizes only, values never shown (Entry 8) |
| Service (headless) | `postgres`, `clusterIP: None`, port 5432 | EndpointSlice points at `postgres-0` (Entry 9) |
| StatefulSet, PVC, PV, StorageClass | PostgreSQL 18.6, PVC `data-postgres-0` (1Gi, `standard` / minikube-hostpath) | Row kept after deleting `postgres-0` (Entry 9) |
| Job | `init-db`: runs `init_db.py` with the api image and Secret; `backoffLimit: 3`, `activeDeadlineSeconds: 120`, `ttlSecondsAfterFinished: 3600`, non-root, no token (PR #20) | `Complete 1/1`, log `Schema is ready`, existing items untouched (Entry 13) |
| Deployment, ReplicaSet, Pod | web, 1 replica, digest-pinned image, readiness `/ready` (follows the api's readiness), liveness `/health`, requests and limits, no service account token (PR #35) | Pod Ready, pages loaded (Entry 20) |
| Service (ClusterIP) | `web`, port 80 → named port `http`; internal only until the edge exists | Entry 20 |
| Secret | `freshtrack-web` (key `session-signing-key`, used as `SECRET_KEY`), created by hand from a value outside the repo | Entry 20 |


| Object | FreshTrack use |
|---|---|
| Namespace | `freshtrack` keeps all our objects in one labelled shelf |
| Pod, ReplicaSet, Deployment | web and api; practise rolling update and rollback |
| Service (ClusterIP) | Stable internal address for web and api |
| Service (headless) | Stable network identity for the PostgreSQL StatefulSet |
| StatefulSet, PVC, PV, StorageClass | PostgreSQL with storage that survives Pod restarts |
| ConfigMap | Non-secret settings: time zone, reminder window (3 days), api URL |
| Secret | Database password, SMTP credentials, household email address |
| Job | One-off database setup (create the table) and manual runs of the checker |
| CronJob | expiry-checker each morning, using `timeZone: America/Toronto` |
| Ingress or Gateway API | Entry point to web; TLS + basic auth before public exposure |
| ServiceAccount, RBAC | One identity per app, with only the permissions it needs (mostly none) |
| NetworkPolicy | **Built** (Minikube, PR #63, Entry 31): default deny, then only web→api, checker→api, checker→Mailpit, api→PostgreSQL and init-db→PostgreSQL (container ports), plus DNS; everything else is blocked. The Ingress controller will need its own rule to web |
| Probes | Liveness → `/health`, readiness → `/ready` |
| Requests and limits | Every container gets a fair, capped share of CPU and memory |
| HPA | web/api scale on CPU during a load-test drill (a household doesn't need it, so we'll say that honestly) |
| PodDisruptionBudget | Keeps at least one api Pod running while a node is drained |
| DaemonSet | Grafana Alloy on every node, collecting logs for Loki |
| Nodes, taints/tolerations, affinity | Multi-node Minikube: PostgreSQL pinned to a "data" node, web replicas spread across nodes |

## 8. Security and privacy (planned)

- No user accounts in v1. The grocery list is still personal, so access is restricted.
- **Before any internet exposure:** TLS + basic authentication at the Ingress/Gateway.
- **One deliberate public exception (decided 2026-11-24):** the landing page at `/` and its files under `/static`
  are reachable without basic auth. The landing page shows only hard-coded sample items and never calls the api
  (a test proves it renders with the api down), so it cannot reveal the household's list. The app lives under `/app`
  and stays behind basic auth. The Ingress routes only `/` (exact), `/static` (prefix) and `/app` (prefix);
  `/health` and `/ready` are not routed (probes reach the Pod directly), and any new path is unreachable until
  it is added on purpose.
- The landing page never mentions the morning email until reminders exist, and its date wording describes
  dates only (it never says whether food is safe to eat).
- Secrets live in AWS Systems Manager Parameter Store (SecureString, encrypted with KMS) and are synced into
  Kubernetes by External Secrets Operator, which copies the stored value on each `refreshInterval` (it syncs; it does
  not rotate). Reloader restarts Pods when the Kubernetes Secret changes. The parameters and any customer-managed
  KMS key will be managed outside the disposable k3s stack, so the secrets remain readable after `terraform destroy`.
  Secrets are never baked into images and never committed.
  Decided 2026-12-17 (Entry 26). OpenBao on Minikube follows after v1.0.0 as a learning comparison.
- Hardened images: pinned base image digest, hash-locked dependencies, non-root user, small image.
- NetworkPolicies limit who can talk to whom.

## 9. Delivery pipeline (CHECK to SHIP built for the api and web; manifests validated)

**Check → Build → Prove → Scan → Ship.** Like a food factory: inspect the ingredients,
cook, taste, get QC release, dispatch. Each stage is a gate; a failure stops everything after it.

| # | Stage | Factory version | What it does | What it catches | Status |
|---|---|---|---|---|---|
| 1 | CHECK | Incoming raw-material inspection | One job, `checks`, with steps in order: lint + format check (Ruff), unit tests (pytest), code scan (bandit), source scan (Trivy `fs`: vulnerable packages + secrets) | Messy or broken code, wrong logic, risky Python patterns, vulnerable runtime packages, committed secrets | **Built** for the api (PR #4, #5) and web (job `web-checks`, PR #26; Trivy `fs` already covers `web/requirements.txt`) |
| 2 | BUILD | Production | Build the Docker image for web, api and expiry-checker, tagged with the commit SHA | Dockerfile errors, missing dependencies | **Built** for the api (PR #7), web (PR #28) and expiry-checker (PR #60) |
| 3 | PROVE | Taste test on the line | Start the container and call `/health` (the checker runs a dry run) | An image that builds but won't start | **Built** for the api (PR #7), web (PR #28, with throwaway `SECRET_KEY` and `API_URL`) and expiry-checker (PR #60: time zone data loads, and with no settings it stops with exactly `API_URL is not set`) |
| 4 | SCAN | QC release testing | Trivy image scan: fail on fixable HIGH/CRITICAL, report everything | Vulnerabilities and secrets in the base image, OS packages and Python packages | **Built** for the api (PR #7), web (PR #28) and expiry-checker (PR #60) |
| 5 | SHIP | Dispatch | Push to Docker Hub tagged with the git SHA, **only on `main`** | Nothing new: it only releases what passed every gate. A token in the `main`-only environment `dockerhub` | **Built** for the api (PR #10), web (job `ship-web`, PR #30) and expiry-checker (job `ship-checker`, PR #60) |

```
Built today (.github/workflows/ci.yml, nine jobs):

job "manifest-checks" (every push and PR):
  download kubeconform v0.8.0 (HTTPS only) → check its SHA-256
  → kubeconform -strict, Kubernetes 1.36.4, every file in deploy/k8s/

job "repo-scan" (every push and PR, whatever changed):
  Trivy fs (pinned by digest): vulnerable packages and secrets in the whole repo → fail on findings

job "changes" (every push and PR):
  list the changed files → one answer per folder: api, web, expiry-checker (true / false)
  run everything when unsure: comparison unavailable (e.g. a new branch) or .github/workflows/ changed
  api=false → "checks" and "ship" are skipped; web=false → "web-checks" and "ship-web" are skipped
  docs-only changes (docs/, README.md, .gitignore) run only "changes", "manifest-checks" and "repo-scan"
  expiry-checker=false → "checker-checks" is skipped

job "checker-checks" (needs: changes):
  Ruff lint → Ruff format → pytest
  → build checker image (tag = commit SHA) → prove it starts: time zone data loads, and with no settings
    it stops with exactly "API_URL is not set" (a missing module also exits 1, so the message is checked)
  → docker save → Trivy image: full report → Trivy image: gate
  → (main only) hand checker-image.tar to the ship-checker job as an artifact (kept 1 day)

job "checks" (needs: changes):
push (any branch) / PR → Ruff lint → Ruff format → pytest → bandit
  → build api image (tag = commit SHA) → start it, call /health
  → docker save → Trivy image: full report → Trivy image: gate
  → (main only) hand image.tar to the ship job as an artifact (kept 1 day)
  → show container logs (always)
                          (a failed step stops the steps after it)

job "ship" (push to main only, needs: checks + manifest-checks + repo-scan, environment: dockerhub):
  download image.tar → docker load → tag samayohub/freshtrack-api:<commit SHA>
  → docker login (token via stdin) → docker push → docker logout (always)

job "web-checks" (needs: changes; runs alongside "checks", no secrets, no database):
  Ruff lint → Ruff format → pytest (fake api) → bandit
  → build web image (tag = commit SHA) → start it with throwaway SECRET_KEY / API_URL, call /health
  → docker save → Trivy image: full report → Trivy image: gate
  → (main only) hand web-image.tar to the ship-web job as an artifact (kept 1 day)
  → show container logs (always)

job "ship-web" (push to main only, needs: web-checks + manifest-checks + repo-scan, environment: dockerhub):
  download web-image.tar → docker load → tag samayohub/freshtrack-web:<commit SHA>
  → docker login (token via stdin) → docker push → docker logout (always)

job "ship-checker" (push to main only, needs: checker-checks + manifest-checks + repo-scan, environment: dockerhub):
  download checker-image.tar → docker load → tag samayohub/freshtrack-checker:<commit SHA>
  → docker login (token via stdin) → docker push → docker logout (always)
SonarCloud runs alongside through Automatic Analysis (its GitHub app, not ci.yml).
Its quality gate must pass before merge.
```

**What the pipeline does not cover yet (honest limits)**
- Per-folder change detection (branch `ci/per-folder-path-filters`, 2026-12-17): each image job runs only when its own
  folder changes, so `main` no longer publishes new api or web images for docs-only or other-app changes.
  Verified on GitHub: docs-only PR run 50206838775 skipped both image jobs and ran "repo-scan".
  Pending: a web-only run must run "repo-scan" and "web-checks", but not "checks".
  Verified on GitHub: checker-only PR runs (#53–#56, e.g. 50423516398) ran "repo-scan" and "checker-checks" and skipped "checks" and "web-checks" (Entry 28).
  This replaces the manifest-only rule (PR #38). Decision update (2026-12-17): per-folder detection moved before v1.0.0;
  still one workflow with explicit jobs, because it is easiest to read and explain. A reusable workflow stays a later option.
- `manifest-checks` and `repo-scan` run on every push: `ship`, `ship-web` and `ship-checker` need both, and a skipped need
  would skip them too.
- The whole-repo Trivy scan used to be a step inside the api job. Per-folder filtering would have skipped it for web,
  checker and docs changes, so it became its own always-running job (found in review of PR #49).
- GitHub reports a job skipped by its `if:` as "Success", even when it is a required check
  ([GitHub docs](https://docs.github.com/en/actions/how-tos/write-workflows/choose-when-workflows-run/control-jobs-with-conditions)).
  That is why `changes` runs everything when unsure, and why a typo in an output name (always "skipped") must be caught
  by reading the "Detect which parts changed" log on the first run.
- The same Trivy image pin appears seven times in `ci.yml` (once in `repo-scan`, twice in each image job); an upgrade
  must change all seven.
- Fixable vulnerabilities, decided 2026-12-09 (Entry 22), in four layers:
  1. Each build runs `apt-get upgrade`, so every Debian fix published so far is in the image (**Built**, replacing the
     hand-written package pins of Entries 11 and 19). Trade-off: builds are not byte-for-byte reproducible; deploys use the scanned digest.
  2. Dependabot opens weekly PRs for the base image digest, Python lock files and Actions SHAs, with a cooldown (Planned).
  3. A weekly scheduled Trivy re-scan of the image digests in `deploy/k8s/`, to notice fixes released after the last build (Planned).
  4. A written fix deadline (CRITICAL within 2 days, HIGH within 7) and `.trivyignore` entries with an expiry date
     for accepted risks (Planned).
- An image only gets new fixes when it is rebuilt. Until the weekly re-scan exists, a fix published after the last
  build is not noticed until the next code change.
- Trivy `fs` reads the runtime lock files (`api/requirements.txt`, `web/requirements.txt`) but not the
  `requirements-dev.txt` files (pytest, Ruff, bandit). Dev tools never go into an image; the expiry-checker image has
  no Python packages at all (standard library only).
- Trivy `fs` scans files as they are now, not old commits. Git history secret scanning (gitleaks) is not in place.
- Kubernetes YAML is checked against the API schemas (kubeconform: wrong fields, wrong types). Misconfiguration scanning
  (risky settings in a Dockerfile or a valid manifest, for example a container running as root) and YAML linting are not on yet.
- The checker's smoke test proves the image starts (time zone data, every module copied), not that it can reach the api
  or a mail server. That was proven in the cluster with a Job created from the CronJob (Entries 30 and 31).
- `manifest-checks` downloads its schemas from GitHub on every run, so a download failure can fail it even when every
  manifest is valid (seen once, 2026-12-28: `Invalid: 0, Errors: 2`, passed on re-run). Follow-up: keep or cache the schemas.
- SonarCloud is a required check that runs outside `ci.yml`. If it misses a PR event, the check waits forever and the
  merge stays blocked (seen on PR #57); a new real commit re-triggers it. The required check is never bypassed.
- The image gate ignores HIGH/CRITICAL vulnerabilities with no fix yet; they still ship and are listed in the full report.

**Triggers:** every push to any branch, and every pull request. Once a PR is open,
each push runs CI twice (`push` and `pull_request`); accepted because a run takes about 40 seconds.

**Security**
- Workflow token is read-only (`permissions: contents: read`); checkout keeps no Git token (`persist-credentials: false`).
- Every action is pinned to a full commit SHA, verified against its real release tag.
- Trivy runs from its official image pinned by digest, not through `trivy-action` (its tags were hijacked in March 2026).
- Python packages install only as wheels and only if their hashes match the lock file
  (`--only-binary :all: --require-hashes`).
- The Docker Hub token (Read & Write, 90-day expiry) is a secret in the GitHub environment `dockerhub`,
  which only the `main` branch may use. Feature branches and pull requests never see it.
  The username is an environment variable (not sensitive). Login uses `docker login --password-stdin`, not a third-party action.
- The image is scanned before it is pushed: `ship` needs `checks` (and `ship-web` needs `web-checks`), so a vulnerable image
  never reaches the registry. Both also need `manifest-checks`: nothing ships from a commit with invalid manifests.
- kubeconform is downloaded over HTTPS only and checked against a SHA-256 written in the workflow before it runs.
- The image that ships is the exact file that was scanned (passed as an artifact), not a rebuild.
- Tags are the commit SHA only, never `latest`, so every published image traces back to one commit.
- The `main` branch is protected by the ruleset `protect-main`: pull request required (squash only, 0 approvals
  because I work alone), `checks`, `web-checks`, `checker-checks` and `SonarCloud Code Analysis` must pass, branch must be up to date,
  no force push, no deletion, empty bypass list. Tested: a direct push was rejected (GH013).
- Trivy reads the image as a read-only tar file (`docker save`), never through the Docker socket.
- The api image runs as non-root user 10001, the web image as 10002 and the expiry-checker image as 10001, all from the same
  base image pinned by digest. The checker CronJob also runs with a read-only root filesystem.

**Speed**
- Branch and PR runs: about 50 seconds (`checks` only). A `main` run with SHIP: about 1 min 22 s
  (run `40141996431`: `checks` 49 s, `ship` 26 s, plus the artifact hand-off).
- Latest full `main` run with both images: about 2 minutes (run `47460900527`, all six jobs).
  A manifest-only `main` run: 15 seconds (run `47465507816`; image jobs skipped).
- First `main` run with all nine jobs (three images shipped, because `ci.yml` changed): 1 min 48 s (run `51654606146`, PR #60).
- Earlier, before SHIP: about 40 seconds (run `38953043940`). The two image-scan steps share one
  Trivy database download (`--cache-dir`); no other caches are used.
- `timeout-minutes: 10` on each job. `concurrency` cancels outdated pull request runs; runs on `main` are never cancelled.
- Decided at BUILD: one job for now, so the image built in one step is still there for the next steps.
  Decided at SHIP: a separate `ship` job, so the token lives only in a `main`-only job; the image reaches it as an artifact.
  Decided for web (PR #26): its own job `web-checks` in the same workflow, so it inherits the read-only token and
  gets its own result; it is a required check in the ruleset. A matrix or reusable workflow is reconsidered when
  web and expiry-checker get images.

**Limits (what CI does not catch):** logic with no test, wrong settings inside the
cluster, and runtime failures such as the database being down. Probes, Argo CD and monitoring cover those.

**Deploy (CD):** CI pushes the image. The new tag is written into Git (method to be chosen),
and Argo CD sees the change and syncs the cluster. In short: CI pushes, GitOps pulls.

## 10. Observability (planned)

Prometheus (metrics), Grafana (dashboards), Loki + Grafana Alloy (logs),
Alertmanager (alerts). A first useful alert: "the morning reminder Job failed."

## 11. Tools and their alternatives

| Role | We use | Alternative |
|---|---|---|
| Source control | Git + GitHub | GitLab |
| CI/CD | GitHub Actions | GitLab CI, Jenkins |
| Code quality | Ruff + SonarCloud | SonarQube Community |
| Python code security scan | bandit | Semgrep |
| Source scan (packages + secrets) | Trivy `fs` | pip-audit + gitleaks |
| Image scan | Trivy | Grype |
| Registry | Docker Hub | Harbor |
| Local cluster | Minikube | kind |
| Cloud cluster | k3s on AWS EC2 | EKS |
| Cloud infrastructure | Terraform | OpenTofu |
| Server configuration | Ansible | cloud-init |
| Packaging | Helm | Kustomize |
| GitOps | Argo CD | Flux |
| Secrets | AWS Parameter Store + KMS + External Secrets Operator + Reloader | OpenBao/Vault, Sealed Secrets, SOPS |
| Monitoring | Prometheus, Grafana, Loki, Alloy, Alertmanager | VictoriaMetrics |

Versions are chosen when each tool is introduced, after checking its official docs.

## 12. Open decisions

| # | Question | Current proposal |
|---|---|---|
| 1 | Does expiry-checker read the database directly, or ask the api? | **Decided (2026-10-09):** it asks the api. Only the api touches the database, so the "due within 3 days" rule lives in one place |
| 2 | Ingress or Gateway API? | Decide at the networking stage after checking current docs (community ingress-nginx is retired) |
| 3 | Trial email: Amazon SES sandbox or Gmail App Password? | Decide before the AWS trial |
| 4 | Morning email time | **Decided (2026-12-15):** 07:00 America/Toronto (`0 7 * * *`), see Flow B |
| 5 | Send an email on days with nothing due? | **Decided (2026-12-15):** no email. The Job always logs a summary line such as "0 items due, no email sent". A daily "all clear" heartbeat was considered and rejected to avoid ignorable email; failed runs will be caught by Alertmanager later |
| 6 | Label wording: "expiry" vs Canada's "expiration date" | **Decided (2026-10-09):** "Expiration date" (stored as `expiration`) |

## 13. Future: multi-household (not in v1)

**Status: Future.** Nothing in this section is planned for v1.0.0, and section 2 still lists
multiple households and accounts as out of scope. It records how FreshTrack would grow if more
households ever used it.

**Why it is deferred (decided 2026-12-15):** v1 has one real user, Samson's household, and the
goal of this release is a working, well-documented portfolio project. Building accounts for users
who do not exist would add moving parts without a real need. A plan to wipe the database and add
`user_id` now was considered and rejected for the same reason.

### What would change

| Area | Change |
|---|---|
| Data model | New `users` table (`id`, unique `email`, `display_name`, `reminders_enabled`, `created_at`, plus an identity-provider subject ID). `items.user_id` becomes NOT NULL with a foreign key to `users(id)` and an index; the active-list index becomes `(user_id, label_date, id)` |
| api | One small `current_user_id()` function. Every items query is scoped to it; an item belonging to someone else returns 404, never its data. Adding login then changes only this function |
| Login | Keycloak, self-hosted (OpenID Connect). No licence fee, but it needs its own database, memory and patching. Alternative: Amazon Cognito, fully managed and billed per user |
| Reminders | One email per user, sent only to the owner of the items, only if `reminders_enabled` is true. The household address moves from config to the `users` table |
| Schema changes | `api/schema.sql` uses `CREATE TABLE IF NOT EXISTS`, which never changes an existing table. Real data would need versioned migrations (Flyway, run by a Kubernetes Job before each deploy) instead of rebuilding the database |

### Before inviting anyone outside the household

- [ ] Migrations in place; from then on the database is never wiped.
- [ ] Separate database users: a migrator (changes tables, used only by the migration Job) and an app user (reads and writes rows only).
- [ ] Login working through `current_user_id()`.
- [ ] Two-account isolation test: user A cannot see, change or get reminders for user B's items, even by guessing IDs.
- [ ] Backup and restore tested on the real database.
- [ ] Testers told what data is stored and what happens to it after the trial.
- [ ] TLS and authentication at the edge (already required before any public exposure).
