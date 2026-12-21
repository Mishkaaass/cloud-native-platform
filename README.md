<div align="center">

<img src="docs/media/platform-hero.svg" width="100%" alt="Dispatch Cloud-Native Platform — conceptual animated architecture">

# Cloud-Native Platform

**Dispatch — a live Kubernetes platform engineering lab**

Operate the cluster, not just the application. Real Pods, measured autoscaling, external secrets, isolated networks, progressive delivery and recoverable releases.

![Kubernetes](https://img.shields.io/badge/Kubernetes-1.37-326CE5?style=flat-square&logo=kubernetes&logoColor=white)
![Go](https://img.shields.io/badge/Go-1.27.5-00ADD8?style=flat-square&logo=go&logoColor=white)
![Helm](https://img.shields.io/badge/Helm-3-0F1689?style=flat-square&logo=helm&logoColor=white)
![Argo CD](https://img.shields.io/badge/Argo_CD-GitOps-EF7B4D?style=flat-square&logo=argo&logoColor=white)
![Terraform](https://img.shields.io/badge/Terraform-AWS_EKS-844FBA?style=flat-square&logo=terraform&logoColor=white)
![OpenBao](https://img.shields.io/badge/OpenBao-2.7.4-44546A?style=flat-square)
![ESO](https://img.shields.io/badge/External_Secrets-3.0.0-147D92?style=flat-square)

[Quick start](#quick-start) · [Live console](#live-operator-console) · [External secrets](#external-secrets-workshop) · [Workshop](#operator-workshop) · [Architecture](#architecture) · [Verification](#verification) · [AWS](#from-local-kubernetes-to-aws-eks)

</div>

> **Verified engineering lab.** Real Kubernetes, HPA, canary, recovery and rollback passed in [run 50682708866](https://github.com/Mishkaaass/cloud-native-platform/actions/runs/50682708866). Exact-commit GitOps and self-healing passed on [main run 50684074303](https://github.com/Mishkaaass/cloud-native-platform/actions/runs/50684074303). Real desktop/mobile browser acceptance and full Helm acceptance passed in [run 50684388158](https://github.com/Mishkaaass/cloud-native-platform/actions/runs/50684388158). These are historical verified revisions; see the [release gates](docs/RELEASE.md) for the current source. No AWS resources have been provisioned.

## Start here

| Experience | What you operate |
| --- | --- |
| [Platform console](#live-operator-console) | Actual cluster state and guided failure experiments |
| [External secrets](#external-secrets-workshop) | OpenBao, scoped ESO identity, rotation and audited access |
| [Delivery workshop](#operator-workshop) | Autoscaling, canary, failed readiness, recovery |
| [GitOps mode](#gitops-mode--argo-cd) | Separate exact-revision Argo CD cluster |
| [AWS foundation](#from-local-kubernetes-to-aws-eks) | Private EKS, IAM, KMS and credential-free mock plans |

**Original evidence:** [Hosted console screenshot archive](https://github.com/Mishkaaass/cloud-native-platform/actions/runs/50757388854/artifacts/17420211329) (limited retention) · [Stable workload release v1.0.0](https://github.com/Mishkaaass/cloud-native-platform/releases/tag/v1.0.0).

[<img src="https://github.com/Mishkaaass/cloud-native-platform/releases/download/v1.0.0/v1-1440.png" width="760" alt="Actual published Dispatch v1.0.0 workload capture">](https://github.com/Mishkaaass/cloud-native-platform/releases/tag/v1.0.0)

The header is conceptual artwork. The screenshot is the actual stable workload, not evidence of the new secret-management candidate. New code requires its own hosted and independent local acceptance before publication.

## Why this project exists

A container running successfully is only the beginning. A platform engineer must also explain what receives traffic, why a Pod is eligible to serve, how workloads communicate, how new replicas appear under load, what prevents unauthorized access and what happens when a release fails.

Dispatch is a deliberately small, real delivery-quote application. The browser sends a request to a gateway, which retrieves a synthetic catalog from an internal authenticated inventory service and computes a quote. Releases v1 and v2 produce different shipping prices. The `broken` release deliberately fails readiness. No simulated orchestration, payments, accounts, customer records, or fictional metrics are used. The workload is stateless; it does not pretend to persist orders.

The live interface displays the selected product, quantity, actual serving Pod identity, release and calculated quote. The browser acceptance checks actual quotes from each release, invalid input and recovery on desktop/mobile viewports.

### Verified browser experience

| Scenario | Real API total | Observed result |
| --- | ---: | --- |
| Stable v1, desktop | $165.00 | Two headphones, $7 shipping |
| Canary v2, desktop | $158.00 | Same items, free shipping |
| Canary v2, mobile (390px) | $158.00 | Same real quote, no horizontal overflow |
| Invalid quantity 11 | HTTP 400 | Stale totals cleared; valid quote recovered |

[Recorded browser evidence (JSON)](docs/evidence/browser-acceptance-50684388158.json) · [Original screenshots and evidence artifact](https://github.com/Mishkaaass/cloud-native-platform/actions/runs/50684388158/artifacts/17389129665)

The original GitHub Actions archive has limited retention. The checked-in receipt permanently records the actual Pod identities, results and original PNG SHA-256 values; it is not a simulated screenshot or a fresh current-source result.

## Live operator console

The main experience is the **local platform console**, not a second business application. It uses the existing isolated cluster and fixed operator commands. Live views show actual ready Nodes, Pods, Service endpoints, HPA CPU samples, events, policy objects, Secret references (never values), and Helm history or Argo CD status depending on ownership mode. Run the real experiments from the workshop; the console records their exit status and actual output, including measured traffic distribution and load counts.

After the quick start below, launch from the same checkout:

```bash
python3 scripts/operator_console.py
# Or, if the lab was created with sudo:
# python3 scripts/operator_console.py --linux-sudo
```

Open the **private session URL printed in the terminal**. The console binds to an automatically selected loopback port, requires a random local session for API access, rejects foreign Host/Origin, and allows only one fixed drill at a time. Keep the URL private and the terminal open. Use either the console or CLI to mutate the lab, never both simultaneously. Closing the console retains the owned cluster; an in-flight drill is allowed to finish. No arbitrary shell, cloud apply, Secret values, external access or new in-cluster admin service is exposed.

| View | Inspect or execute |
| --- | --- |
| Overview | Real node/pod counts, observed Service endpoints, sampled HPA CPU and desired replicas, cluster events |
| Workloads | Actual Pod UIDs, images, placement, readiness and recovery |
| Network & secrets | Live policies, endpoint membership, secret references; active isolation experiment |
| External secrets | Live ESO conditions; scoped identity, RBAC, bootstrap encryption and credential rotation in the external-secret lab |
| Release & GitOps | Helm history, canary and rollback, or actual Argo sync/revision and drift repair in a separate GitOps lab |
| Workshop | Guided experiments with real command output and session-scoped results |
| Cloud foundation | Existing Terraform/EKS/IAM design and credential-free mock plan commands, not a live AWS cluster |

The dashboard's topology is a configured request-path view based on current API observations, not a packet capture. CPU history is collected in the browser and missing metrics remain unavailable. The external-secret view distinguishes actual ESO conditions from successful drills. Core/GitOps mode does not claim external vault integration. No cloud acceptance is claimed. Its browser verification is part of the required runtime gate; screenshots are collected from actual successful execution.

## Quick start

**No AWS account, cloud credentials or cloud spend.** The local platform creates a new k3d/K3s cluster in your local Docker engine and stores its private kubeconfig in `.lab/`. The cluster name is unique. Your normal Kubernetes context is not changed.

### 1. Prepare your machine

| Platform | Prerequisites |
| --- | --- |
| Linux (reference target: amd64) | Docker Engine with a working local Unix socket, Python 3.10+, Git |
| macOS (Intel / Apple Silicon) | Docker Desktop running with Linux containers and a local Unix socket, Python 3.10+, Git |
| Windows | WSL2 Ubuntu, Docker Desktop with WSL integration, Python 3.10+, Git **inside WSL2** |

Recommended: 4 CPU cores, at least 8 GB available to Docker (more for Argo CD and ESO), 16 GB free disk, approved outbound HTTPS. OpenSSL is required for the external-secret track. Do not change corporate DNS or network controls to obtain downloads. macOS and WSL2 support are implementation targets, not verified acceptance platforms. On Windows keep the checkout in the WSL Linux filesystem. No native Windows or remote Docker engine support.

```bash
git clone https://github.com/Mishkaaass/cloud-native-platform.git
cd cloud-native-platform
python3 scripts/tools.py
python3 scripts/lab.py doctor
```

The tool installer downloads K3d v5.9.0, kubectl v1.37.4 and Helm v3.22.2 to `.lab/bin`, verifying their checksums. No global installer or `curl | sh`. The K3s runtime tag is `v1.37.4-k3s1`. Initial Docker pulls may take time; no installation is hidden.

### 2. Deploy and verify

```bash
python3 scripts/lab.py up --external-secrets
python3 scripts/lab.py check
python3 scripts/operator_console.py
```

The launcher builds three real releases and a security-patched OpenBao derivative (signed Alpine packages on a pinned base), creates one control-plane node and one worker node with Secret encryption, checks CoreDNS and metrics-server, starts OpenBao outside Kubernetes, installs scoped ESO, synchronizes the external credential and deploys Helm. For the minimal core lab without the external store, omit --external-secrets. Existing labs are not overwritten. `check` runs real in-cluster jobs, verifies the gateway can retrieve inventory, and requires that DNS resolution succeeds but a direct TCP connection to inventory from a probe is blocked.

Linux users whose Docker socket requires sudo can use the following explicit alternative. Use the same flag on **every** subsequent lab command. Only Docker and k3d run via sudo; kubectl and Helm remain unprivileged.

```bash
sudo -v
python3 scripts/lab.py --linux-sudo doctor
python3 scripts/lab.py --linux-sudo up --external-secrets
python3 scripts/lab.py --linux-sudo check
python3 scripts/operator_console.py --linux-sudo
```

Do not add broad socket permissions or run the whole launcher as root. `--scan` is intended for a non-sudo Docker CI runner.

### 3. Open the existing workload (optional)

```bash
python3 scripts/lab.py open --port 0
```

Open the **loopback URL printed by kubectl**. Port 0 chooses an available port; use `--port 18081` if you prefer a fixed available port. Select the headphones, quantity 2, and request a live quote. The returned release, Pod name, subtotal and shipping come from the application. Keep this terminal open; Ctrl+C stops only the tunnel.

A Kubernetes port-forward is an administrative tunnel: it selects a backing Pod, not a per-request weighted load balancer. Use the in-cluster sampler for real Service distribution during canary testing. If the selected Pod disappears, restart the tunnel. No public Ingress, LoadBalancer or administrative web console is exposed.

### Platform-specific startup

| OS | Startup |
| --- | --- |
| Linux | Docker Engine, Python, Git, OpenSSL. Use the normal commands above; use the sudo variant only when needed for the local Docker socket. |
| macOS | Start Docker Desktop (Linux containers), install Python, Git and OpenSSL, then use the normal commands above. |
| Windows | Install WSL2 Ubuntu, enable Docker Desktop WSL integration, and use the Linux commands inside the WSL filesystem. No native Windows launch. |

Linux amd64 is the reference verification platform. macOS, arm64 and WSL2 are compatibility targets, not independently verified external-secret runtime platforms.

## External secrets workshop

```mermaid
flowchart LR
  subgraph HOST["Owned Docker network · outside Kubernetes"]
    BAO["OpenBao · TLS · encrypted Raft"]
    AUD["HMAC audit"]
    BAO --> AUD
  end
  subgraph K8S["Owned Kubernetes cluster"]
    ESO["Scoped ESO controller"]
    JWT["Dedicated SA / short-lived JWT"]
    SEC["ESO-owned encrypted Secret copy"]
    APP["Gateway + inventory"]
    JWT --> ESO
    ESO --> SEC
    SEC --> APP
  end
  ESO <-->|"HTTPS / read one KV path"| BAO
```

Open **External secrets** in the console to run the identity and credential-rotation drills. The old credential must return HTTP 401 and the new credential HTTP 200 after external update, ESO synchronization and workload restart. Audit evidence and RBAC decisions are checked; no credential values are shown. A brief maintenance interruption is possible because the app consumes environment variables, not a hot-reloaded dual-key credential.

Stop the console before mutating via CLI:

```bash
python3 scripts/lab.py secret-verify
python3 scripts/lab.py secret-rotate
```

Read [trust model and limitations](docs/SECRETS.md) and [AWS Secrets Manager design](docs/AWS-SECRETS.md). The OpenBao mode is a fresh Helm lab only; GitOps remains separately owned.

## Operator workshop

Run commands in a second terminal from the same checkout. Every drill verifies the locally generated cluster identity before mutating anything. The lab uses synthetic data only.

| Stage | Run | Observe / prove |
| --- | --- | --- |
| 01 — discovery | `python3 scripts/lab.py status` | Nodes, Deployments, Pods, Services, HPA, policies and events |
| 02 — network + Secret | `python3 scripts/lab.py check` | Authenticated gateway call works; direct inventory TCP access fails after successful DNS resolution |
| 03 — self-healing | `python3 scripts/lab.py recovery` | Delete one owned gateway Pod; wait for a new UID, ready replicas and a successful real request |
| 04 — autoscaling | `python3 scripts/lab.py scale` | Generate bounded CPU-heavy HTTP traffic, require more than two ready replicas, stop the load and observe scale-in |
| 05 — canary | `python3 scripts/lab.py canary` | Temporarily disable HPA, deploy two v1 Pods plus one v2 Pod, sample actual Service responses, promote v2, then restore v1 + HPA |
| 06 — failed release | `python3 scripts/lab.py rollback` | Observe HTTP 503 readiness on the deliberately broken image, prove traffic still reaches v1, require a failed Helm revision and a deployed rollback |
| 07 — external identity | `python3 scripts/lab.py secret-verify` | Scoped JWT, RBAC, bootstrap encryption and actual audit read |
| 08 — rotate | `python3 scripts/lab.py secret-rotate` | External KV version, ESO ownership, HTTP 200 vs 401 and audit evidence |
| 09 — complete run | `python3 scripts/lab.py acceptance` | Run the preceding verification sequence end to end |

The canary traffic ratio is **approximate**, determined by eligible endpoints and actual connection selection. It is not a configured exact 33% weight. The sampler opens a fresh TCP connection per request and counts returned version and Pod identities. The canary drill temporarily removes HPA to avoid the autoscaler changing the ratio. For exact traffic splitting in a production system, use a reviewed traffic-routing controller or service mesh.

The failed release is a different image, with a real failing readiness handler. Liveness remains healthy. Kubernetes keeps the previous healthy replicas eligible because `maxUnavailable=0`; Helm observes the failure and rolls back atomically. Neither the error nor the rollback is simulated.

### Inspect the platform without the helper

Every command explicitly targets the lab kubeconfig. The helper never changes your default kubeconfig.

```bash
.lab/bin/kubectl --kubeconfig .lab/kubeconfig -n cloud-native get deploy,pods,svc,hpa,networkpolicy
.lab/bin/kubectl --kubeconfig .lab/kubeconfig -n cloud-native describe hpa gateway-stable
.lab/bin/kubectl --kubeconfig .lab/kubeconfig -n cloud-native top pods
.lab/bin/kubectl --kubeconfig .lab/kubeconfig -n cloud-native get endpointslices
.lab/bin/helm --kubeconfig .lab/kubeconfig -n cloud-native history platform
```

`kubectl top` requires the metrics API to be ready. During the load drill, compare actual CPU utilization with the target and desired replicas. Read events, not just a green icon. See [the step-by-step engineering guide](docs/LEARN.md) and [the Hebrew guide](docs/LEARN-HE.md).

### GitOps mode — Argo CD

Use a **separate fresh checkout** of the published public `main`. The existing Helm lab and GitOps lab must not manage the same cluster. Argo CD installs only into the new isolated local cluster; it pulls the chart from the exact published Git commit.

```bash
python3 scripts/tools.py
python3 scripts/lab.py up --mode gitops
python3 scripts/lab.py gitops-drill
```

The GitOps drill intentionally changes the gateway Service selector, then verifies Argo CD's reconciliation and a working request. The generated AppProject permits only the chart's resource types in the lab namespace. HPA owns the replica count, while Argo owns the rest of the desired workload state. The local bootstrap pins content-tagged images already loaded in the cluster. It does not claim to implement a production registry delivery pipeline. See [GitOps design and boundaries](gitops/README.md).

### Cleanup

```bash
python3 scripts/lab.py down --yes
```

Deletes the **single owned disposable cluster** and, if enabled, its exact owned OpenBao container. Generated local unlock credentials are removed; encrypted store and private audit evidence are retained. Requires the matching cluster UID and ownership marker. Does not prune Docker, erase unrelated clusters, modify global kubeconfig, remove host images, or contact AWS. On a partial creation failure, retain `.lab/state.json` and inspect `k3d cluster list`; if ownership cannot be established, automatic deletion is intentionally refused. Do not force cleanup against an unknown cluster.

## Architecture

```mermaid
flowchart LR
  B[Browser on localhost] -->|kubectl port-forward| S[Gateway Service]
  J[Bounded test and load Jobs] -->|cluster Service| S
  subgraph NS[cloud-native namespace: default-deny]
    S --> G1[Stable gateway Pods]
    S -. optional .-> G2[Canary gateway Pod]
    G1 -->|HTTP + shared token| I[Inventory Service / Pod]
    G2 -->|HTTP + shared token| I
    SEC[Kubernetes Secret copy] -. secretKeyRef .-> G1
    SEC -. secretKeyRef .-> G2
    SEC -. secretKeyRef .-> I
    H[HPA] -->|desired replicas| G1
    J -. direct connection denied .-> I
  end
  B2[External OpenBao] <-->|Scoped JWT / HTTPS| ESO[External Secrets Operator]
  ESO --> SEC
  M[Metrics Server] -->|CPU metrics| H
  HELM[Helm release OR Argo CD] -->|desired objects| NS
```

```mermaid
sequenceDiagram
  participant Client
  participant Gateway as Serving gateway Pod
  participant Inventory as Internal inventory Pod
  Client->>Gateway: POST /api/quote (SKU, quantity)
  Gateway->>Inventory: GET /internal/catalog + token
  Inventory-->>Gateway: Catalog (authenticated)
  Gateway->>Gateway: Validate quantity and apply release-specific pricing
  Gateway-->>Client: Quote + actual release + Pod name
```

| Layer | Responsibility | What you learn |
| --- | --- | --- |
| Go application | HTTP API, bounded work, authenticated internal request | Dependency failure versus process failure |
| Docker | Static non-root executable, source-derived version | Image versus container, reproducible inputs |
| Kubernetes | Reconciliation, readiness, DNS, Service endpoints | Desired versus actual state |
| Helm | Chart values, upgrade, release history | Versioned workload configuration and atomic rollback |
| HPA | CPU utilization relative to requests | Scaling Pods is not scaling worker nodes |
| NetworkPolicy | Default deny, DNS and explicit flow allowlists | Network-layer reachability versus authentication |
| Argo CD | Git revision reconciliation and drift correction | Declarative ownership and GitOps |
| OpenBao / ESO | External source, scoped identity and synchronization | Secret lifecycle versus application consumption |
| Terraform / EKS | VPC, private workers, managed control plane, IAM | Local simulation versus real cloud infrastructure |

## Verification

### Measured hosted acceptance (2026-12-20)

[Exact successful PR run](https://github.com/Mishkaaass/cloud-native-platform/actions/runs/50682708866), source `f9336e28abf5df0476463452eaf401c64e218937`. The run preceded the browser-extension candidate; these are its measured results, not a claim about later commits.

| Experiment | Observed evidence |
| --- | --- |
| Real load and HPA | 14,342 successful HTTP work requests, 12 failed; desired and ready replicas grew above 2 and returned to 2 |
| Canary | 63 of 90 responses from v1, 27 from v2; measured, not exact configured weights |
| Promotion | 40 of 40 sampled responses from v2 |
| Broken release | Observed readiness HTTP 503; 30 sampled responses stayed on v1 during failure; 60 on v1 after atomic rollback |
| Isolation | Gateway without credentials received 401 at the exact Service and Pod IPs; restricted probes could not establish TCP to either, on both nodes; permitted catalog requests still returned 200 |
| Source and infrastructure | Go vet/race (38.6% statement coverage); 15 Python tests; 2 Terraform mock plan tests; all secret, IaC and 3 application-image gates passed |

The GitHub Actions workflow defines independent gates:

- **Source and process tests:** Go vet, race detection, HTTP contract tests, independent real process tests and launcher safety tests.
- **Helm and Terraform plan contracts:** Helm lint and template both configurations; initialize and validate the exact AWS provider version; run mock-provider Terraform plan assertions without credentials.
- **Secrets and IaC security:** pinned Trivy scanner, secret scan and blocking HIGH/CRITICAL configuration scan.
- **Real Kubernetes acceptance:** build and scan the three application images plus the exact locally patched OpenBao image ID and resolved ESO digest (all CRITICAL and fixable HIGH), start the isolated external-secret Helm cluster, verify real desktop/mobile responses and execute identity, rotation and all existing drills through the console. No fake success or `continue-on-error` on acceptance.
- **Argo CD GitOps reconciliation:** after publication to public main, a separate cluster reconciles the exact Git revision and self-heals actual drift.

Local source verification:

```bash
go vet ./...
go test -race -cover ./...
python3 -m unittest discover -s tests -v
```

The image build and the above tests have no third-party Go module dependencies. The test runner also starts real independent local processes and verifies different quote totals, authentication failures, upstream unavailability and readiness behavior. The Kubernetes and cloud gates are intentionally separate because passing process tests cannot prove cluster networking, autoscaling or AWS provisioning.

### Browser review (optional on Linux x86-64)

With an owned, running Helm lab, CPython 3.13/3.14 and Google Chrome installed:

```bash
python3 -m venv .lab/browser-venv
.lab/browser-venv/bin/python -m pip install --require-hashes --only-binary=:all: -r requirements-browser.txt
.lab/browser-venv/bin/python scripts/verify-browser.py --system-chrome
```

Use `--linux-sudo` on the last command only if the lab was started with that option. The review deploys the existing canary image, opens real loopback port-forwards to the stable and canary Services, verifies the $165 and $158 quote totals and a rejected quantity of 11, then restores the baseline and HPA. The tool never changes your default Kubernetes context. Browser artifacts contain only synthetic quote data, actual Pod names and desktop/mobile screenshots in `.lab/browser-evidence/`; no Kubernetes credentials. Browser testing dependencies are not included in runtime images. CI uploads evidence only when the browser and full Helm acceptance pass.

### Independent reference-machine review

For a clean Linux x86-64 clone with CPython 3.13/3.14, Docker and Google Chrome:

```bash
python3 scripts/review.py
# If Docker needs sudo: python3 scripts/review.py --linux-sudo
````

Run exactly one of these commands, in a fresh clone of the current published main. It installs the reviewed local tools, runs actual workload browser cases and full console acceptance including external identity and rotation, verifies evidence against the checkout and writes `.lab/reference-review.json` only after success. It deliberately retains the owned cluster so you can explore and does not publish anything or contact AWS. See [release gates and evidence](docs/RELEASE.md).

**Evidence:** [validation record](docs/VALIDATION.md). No stable tag, container publication or green badge is claimed before the exact-source gates pass. K3s and the Argo CD bootstrap have their own upstream components; the application-image scan is not an exhaustive audit of every cluster/control-plane image.

## Security and operational boundaries

- Workload namespace enforces Kubernetes Restricted Pod Security; containers are non-root, drop all capabilities, have read-only root filesystems, resource limits, probes and no mounted ServiceAccount token.
- Default-deny ingress/egress; only DNS, probe-to-gateway and gateway-to-inventory flows are admitted. The positive and negative tests use actual in-cluster traffic when executed. NetworkPolicy is not a replacement for authentication.
- External mode generates a random token in OpenBao and lets ESO own the Kubernetes copy. Core/GitOps mode uses a locally generated token. Fresh clusters enable Secret encryption at startup. No credential is committed or printed. External store traffic uses verified TLS; application-to-application HTTP is not mTLS. See [secret trust and lifecycle](docs/SECRETS.md).
- The lab is deliberately not internet-facing. The bounded `/api/work` endpoint is for synthetic load, not a production public endpoint. No persistent customer data, external target testing or AWS credentials.
- The launcher refuses remote Kubernetes API endpoints and mismatched cluster ownership. Explicit confirmation is required for deletion.
- Argo CD's bootstrap installs cluster-level controller permissions **only** in its disposable local cluster; its AppProject is restricted. Production requires a separate permissions, identity, provenance and network review.
- Dependency versions are explicit; the app builder is digest-pinned, K3d binaries have pinned hashes, Helm/kubectl verify upstream published checksums. K3s is version-tagged, and Argo CD's install manifest is commit/blob-pinned; neither is claimed fully digest-locked at image level.

## Repository layout

```text
cmd/platform/          Go gateway, inventory, workload client, UI and tests
charts/platform/      Helm templates, HPA, NetworkPolicy, security context
scripts/              Guarded lifecycle, external secret bootstrap, drills and scanner
console/              Authenticated local operator UI and real experiments
infra/eks/            Terraform EKS, VPC, IAM, ECR and mock plan tests
gitops/               Argo CD ownership and reconciliation guide
tests/                Process-level and safety tests
docs/                 Learning guides and validation record
.github/workflows/    Independent verification gates
```

## From local Kubernetes to AWS EKS

**The cloud track is separate, paid, and has not been applied.** It is not part of `lab.py up`. No command in the local launcher creates an AWS resource.

```mermaid
flowchart TB
  O[Explicit IAM operator role on approved private network] --> EKS[Private EKS API]
  EKS --> N[Managed worker node group]
  subgraph VPC[Dedicated VPC / two AZs]
    N --> A[Private subnet A]
    N --> B[Private subnet B]
    A --> NAT[Single lab NAT gateway]
    B --> NAT
  end
  R[ECR immutable application images] --> N
  C[Separate CNI IAM role / IRSA] --> N
  G[Reviewed cloud GitOps configuration] -. target architecture .-> EKS
```

The Terraform candidate defines a dedicated VPC, two private worker subnets, two public routing subnets, a single NAT gateway, private EKS endpoint, managed node group, dedicated IAM control-plane/node/CNI roles, explicit operator access entry, VPC CNI policy enforcement and immutable ECR. Single NAT is a deliberate lab cost tradeoff, not AZ-resilient. The managed node group's configured max is **not** node autoscaling; a node autoscaler has not been installed.

Start with a credential-free plan contract:

```bash
python3 scripts/tools.py --terraform
.lab/bin/terraform -chdir=infra/eks init -backend=false -lockfile=readonly
.lab/bin/terraform -chdir=infra/eks validate
.lab/bin/terraform -chdir=infra/eks test
```

Do not apply the example account configuration. Read [AWS deployment track](docs/AWS.md) for the required private access path, cost approval, registry publishing, metrics API, secret provisioning, Helm/Argo migration and teardown review. The reviewed HashiCorp-signed AWS 6.75.0 provider lock is committed. CI installs it in read-only lock mode; intentional dependency updates require review. The mock plan is not proof of a functioning AWS cluster.

---

**Moshe Bogo · Operations Engineer**  
Engineering portfolio · Linux, automation, distributed systems and infrastructure

MIT License · Educational lab, not a production service.
