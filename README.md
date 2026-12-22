<div align="center">

# Cloud-Native Platform

**A hands-on Kubernetes platform engineering lab**

Operate a real local Kubernetes platform. Learn how workloads stay available, secrets are managed, traffic is isolated, and releases recover — with guided experiments and a live read-only terminal.

![Kubernetes](https://img.shields.io/badge/Kubernetes-1.37-326CE5?style=flat-square&logo=kubernetes&logoColor=white)
![Go](https://img.shields.io/badge/Go-1.27.5-00ADD8?style=flat-square&logo=go&logoColor=white)
![Helm](https://img.shields.io/badge/Helm-3-0F1689?style=flat-square&logo=helm&logoColor=white)
![Argo CD](https://img.shields.io/badge/Argo_CD-GitOps-EF7B4D?style=flat-square&logo=argo&logoColor=white)
![Terraform](https://img.shields.io/badge/Terraform-AWS_EKS-844FBA?style=flat-square&logo=terraform&logoColor=white)
![OpenBao](https://img.shields.io/badge/OpenBao-2.7.4-44546A?style=flat-square)
[![External Secrets Operator (ESO)](https://img.shields.io/badge/ESO-3.0.0-147D92?style=flat-square)](docs/SECRETS.md)
[![Python](https://img.shields.io/badge/Python-3776AB?style=flat-square&logo=python&logoColor=white)](scripts/)
[![Docker](https://img.shields.io/badge/Docker-2496ED?style=flat-square&logo=docker&logoColor=white)](Dockerfile)
[![k3d](https://img.shields.io/badge/k3d-326CE5?style=flat-square)](scripts/tools.py)
[![GitHub Actions](https://img.shields.io/badge/GitHub%20Actions-2088FF?style=flat-square&logo=githubactions&logoColor=white)](.github/workflows/)
[![Playwright](https://img.shields.io/badge/Playwright-2EAD33?style=flat-square)](requirements-browser.txt)
[![Trivy](https://img.shields.io/badge/Trivy-1904DA?style=flat-square)](scripts/setup-trivy.sh)

[Quick start](#quick-start) · [Live console](#live-operator-console) · [External secrets](#external-secrets-workshop) · [Workshop](#operator-workshop) · [Architecture](#architecture) · [Verification](#verification) · [AWS](#from-local-kubernetes-to-aws-eks)

</div>

## The actual platform

<div align="center">

[<img src="docs/media/console-overview.webp" width="100%" alt="Actual cloud-native-platform overview with guided experiments, live node and Pod status, operator terminal and Moshe Bogo developer credit">](https://github.com/Mishkaaass/cloud-native-platform/actions/runs/50808654929/artifacts/17442846280)

</div>

**Learn by operating.** Start with an explanation, predict the behavior, run a real experiment, watch the actual command output, and compare the result. No mocked cluster or invented metrics.

| Start here | What you operate |
| --- | --- |
| [Quick start](#quick-start) | Core lab for a quicker first experience, or full external-secret lab |
| [Live console](#live-operator-console) | Live Kubernetes state, guided learning path and real process terminal |
| [External secrets](#external-secrets-workshop) | OpenBao, scoped ESO identity, rotation and audited access |
| [Operator workshop](#operator-workshop) | Network isolation, recovery, autoscaling, canary and rollback |
| [GitOps mode](#gitops-mode--argo-cd) | Separate Argo CD cluster reconciled to the exact published revision |
| [AWS design](#from-local-kubernetes-to-aws-eks) | Private EKS and IAM design; credential-free mock plans, no cloud provisioning |

### See a real credential rotation

<div align="center">

[<img src="docs/media/console-rotation.webp" width="100%" alt="Actual external credential rotation result showing HTTP 200 for the new credential, HTTP 401 for the old credential and live terminal evidence">](https://github.com/Mishkaaass/cloud-native-platform/actions/runs/50808654929/artifacts/17442846280)

</div>

The two previews are cropped/resized from original browser acceptance PNGs of main commit `ab27ff87e599fd7e0b745f40fbb8e81f58ab5caa`. The actual Helm/console acceptance job passed; its archive SHA-256 and all eight original screenshot hashes were independently checked. These are historical captures of the real interface, not generated artwork, not a packet capture, and not evidence of a complete new stable release. [Capture provenance](docs/media/PROVENANCE.md) · [Original screenshots and receipt](https://github.com/Mishkaaass/cloud-native-platform/actions/runs/50808654929/artifacts/17442846280) (limited retention).

> **Release status:** the complete release requires all five gates on the exact final main revision, independent Linux reference acceptance and reviewed evidence. [Current CI](https://github.com/Mishkaaass/cloud-native-platform/actions/workflows/ci.yml) · [Release checklist](docs/RELEASE.md). The previously published [v1.0.0](https://github.com/Mishkaaass/cloud-native-platform/releases/tag/v1.0.0) is the original workload release, not the redesigned console. No AWS resources have been created.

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

## Quick start

**Run locally. No AWS account, cloud credentials, API key or cloud spend required.** Start with the core lab for the shortest first experience, or choose the complete external-secret lab for the credential lifecycle workshop. GitOps is a separate lab.

Recommended: 4 CPU cores, at least 8 GB available to Docker (more for ESO and Argo CD), 16 GB free disk, and approved outbound HTTPS. The launcher creates a new, uniquely named k3d cluster using a private kubeconfig in `.lab/`; your normal Kubernetes context is not changed. Use your own or an approved disposable development environment.

### 1. Choose your operating system

Click your operating system to expand the setup instructions. Choose only one path.

#### Linux

<details>
<summary><strong>🐧 Ubuntu / Debian — full local Docker experience (recommended)</strong></summary>

Install Docker Engine using the [official Docker Engine instructions](https://docs.docker.com/engine/install/). On a machine where you are authorized to install packages, install the host prerequisites:

```bash
sudo apt update
sudo apt install -y git python3 python3-venv openssl curl ca-certificates
python3 --version
openssl version
docker version
docker info
```

Python 3.10+ is required for the lab. For the independent release review, use Linux x86-64 with CPython 3.13/3.14, its matching venv module and Google Chrome.

If Docker is not running, start it on your own development machine with `sudo systemctl start docker`. If `docker info` reports a permission error but `sudo docker info` works, use the explicit **Linux sudo** commands in step 2 instead of the standard commands.

Do not run the entire Python launcher as root, change Docker socket permissions or add unnecessary privileges. Continue to **[Clone and start](#2-clone-and-start)**.

</details>

#### macOS

<details>
<summary><strong>🍎 Intel / Apple Silicon — Docker Desktop or Linux VM</strong></summary>

1. Install [Docker Desktop for Mac](https://docs.docker.com/desktop/setup/install/mac-install/) and start its Linux container engine. Use a local Docker context with a Unix socket.
2. Install Git, Python and OpenSSL with [Homebrew](https://brew.sh/), if these tools are not already available:

```bash
brew install git python openssl@3
export PATH="$(brew --prefix openssl@3)/bin:$PATH"
python3 --version
openssl version
docker version
docker info
```

3. Continue to **[Clone and start](#2-clone-and-start)** using the standard commands. Do not use `--linux-sudo` with Docker Desktop.

Native macOS and ARM64 are compatibility targets, not independently release-tested platforms. Docker Desktop networking, bind mounts, UID handling and upstream image architecture support can differ. If the full external-secret track cannot run natively, use a Linux x86-64 VM with a local Docker engine; on Apple Silicon, x86-64 emulation can be slower. Do not disable TLS or change host network controls to make it work.

</details>

#### Windows

<details>
<summary><strong>🪟 Windows 10 / 11 — WSL 2 + Docker Desktop</strong></summary>

If WSL 2 is not installed, open PowerShell as administrator on your own approved machine:

```powershell
wsl --install -d Ubuntu
wsl --list --verbose
```

Restart if Windows requests it. Install [Docker Desktop for Windows](https://docs.docker.com/desktop/setup/install/windows-install/), select the WSL 2 engine and enable integration with your Ubuntu distribution. Do not install a second Docker daemon inside WSL when Docker Desktop integration is working.

Open the **Ubuntu terminal** (not PowerShell) and install the prerequisites:

```bash
sudo apt update
sudo apt install -y git python3 python3-venv openssl curl ca-certificates
cd ~
python3 --version
docker version
docker info
```

Continue to **[Clone and start](#2-clone-and-start)** using the standard commands in the WSL Linux filesystem, for example under `~/projects`, not `/mnt/c`. Open the printed loopback URL in a browser on the same machine. If localhost forwarding is unavailable, use a browser inside the Linux environment or an approved Linux VM; never expose the operator console to the network.

WSL 2 is a compatibility path, not an independently verified Windows release. Native PowerShell execution is not supported.

</details>

### 2. Clone and start

Once the prerequisites above are ready, run the following in your terminal (Ubuntu terminal under WSL). Clone into a new directory; the launcher refuses to overwrite an existing lab.

```bash
git clone https://github.com/Mishkaaass/cloud-native-platform.git
cd cloud-native-platform
python3 scripts/tools.py
```

The installer downloads the reviewed k3d, kubectl and Helm versions into `.lab/bin/` and verifies their checksums. No global installer or `curl | sh`.

**Choose one lab and one Docker access mode.** The core path skips OpenBao and ESO, not Kubernetes.

| Experience | Core (quickest) | Full external-secret lab |
| :--- | :---: | :---: |
| Real Kubernetes, Helm, HPA, network isolation | ✓ | ✓ |
| Recovery, canary and rollback | ✓ | ✓ |
| External OpenBao + ESO, identity and credential rotation | — | ✓ |

<details open>
<summary><strong>Core — quickest hands-on experience</strong></summary>

```bash
python3 scripts/lab.py up
```

Linux only, if Docker requires sudo:

```bash
sudo -v
python3 scripts/lab.py --linux-sudo up
```

</details>

<details>
<summary><strong>Full — includes external secrets and rotation</strong></summary>

```bash
python3 scripts/lab.py up --external-secrets
```

Linux only, if Docker requires sudo:

```bash
sudo -v
python3 scripts/lab.py --linux-sudo up --external-secrets
```

</details>

The launcher runs its own toolchain check, builds three real application releases, creates the owned cluster with encryption at rest, verifies system components and confirms the application has working endpoints and real HTTP traffic before returning. The full path also downloads and patches OpenBao, installs scoped ESO and synchronizes the external credential. Initial builds, image downloads and controller readiness can take several minutes depending on your machine and network. There is no timed startup guarantee.

Open the console immediately after `up` succeeds; run network isolation as the first guided experiment instead of repeating the full isolation drill before opening the interface. This changes the **demo sequence**, not the CI or independent release-review gates. Use the same `--linux-sudo` option on every subsequent lab/console command if chosen at startup. Do not run both startup alternatives in the same checkout. The core mode does not demonstrate external credentials or satisfy the complete release review.

<details>
<summary><strong>Troubleshooting — registry access, prerequisites or startup failure</strong></summary>

First-time downloads require approved access to GitHub, GHCR, Docker Hub, the tool release endpoints and Alpine package repositories. The external-secret launcher uses an isolated, credential-free Docker CLI configuration for its two public GHCR image pulls and the patched OpenBao build, on the same validated local Unix engine. It does not read, log out, delete or rewrite your existing registry credentials for those operations. If a registry denies access, check the exact public image before attempting another full startup:

```bash
docker pull ghcr.io/openbao/openbao@sha256:6e7c059d654591ae0bc342e9d86d7f8e8c63ecc3353d1b7ea9087da302969908
docker pull ghcr.io/external-secrets/external-secrets:v3.0.0
```

Use `sudo docker pull` only if your chosen Linux path requires it. If the normal public pull is denied, compare with an isolated configuration (without logging out or modifying your account):

```bash
CFG="$(mktemp -d)"
docker --config "$CFG" pull ghcr.io/openbao/openbao@sha256:6e7c059d654591ae0bc342e9d86d7f8e8c63ecc3353d1b7ea9087da302969908
```

For the Linux sudo path, add `sudo` before `docker`. This diagnostic uses the default local socket; only use it if that is the intended engine. The launcher itself preserves the selected local socket. These pulls are optional preflight checks **before** creating a cluster. The launcher still verifies the actual runtime images and uses its patched OpenBao derivative.

A denial or timeout is a blocker to diagnose, not a reason to bypass registry controls, change corporate DNS, disable TLS or use an unreviewed image. If startup has already created a lab, run `python3 scripts/lab.py status` (or the matching sudo variant) in that checkout. Retain the failure output and use the [ownership-checked cleanup instructions](#cleanup) only when you explicitly decide to remove that lab. Never use global Docker prune.

</details>

### 3. Open the platform

**Operator console — recommended.** Start it in the same checkout after `up` succeeds:

```bash
python3 scripts/operator_console.py
```

Linux sudo mode:

```bash
python3 scripts/operator_console.py --linux-sudo
```

Open the private loopback session URL printed in the terminal. Keep that terminal running and the session URL private.

<div align="center">

**Your live Kubernetes control room**

[Explore the console views](#live-operator-console) · [Run the guided experiments](#operator-workshop)

</div>

<details>
<summary><strong>Open Dispatch — the real workload in a second terminal</strong></summary>

From the same checkout:

```bash
python3 scripts/lab.py open --port 18081
```

If the lab was created with sudo:

```bash
python3 scripts/lab.py --linux-sudo open --port 18081
```

<div align="center">

### [Open Dispatch](http://127.0.0.1:18081)

`http://127.0.0.1:18081`

</div>

If port 18081 is occupied, use `--port 0` and open the actual loopback URL printed by kubectl. Select headphones, quantity 2, and request a live quote. The response includes the actual serving Pod, release, subtotal and shipping.

The port-forward selects a backing Pod; it is not a per-request load balancer. Use the in-cluster sampler to measure canary traffic. If the selected Pod disappears, restart the tunnel. Ctrl+C closes only this tunnel. No public Ingress or administrative web console is exposed.

</details>

### 4. Try the engineering workshop

| Start with | What you can prove |
| :--- | :--- |
| Overview & workloads | Real nodes, Pods, readiness and Service endpoints |
| Network & secrets | Allowed traffic, denied access and secret references |
| External secrets | JWT identity, RBAC, audit, synchronization and credential rotation |
| Self-healing & scaling | Actual replacement Pods and HPA scale-out/scale-in |
| Release management | Canary traffic, promotion, failed readiness and rollback |

Open **Guided experiments** and follow the recommended path for your active lab. Each experiment explains the purpose, actual changes, expected result and impact before confirmation. The live read-only terminal displays the exact fixed process command, elapsed time, real output and final exit verdict. Only a successful real operation counts toward session progress. Follow the [operator workshop](#operator-workshop) and [external secrets workshop](#external-secrets-workshop) for CLI alternatives. Use either the console or CLI for mutations, never both at once. When finished, close the console and optional port-forward with Ctrl+C; the cluster is retained. See [cleanup](#cleanup) to remove only the owned disposable lab.

## Live operator console

The main experience is **cloud-native-platform**, a guided local platform console developed by Moshe Bogo, not a second business application. The overview explains the application and the operator's role; the workshop shows a mode-aware learning path. The fixed command and actual process output stay visible in a dedicated terminal, with evidence and a plain-language explanation after the real exit status is known. It uses the existing isolated cluster and fixed operator commands. Live views show actual ready Nodes, Pods, Service endpoints, HPA CPU samples, events, policy objects, Secret references (never values), and Helm history or Argo CD status depending on ownership mode. Run the real experiments from the workshop; the console records their exit status and actual output, including measured traffic distribution and load counts.

After the quick start above, launch from the same checkout:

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
| Guided experiments | Mode-aware recommended path, why/steps/impact/expected evidence, explicit confirmation and real terminal output with session-scoped results |
| Cloud foundation | Existing Terraform/EKS/IAM design and credential-free mock plan commands, not a live AWS cluster |

The dashboard's topology is a configured request-path view based on current API observations, not a packet capture. CPU history is collected in the browser and missing metrics remain unavailable. The external-secret view distinguishes actual ESO conditions from successful drills. Core/GitOps mode does not claim external vault integration. No cloud acceptance is claimed. Its browser verification is part of the required runtime gate; screenshots are collected from actual successful execution.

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

Stop the console before mutating via CLI. If the lab was started with sudo, insert `--linux-sudo` before each action:

```bash
python3 scripts/lab.py secret-verify
python3 scripts/lab.py secret-rotate
```

If rotation is interrupted, run `python3 scripts/lab.py secret-reconcile` (or the matching sudo variant) to converge on the current external credential rather than repeat the rotation. This is a recovery action, not a mandatory extra rotation.

Read [trust model and limitations](docs/SECRETS.md) and [AWS Secrets Manager design](docs/AWS-SECRETS.md). The OpenBao mode is a fresh Helm lab only; GitOps remains separately owned.

## Operator workshop

Run commands in a second terminal from the same checkout, with the console stopped before mutations. If using Linux sudo mode, insert `--linux-sudo` before each lab action. Every drill verifies the locally generated cluster identity before mutating anything. The lab uses synthetic data only.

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

Stop the console and any optional port-forward with Ctrl+C first. When you explicitly want to remove the owned lab, choose the same mode used at startup:

```bash
python3 scripts/lab.py down --yes
# OR Linux sudo mode:
# python3 scripts/lab.py --linux-sudo down --yes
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

### Historical all-five-gate external-secret revision (2026-12-21)

All five jobs on [run 50782046822](https://github.com/Mishkaaass/cloud-native-platform/actions/runs/50782046822) passed on `8af35f1d7573fb8210a293327f610a2e9edd8752`: source/process, Helm/Terraform, security, real Kubernetes/browser/console acceptance and exact-revision Argo CD reconciliation. The hosted logs record successful OpenBao TLS, encrypted Raft, revoked bootstrap root, ESO synchronization, browser-initiated identity and rotation, recovery, autoscaling, canary and rollback. [Console evidence](https://github.com/Mishkaaass/cloud-native-platform/actions/runs/50782046822/artifacts/17430916284) · [Workload evidence](https://github.com/Mishkaaass/cloud-native-platform/actions/runs/50782046822/artifacts/17430159951) · [GitOps evidence](https://github.com/Mishkaaass/cloud-native-platform/actions/runs/50782046822/artifacts/17429574231) · [Terraform lock artifact](https://github.com/Mishkaaass/cloud-native-platform/actions/runs/50782046822/artifacts/17429318815). Artifact metadata and hosted results are not a substitute for the independent release review below.

### Redesigned console — verified Helm acceptance (2026-12-21)

[Run 50808654929](https://github.com/Mishkaaass/cloud-native-platform/actions/runs/50808654929) tested main `ab27ff87e599fd7e0b745f40fbb8e81f58ab5caa`. The real Kubernetes/console job passed all eight browser-driven operations; its first GitOps attempt timed out waiting for the Argo CD Redis Deployment. That timeout is not a proven root cause. See the [workflow history](https://github.com/Mishkaaass/cloud-native-platform/actions/workflows/ci.yml) for subsequent revisions and attempts; the required runtime gates have not been relaxed.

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
```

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
