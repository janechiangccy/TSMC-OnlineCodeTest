# Online Code Test

An online coding-assessment platform, built as the final project for NTHU's Cloud Native course.
Candidates submit Python / C++ code; the backend queues each submission, runs it inside an
isolated judge sandbox, and returns a verdict.

> ## About this fork
>
> The original project was a **team** final project for NTHU's Cloud Native course — see
> [Roles](#roles) for who built what. This fork is maintained by me (Jane Chiang /
> [@janechiangccy](https://github.com/janechiangccy)) as a personal exercise in taking the whole
> system to **AWS**: EKS, RDS, ElastiCache, ECR, S3, Terraform, and GitHub Actions CI/CD.
>
> The cloud migration is entirely my own work. The backend, worker, and sandbox modules were
> built collaboratively by the original team. The migration plan lives in
> [`docs/cloud-migration-plan.md`](docs/cloud-migration-plan.md).
>
> 📊 **Architecture walkthrough (slides):**
> [**English — download PPTX**](docs/slides-eks-architecture-en.pptx) ·
> [English source](docs/slides-eks-architecture-en.md) ·
> [中文](docs/slides-eks-architecture.md)
> — a recruiter-friendly deck on the k3s → EKS migration and the engineering decisions behind it.

## Architecture

### Cloud deployment (current — Phase 3: EKS)

The frontend is a static SPA on Cloudflare Pages. A Pages Function reverse-proxies `/api/*` into
an AWS Network Load Balancer, which fronts the `backend` Deployment on EKS. Stateful dependencies
are fully managed (RDS, ElastiCache, S3), so no database runs inside the cluster.

Judging is the interesting part: `judge-worker` pulls submissions off a Redis queue and spawns one
**Kubernetes Job per submission** via the Jobs API. Each sandbox Pod is pinned to a `judge`
namespace and covered by a deny-all NetworkPolicy, so untrusted candidate code has no network
access at all — inbound or outbound.

```mermaid
flowchart TB
    browser["🌐 Browser"]
    pages["Cloudflare Pages<br/><i>static SPA + Pages Function</i>"]
    nlb["AWS NLB<br/><i>type: LoadBalancer</i>"]

    browser -- "HTTPS" --> pages
    pages -- "proxies /api/* (HTTP)" --> nlb

    subgraph eks["Amazon EKS (us-east-1)"]
        direction TB

        subgraph nsdefault["namespace: default"]
            backend["<b>backend</b> — FastAPI<br/>startup /health · readiness /readyz<br/>HPA: CPU 50%, 1→5 replicas"]
        end

        subgraph nsjudge["namespace: judge"]
            worker["<b>judge-worker</b><br/>heartbeat exec liveness"]
            sandbox["sandbox Job (per submission)<br/><i>sandbox-python / sandbox-cpp</i><br/>🔒 NetworkPolicy: deny all ingress+egress"]
            worker -- "creates Job<br/>(RBAC-scoped SA)" --> sandbox
        end
    end

    subgraph managed["Managed AWS services"]
        rds[("Amazon RDS<br/>PostgreSQL")]
        redis[("Amazon ElastiCache<br/>Redis — job queue")]
        s3[("Amazon S3<br/>submission source")]
        ecr[("Amazon ECR<br/>container images")]
    end

    cd["GitHub Actions CD<br/><i>push to main</i>"]
    k3s["EC2 + k3s<br/><i>retired after Phase 3</i>"]

    nlb --> backend
    backend -- "enqueue submission" --> redis
    worker -- "BLMOVE (pull)" --> redis
    sandbox -. "verdict via Job status + logs" .-> worker
    worker -- "POST /internal/judge-callback" --> backend
    backend --> rds
    backend --> s3
    eks -. "pulls images (node IAM role)" .-> ecr
    cd -- "⚠️ still SCPs an image tarball here —<br/>never repointed at EKS" --> k3s

    classDef stale stroke-dasharray:5 5,opacity:0.6
    class k3s stale
```

### Local development (docker-compose)

The same application code runs locally against containerised dependencies. MinIO stands in for S3,
and the worker spawns sandboxes with `docker run` instead of Kubernetes Jobs — the spawner is
chosen at runtime by a factory (`SANDBOX_RUNTIME=docker|k8s`), so no application code changes
between local and cloud.

```mermaid
flowchart LR
    b["Browser"] --> f["frontend (nginx)"] --> be["backend<br/>FastAPI"]
    be --> pg[("PostgreSQL")]
    be --> minio[("MinIO<br/><i>S3-compatible</i>")]
    be --> q{{"Redis queue"}}
    q -- "submissions:pending" --> jw["judge-worker"] -- "docker run" --> sb["sandbox:python<br/>sandbox:cpp"]
    q -- "messages:email" --> ew["email-worker"] --> mh["MailHog<br/>:8025"]
    be -. "JSON logs" .-> promtail["Promtail"] --> loki[("Loki")] --> graf["Grafana :3001"]
    be -. "/metrics" .-> prom[("Prometheus")] --> graf
```

### How a submission flows

1. The candidate submits code. `backend` uploads the source to S3 and writes a `Submission` row to
   RDS holding the permanent `s3://` URI.
2. `backend` pushes the submission ID onto the Redis queue and immediately returns `PENDING` — the
   HTTP request never blocks on judging.
3. `judge-worker` pulls the ID (`BLMOVE`), fetches the source via a pre-signed S3 GET URL, and
   creates a sandbox Job.
4. The sandbox runs each test case under CPU / memory / wall-clock limits with no network access,
   then exits.
5. `judge-worker` reads the verdict from the Job's status and logs, then calls back to
   `POST /internal/judge-callback` (authenticated with a shared `WORKER_SECRET` header).
6. `backend` persists the verdict; the frontend polls until the status leaves `PENDING`.

### Cloud migration phases

| Phase | What changed | Status |
|---|---|---|
| 1 | Lift the compose stack onto single-node **k3s on EC2**; images to ECR; submission source and `pg_dump` backups to S3; GitHub Actions CD | ✅ Done |
| 1.5 | `judge-worker` spawns sandboxes through the **Kubernetes Jobs API** instead of mounting `docker.sock` (Docker-out-of-Docker), scoped by RBAC and a deny-all NetworkPolicy | ✅ Done |
| 2 | Move the data tier to **managed services**: in-cluster Postgres StatefulSet → **RDS**, in-cluster Redis → **ElastiCache**. The `pg_dump` CronJob was removed in favour of RDS automated backups | ✅ Done |
| 3 | **k3s → EKS** (multi-node, Terraform-provisioned), public entry via **NLB** instead of NodePort | ✅ Done |
| 3 (probes / HPA) | Deep readiness `/readyz`, `judge-worker` heartbeat liveness, and a **HorizontalPodAutoscaler** (CPU 50%, 1→5 replicas) | ✅ Done |
| 2.5 | IRSA instead of long-lived AWS credentials in a Secret; OIDC for CI; Ingress + TLS | 📋 Planned |

### Health checks and autoscaling

Liveness and readiness deliberately probe **different** endpoints, because they answer different
questions:

- **`/health` (shallow)** — used by `startupProbe` and `livenessProbe`. It only asks "is this
  process alive?". The startup probe allows ~150s for Alembic migrations to finish before liveness
  can kill anything.
- **`/readyz` (deep)** — used by `readinessProbe`. It pings Postgres (a *hard* dependency — failure
  returns 503) and Redis (a *soft* dependency — reported but non-fatal). When RDS becomes
  unreachable the Pod drops out of the Service endpoints and stops receiving traffic, but is **not
  restarted**; it rejoins automatically once the dependency recovers.

Pointing liveness at the deep check instead would be actively harmful: a brief RDS blip would
restart every backend Pod at once, turning a recoverable dependency hiccup into a self-inflicted
outage.

`judge-worker` has no HTTP port, so it can't use `httpGet`. Its liveness is an `exec` probe that
checks the freshness of a heartbeat file the worker touches on every loop iteration and every test
case. The staleness threshold (30s) is deliberately larger than the longest possible single test
case (`time_limit + 2s`) so that a slow-but-healthy judgement is never mistaken for a hung process.
It has no readiness probe — it receives no inbound traffic, and its pull-based `BLMOVE` loop is
inherently self-throttling.

The HPA scales `backend` on CPU utilisation (target 50% of requests, 1→5 replicas). `replicas` is
intentionally omitted from the Deployment: leaving it in would make every `kubectl apply` reset the
count and fight the HPA.

## Trade-offs made, and why

Delivered under a tight schedule and the constraints of an AWS Academy Learner Lab account. Every
compromise below is documented with its cause and its exit path rather than hidden.

| Trade-off | Why | Next step |
|---|---|---|
| **CD still deploys to the retired k3s host.** `cd-backend.yml` SCPs a Docker image tarball to EC2 and imports it into k3s' containerd — it was never repointed after the EKS migration | The EKS cut-over was done by hand; rewiring CD needs registry-push credentials that expire every Learner Lab session | Push to ECR from CI (via OIDC) and `kubectl rollout` against EKS |
| The `/api` hop from the Pages Function to the NLB is **plaintext HTTP** | No custom domain → no Cloudflare Named Tunnel; a Function's `fetch()` cannot dial a bare IP (CF error 1003) | Ingress (ALB) + ACM certificate + Route53, or a Cloudflare Named Tunnel |
| AWS STS **temporary credentials stored in a Kubernetes Secret**, refreshed by hand | Learner Lab does not permit IRSA; session credentials expire | IRSA per ServiceAccount, so Pods mint short-lived credentials themselves |
| GitHub Actions authenticates to EC2 with a **static SSH key** | Learner Lab offers no stable OIDC provider | GitHub OIDC + `sts:AssumeRoleWithWebIdentity` |
| Backend image tags are pinned by hand in `k8s/backend.yaml` | No image-promotion pipeline yet | Kustomize overlays, or a GitOps controller (Argo CD / Flux) |
| Cluster autoscaling stops at the **Pod** level (HPA); the node group is a fixed size | Learner Lab caps concurrent instances | Cluster Autoscaler or Karpenter |
| No Ingress controller; `backend` is exposed by a `LoadBalancer` Service | One service to expose, so an Ingress bought nothing | An Ingress becomes worthwhile once a second service is exposed |
| `email-worker` and the Grafana / Loki / Prometheus stack run **only in compose**, not on EKS | Observability was scoped to local development | Managed Prometheus + Grafana, or a `kube-prometheus-stack` install |

## Repository layout

| Path | Contents |
|---|---|
| `backend/` | FastAPI application, Alembic migrations, pytest suite |
| `judge-worker/` | Queue consumer; `docker` and `k8s` sandbox spawners behind one factory |
| `judge-sandbox/` | Sandbox images (`python`, `cpp`) and their entrypoints |
| `frontend/` | React SPA (Vite) and the Cloudflare Pages Function that proxies `/api` |
| `email-worker/` | Consumes the `messages:email` queue and sends via SMTP |
| `k8s/` | Kubernetes manifests: Deployments, Services, RBAC, NetworkPolicy, HPA |
| `terraform/` | IaC for VPC, EKS, node group, ECR, S3, IAM |
| `infrastructure/` | Grafana dashboards and provisioning |
| `scripts/e2e/` | Playwright end-to-end tests |
| `docs/` | Cloud migration plan, architecture diagrams, testing glossary |

## Roles

- **A. Sandbox & Compute + D. Platform & Observability** — jane
- **B. Backend + C. Worker / Queue** — [Shuan0402](https://github.com/Shuan0402)
- **Cloud migration (this fork)** — jane

## Local development

Requires Docker Desktop, or Docker Engine + Compose v2 on Linux.

> **Windows users — read this first.** Git on Windows may check out shell scripts with CRLF line
> endings, which the Linux shell inside the sandbox images cannot parse. `entrypoint.sh` then fails
> and *every* C++ or Python submission comes back as **RE (Runtime Error)**.
>
> 1. Stop Git from rewriting line endings:
>    ```bash
>    git config --global core.autocrlf false
>    ```
> 2. Convert the affected scripts back to LF (set the encoding to `LF` in your editor, or run):
>    ```bash
>    python -c "for f in ['judge-sandbox/images/cpp/entrypoint.sh', 'judge-sandbox/tests/run.sh', 'scripts/e2e/helpers/verify-password-hash.sh']: content = open(f, 'rb').read().replace(b'\r\n', b'\n'); open(f, 'wb').write(content)"
>    ```
> 3. Rebuild the sandbox images — `--no-cache` is mandatory, or the stale CRLF layer is reused:
>    ```bash
>    docker build --no-cache -t sandbox:cpp judge-sandbox/images/cpp
>    ```

### First-time setup

```bash
cp .env.example .env                                              # fill in JWT_SECRET, etc.
docker build -t sandbox:python judge-sandbox/images/python
docker build -t sandbox:cpp    judge-sandbox/images/cpp
```

### Running the stack

```bash
docker compose up -d                          # backend + pg + redis + workers
curl http://localhost:8000/health             # → {"status":"ok"}
docker compose logs -f backend                # debug
docker compose restart backend                # after a code change
docker compose up -d --build backend          # after editing requirements.txt
docker compose down [-v]                      # stop (-v also drops the database)
```

### Database initialisation and seeding

On first start — or after `docker compose down -v` wipes the volume — the database needs to be
recreated and seeded.

1. **Schema and default accounts.** `backend` runs `python app/db/init_db.py` on startup, which
   creates the tables and the built-in test accounts (`admin@nthu.edu.tw` / `password123`, etc.).

2. **Demo data**, for manual testing — creates `demo_candidate`, `demo_questioner`, and the sample
   problem *兩數相加 (demo)*:
   ```bash
   docker compose exec backend python -m app.scripts.seed_demo_scenarios
   ```

3. **E2E fixtures**, required by the Playwright suites:
   ```bash
   docker compose exec backend python -m app.scripts.seed_e2e_candidate
   docker compose exec backend python -m app.scripts.seed_e2e_interviewer
   ```

### Development vs. production builds

The backend image is environment-aware: production stays minimal and hardened, while local and CI
builds additionally install development tooling such as `pytest`.

- Runtime dependencies (frameworks, drivers) → `backend/requirements.txt`
- Development-only dependencies (tests, linters) → `backend/requirements-dev.txt`

```bash
# build the backend image with dev dependencies included
docker build --build-arg BUILD_ENV=development -t backend:dev ./backend

docker compose down && docker compose up -d

docker compose exec backend pytest            # run the unit tests
```

### Observability and logs

Grafana is provisioned automatically — `docker compose up -d` wires up the data sources and mounts
the dashboards.

- **Grafana**: <http://localhost:3001> (default `admin` / `admin`, or `GRAFANA_PASSWORD` from `.env`)
- **Dashboards** → *Online Code Test - FastAPI Backend Matrix*: request rate and P95 latency.
- **Explore** → switch the data source to **Loki** and query `{service="backend"}` to tail the
  backend's structured JSON logs without touching a terminal.

### Testing the sandbox directly

The sandbox images are not part of the compose stack; run them by hand:

```bash
echo "print(2+2)" | docker run --rm -i sandbox:python   # 4
printf '#include <iostream>\nint main(){std::cout<<2+2;}\n' \
  | docker run --rm -i sandbox:cpp                       # 4
```

## License

[MIT](LICENSE).
