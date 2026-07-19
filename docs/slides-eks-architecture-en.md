---
marp: true
theme: default
paginate: true
size: 16:9
header: 'Online Code Test — Cloud-Native Architecture (EKS)'
style: |
  section {
    font-family: -apple-system, "Segoe UI", "PingFang TC", "Microsoft JhengHei", sans-serif;
    font-size: 22px;
  }
  h1 { color: #1e40af; font-size: 38px; }
  h2 { color: #1e3a8a; }
  h3 { color: #1e3a8a; font-size: 26px; }
  table { font-size: 18px; }
  th { background: #1e40af; color: #fff; }
  td, th { padding: 4px 10px; }
  code { background: #f1f5f9; padding: 1px 6px; border-radius: 3px; font-size: 18px; }
  pre { background: #1e293b; color: #e2e8f0; font-size: 15px; border-radius: 6px; }
  .green { color: #16a34a; font-weight: bold; }
  .accent { color: #ea580c; font-weight: bold; }
  .muted { color: #64748b; }
  .big { font-size: 56px; font-weight: bold; color: #ea580c; }
  .quote {
    border-left: 4px solid #1e40af;
    padding-left: 16px;
    color: #475569;
    font-style: italic;
  }
  .pill {
    display: inline-block;
    background: #dbeafe;
    color: #1e40af;
    font-size: 15px;
    padding: 3px 12px;
    border-radius: 12px;
    font-weight: bold;
    margin: 4px 0;
  }
---

# Online Code Test
## A Cloud-Native Coding-Exam Platform on Amazon EKS

<span class="pill">Amazon EKS</span> <span class="pill">RDS</span> <span class="pill">ElastiCache</span> <span class="pill">S3 / ECR</span> <span class="pill">Terraform</span> <span class="pill">HPA</span> <span class="pill">GitHub Actions</span>

<span class="muted">FastAPI backend · Kubernetes-Jobs judge worker · React SPA — migrated single-node k3s → managed EKS</span>

---

## What it is

A platform for running **timed coding exams**: candidates submit code, an isolated sandbox judges it against test cases, and interviewers review the results.

- **FastAPI** backend (REST API, auth, exam lifecycle)
- **judge-worker** — pulls submissions off a queue and runs each in a locked-down sandbox
- **React SPA** frontend on Cloudflare Pages
- Roles: Candidate · Questioner · Interviewer · Admin

<span class="muted">This deck focuses on the infrastructure story: how it moved from a single EC2 box to a managed, auto-scaling EKS platform — and the engineering decisions behind each step.</span>

---

## Current architecture (EKS)

```
🌐 Browser ──HTTPS──▶ Cloudflare Pages (static SPA + Function)
                          │  proxies /api/* (HTTP)
                          ▼
                    AWS NLB  (Service type=LoadBalancer)
                          │
   ┌──────────────────────┼────────  Amazon EKS (us-east-1)  ──────────────┐
   │  namespace: default  ▼                                                 │
   │     backend (FastAPI)  ── startup/liveness: /health  readiness: /readyz│
   │        │  HPA: CPU 50%, 1→5 replicas                                    │
   │        │ enqueue                                                        │
   │  namespace: judge                                                       │
   │     judge-worker ──BLMOVE (pull)──▶ [Redis queue]                       │
   │        │ creates one K8s Job per submission                            │
   │        ▼                                                                │
   │     sandbox Job   🔒 NetworkPolicy: deny-all ingress + egress          │
   └────────────────────────────────────────────────────────────────────────┘
        backend ─▶ RDS (PostgreSQL)   ─▶ ElastiCache (Redis)   ─▶ S3 (source)
        EKS node ─(node IAM role)─▶ ECR (images)
```

<span class="muted">All stateful dependencies live outside the cluster → no database runs inside EKS.</span>

---

## k3s → EKS at a glance

| Aspect | Before (k3s on EC2) | Now (EKS) |
|---|---|---|
| Compute | **Self-hosted** single-node k3s on one EC2 | **Managed** control plane + managed node group (multi-AZ, 2 nodes) |
| Database | In-cluster Postgres **StatefulSet** | **Amazon RDS** (managed) |
| Queue / cache | In-cluster **Redis** pod | **Amazon ElastiCache** (managed) |
| Backups | `pg_dump` **CronJob** → S3 | **RDS automated backups** (CronJob removed) |
| Public entry | **NodePort** + CF proxy to EIP | **NLB** (`type: LoadBalancer`, opened by CCM) |
| Provisioning | Manual / scripts | **Terraform** IaC |
| Reliability | Basic | **Deep/shallow probes + HPA autoscaling** |

---

## Decision ① Compute: self-hosted → managed, multi-node

**Before** — one EC2 running k3s: control plane and workloads share a single box. Single point of failure; I own upgrades, etcd, node health.

**Now** — Amazon EKS:
- **Managed control plane** — AWS runs the API server / etcd / version upgrades
- **Managed node group** — 2× `t3.medium` across two AZs (1a / 1b)
- Node **IAM role carries ECR pull permission** → no `imagePullSecret` needed

<span class="accent">Payoff</span>: high availability across AZs, horizontal node scaling, and full cluster rebuilds with a single `terraform apply`.

---

## Decision ② Data tier: in-cluster → fully managed

**Before** — Postgres as a StatefulSet + PVC, Redis as a plain pod. Durability, backups, and failure recovery were **all mine to own**, and a pod reschedule put data at risk.

**Now**:
- **RDS (PostgreSQL)** — managed, automated backups, automatic failure recovery
- **ElastiCache (Redis)** — managed queue / cache

<div class="quote">
Move state out of the cluster → what's left inside is stateless pods.
Scaling, rebuilding, and upgrading no longer risk taking data down with them.
</div>

<span class="muted">Cost: cross-cluster networking to manage (SG rules for 5432 / 6379), and managed services bill continuously.</span>

---

## Decision ③ Public entry: NodePort → NLB

**Before** — backend exposed via **NodePort**; the Cloudflare Pages Function proxied to the EC2 **EIP**.

**Now** — backend Service is **`type: LoadBalancer`** with an NLB annotation:
- EKS's built-in **Cloud Controller Manager (CCM)** provisions an **NLB** using cluster permissions
- It auto-tags subnets and manages node NodePorts — **no Load Balancer Controller / IRSA required**

<span class="muted">Why not Ingress/ALB? The Learner Lab account blocks IRSA, and there's only one service to expose — an NLB was the pragmatic choice. Ingress earns its keep once a second service goes public.</span>

---

## Decision ④ Reliability: liveness vs readiness probe **different** endpoints

Liveness and readiness answer **different questions**, so they probe different endpoints:

| Probe | Endpoint | Depth | When a dependency fails |
|---|---|---|---|
| startup / liveness | `/health` | **Shallow** — is the process alive? | restart only if truly hung |
| readiness | `/readyz` | **Deep** — can it serve a real request? | RDS down → **leaves Service endpoints, is *not* restarted**; rejoins automatically on recovery |

<div class="quote">
Pointing liveness at the deep check would be actively harmful: one brief RDS blip
would restart every backend pod at once — turning a recoverable hiccup into a self-inflicted outage.
</div>

- **judge-worker** has no HTTP port → **exec liveness** on a heartbeat file (refreshed every loop / test case, 30s threshold); **no readiness** — pull-based `BLMOVE` is inherently self-throttling.

---

## Decision ⑤ Reliability: Horizontal Pod Autoscaler

`backend` auto-scales on **CPU utilisation**:

- Target **50%** of `requests.cpu`, range **1 → 5** replicas
- Scale up fast (window 0, +2 / 15s), scale down slow (stabilisation 60s, −1 / 30s)
- `replicas` **deliberately omitted** from the Deployment — leaving it in makes every `kubectl apply` fight the HPA
- Prerequisite: **metrics-server** for the `metrics.k8s.io` API

<span class="green">Load-tested end to end</span>: hammering `/auth/login` (argon2 is CPU-heavy) drove utilisation to **474%** → stepwise scale-up 1→3→5; after load stopped, a 60s stabilisation window then scaled back down to 1.

---

## Security: untrusted code runs with zero network

The judging model was the hardest part — it runs **arbitrary candidate code**:

- **One Kubernetes Job per submission** (via the Jobs API) — clean isolation, no shared process space
- Sandbox pinned to the **`judge` namespace** under a **deny-all NetworkPolicy** → **no ingress and no egress** for candidate code
- The worker's ServiceAccount is **RBAC-scoped** to only create Jobs in that namespace
- Each test case runs under CPU / memory / wall-clock limits, then the pod exits

<span class="muted">This model was built in the k3s era and carried over to EKS unchanged — the security boundary is the same, only the NetworkPolicy enforcement moved to the managed vpc-cni addon.</span>

---

## What stayed the same (built earlier, carried over)

| Component | Notes |
|---|---|
| **Judge model** | One **K8s Job** per submission (replaced Docker-out-of-Docker earlier) |
| **Sandbox isolation** | `judge` namespace + **deny-all NetworkPolicy** + RBAC-scoped SA |
| **Source storage** | Amazon **S3** (pre-signed URLs) |
| **Image registry** | Amazon **ECR** ×5 |
| **Frontend** | Cloudflare Pages (static SPA + Function proxy) |
| **CD** | GitHub Actions (triggered on push to `main`) |

<span class="muted">Same application code runs locally too: a runtime factory picks docker-run vs K8s-Jobs, and MinIO stands in for S3 — no code changes between local and cloud.</span>

---

## Infrastructure as Code & reproducibility

- **Terraform** manages the EKS cluster, node group, ECR, S3, and IAM (`terraform/*.tf`)
- Existing ECR / S3 brought under management with `terraform import` — plan converges to "add EKS only"
- **`scripts/eks-reattach.sh`** — one idempotent script to re-attach the workload after a rebuild: kubeconfig → SG rules → secrets → vpc-cni NetworkPolicy → apply → print NLB

<span class="accent">Result</span>: after any shutdown, the whole environment comes back with `terraform apply` + one script.

---

## Trade-offs — stated honestly, each with an exit path

| Trade-off | Why | Next step |
|---|---|---|
| CD still deploys to the **retired k3s host** | EKS cut-over was manual; CD wasn't rewired | Push to ECR from CI, `kubectl rollout` to EKS |
| The `/api` hop is **plaintext HTTP** | No custom domain → no CF Named Tunnel | Ingress (ALB) + ACM cert, or Named Tunnel |
| AWS creds in a **K8s Secret**, refreshed by hand | Learner Lab forbids IRSA | IRSA per ServiceAccount (short-lived creds) |
| Node group is a **fixed size** | Lab caps concurrent instances | Cluster Autoscaler / Karpenter |
| Observability stack runs only in compose | Scoped to local dev | `kube-prometheus-stack` on EKS |

<span class="muted">Every compromise is documented with its cause — a constraint of the AWS Academy Learner Lab, not an oversight.</span>

---

## Roadmap

- **Worker HPA (KEDA)** — the worker is pull-based, so CPU is the wrong signal; scale on **Redis queue length** with **scale-to-zero** (zero workers when idle)
- **Data-tier scaling** — evaluate **Aurora** (Serverless v2 capacity autoscaling / read-replica autoscaling)
- **IRSA + OIDC** — remove long-lived credentials and the static SSH key
- **Ingress + TLS** — once a second service needs public exposure

---

## Summary — skills demonstrated

<div class="quote">
Migrating k3s → EKS isn't "swapping one Kubernetes for another" —
it's handing state and operational burden to managed services so the cluster runs stateless workloads.
</div>

- **Kubernetes**: Deployments, Jobs, HPA, probes, RBAC, NetworkPolicy, namespaces
- **AWS**: EKS, RDS, ElastiCache, S3, ECR, NLB, IAM, VPC/SG
- **IaC & CI/CD**: Terraform (with `import`), GitHub Actions, idempotent rebuild scripting
- **Reliability engineering**: shallow/deep health checks, autoscaling proven under load, fail-safe dependency handling
- **Security**: zero-network sandboxing for untrusted code, least-privilege RBAC

<span class="accent">Thank you — happy to dive into any decision in depth.</span>
