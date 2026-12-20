# Foundation validation record

## Executed successfully before initial publication

- Go 1.23.2, Linux amd64: `go test -race ./...` and `go vet ./...`.
- Python 3.13: `python3 -m unittest discover -s tests -v` — 12 tests, all passed. Includes independent Go binaries built as v1, v2 and broken, real localhost process startup, authenticated inventory, quote totals, readiness failure, dependency outage and wrong-token behavior; also launcher ownership, credential exclusion and checksum guards.
- Python compilation and Bash syntax check for the scanner installer.

These are source and actual process-level results. They are not evidence of a running Kubernetes cluster. The attempted Chromium acceptance was blocked by the browser environment's administrator policy for localhost navigation; no screenshot or browser-pass claim is included.

## Blocking verification still required

The authoring environment has no working Docker engine, Helm, kubectl, k3d, Terraform, Trivy or network access for installing them. The following gates are configured in GitHub Actions but have not yet executed:

- Helm lint/render and AWS provider validation/mock plan tests; review and commit the first Terraform provider lock.
- Blocking secret, IaC and application-image vulnerability scans.
- Real local k3d/K3s runtime: DNS and NetworkPolicy, actual ready Pods, CPU-driven HPA, recovery, canary and rollback.
- Argo CD exact-commit reconciliation and self-healing.
- Browser acceptance on a real lab and independent local reproduction on the reference Linux machine. macOS and WSL2 remain unverified targets.

Do not create a stable release until the exact published source passes the appropriate gates and a local reference run. AWS deployment requires additional approval, real plan review and separate cloud acceptance. No cloud resources have been created and no AWS costs authorized.

After successful initial CI, run `python3 scripts/protect.py` to inspect the proposed default-branch ruleset. `--apply` explicitly enables it after checking the exact main commit. The script never replaces existing protection. The four PR gates are required; the main-only GitOps gate remains a release prerequisite. The initial repository is not protected merely by publishing it.
- Values JSON Schema validation and parse of static chart metadata, values, NetworkPolicy YAML, and workflow YAML passed with the authoring environment's parsers. This is not Helm rendering or Kubernetes API validation.


## First hosted integration attempts — 2026-12-20

Run [50680993944](https://github.com/Mishkaaass/cloud-native-platform/actions/runs/50680993944) and PR run [50681217088](https://github.com/Mishkaaass/cloud-native-platform/actions/runs/50681217088) passed source/process and Helm/Terraform plan tests; the latter also passed all blocking IaC and secret scans after the KMS correction. All three application images built and passed their image gates; both local cluster modes deployed ready Pods, and Argo CD reconciled the exact public initial revision. The first positive catalog request failed with TCP connection refused immediately after rollout or selector restoration. Ready Pod status alone did not prove Service routing readiness. The precise underlying data-plane timing is not independently proven. Require EndpointSlices to converge to the currently ready selected Pod UIDs, and use bounded positive HTTP readiness requiring three consecutive 200 responses. Verify positive authenticated catalog, resolved direct TCP denial, and another positive catalog response from the same restricted probe Pod. Preserve strict denial, strict traffic samples after readiness, and all HPA, canary, rollback and drift checks. Add stale/missing EndpointSlice and bounded HTTP convergence regressions, plus endpoint and workload diagnostics. This is a correction candidate, not yet a verified runtime result.


## Second runtime attempt — distinguish network isolation from error shape

[Run 50681822447](https://github.com/Mishkaaass/cloud-native-platform/actions/runs/50681822447) passed all three non-runtime gates, the three runtime image scans and the real startup HTTP readiness check. The negative TCP probe resolved inventory DNS but got connection refused instead of the previously required timeout. A refusal alone is not proof of isolation. Test both the Service IP and its actual ready Pod IP, with a real existing gateway Pod on the same source node as the restricted probe acting as the positive control before and after each test. The control must receive HTTP 401 without credentials on both destinations, while the probe must receive real authenticated catalog responses through the gateway before and after two failed TCP establishment attempts per destination. Only explicit refusal or a TCP timeout is accepted; DNS mismatch, successful TCP establishment (even if HTTP auth would fail), other errors, missing controls and inventory identity changes fail. No policy edits, extra credentials, or authorization changes. This is a candidate requiring full runtime and GitOps verification. The test deliberately scopes direct IPs to the owned local K3s lab's default CIDRs; it is not a generic cloud probe.


## Hosted Kubernetes acceptance passed — 2026-12-20

[Run 50682708866](https://github.com/Mishkaaass/cloud-native-platform/actions/runs/50682708866), exact PR head `f9336e28abf5df0476463452eaf401c64e218937`, passed all four PR gates, including the full real Kubernetes acceptance. Go race/vet passed (38.6% statement coverage), 15 Python tests passed, both Terraform mock plans passed, and the blocking secret/IaC/application-image gates passed. The paired isolation test confirmed live Service and Pod destinations before and after denied TCP probes from both source nodes, without policy changes. A deleted Pod was replaced. The bounded HTTP load completed 14,342 successful requests and 12 failed requests; HPA increased desired and ready replicas beyond two and later returned to two. Canary observed 63 v1 and 27 v2 responses out of 90; promotion returned 40/40 v2. The deliberately unready release returned 503 to kubelet, while 30 sampled requests stayed on v1; Helm restored v1 and 60/60 post-rollback samples. Argo CD was skipped by design on this PR. The main squash commit is `7e1dfe5e4b4c404fca3aa9f1f3e399435afb3d01`; its separate [post-merge run 50684074303](https://github.com/Mishkaaass/cloud-native-platform/actions/runs/50684074303) is not represented here as complete.

## Browser review extension — candidate

Add a direct browser-to-cluster acceptance step with no response mocking or relay. The stable and canary Services are independently port-forwarded to ephemeral loopback ports. Verify product selection, exact server request/response and rendered prices, real source-derived Pod identity, 400 for invalid quantity, cleared stale totals, recovery, no unexpected network origins, and desktop/mobile width. The test restores the Helm baseline and verifies live catalog access. The CI runtime gate remains mandatory and publishes only the explicit synthetic screenshots and JSON evidence after complete acceptance. The test-only Playwright and greenlet wheels are hash locked for Linux x86-64; the current hosted runner's installed Chrome is recorded in the evidence. The Terraform job also publishes its generated provider lock for subsequent review, not an AWS plan or state. These extensions still require their own actual run; no screenshot, browser pass, stable tag or AWS deployment is claimed yet.


## Verified GitOps and browser acceptance — 2026-12-20

Main run [50684074303](https://github.com/Mishkaaass/cloud-native-platform/actions/runs/50684074303) at `7e1dfe5e4b4c404fca3aa9f1f3e399435afb3d01` completed all five gates, including Argo CD restoring the deliberately drifted Service selector and real network/application checks after recovery.

PR run [50684388158](https://github.com/Mishkaaass/cloud-native-platform/actions/runs/50684388158) passed all four required PR gates. The browser ran on GitHub's test merge commit `990e35f72ee10927f43833a2a79d2cb41fc5e2d4` (tree `e6f78971798823f52c0c284a58629361c339b641`), identical to PR head `d833505a3bdfca3ae6510c3eaee27efcc02dcb87` and squash merge `e73ef36432fae6dbdbf4f13c7b88942f961cabff`. GitOps was skipped on that PR by design. The actual three browser cases and returned Pod identities are preserved in [the receipt](evidence/browser-acceptance-50684388158.json). Its source archive SHA-256 is `16f5eab590e7a5cae745d4643bf07a022b11e3a8303d37382c92b827fc88af8b`; JSON SHA-256 `b6e9879905c2d358b2c2049494e846cd12576695deb8c4ff6e71d37c64268fbf`. All three original PNG hashes were verified against the receipt. The same CI run completed 11,599 successful work requests and 12 failed requests, scaled out and in, observed 61 v1 and 29 v2 responses out of 90, promoted v2 and restored v1 after the actual readiness failure.

The Terraform artifact [17389127879](https://github.com/Mishkaaass/cloud-native-platform/actions/runs/50684388158/artifacts/17389127879) from job 156396996526 was downloaded and checked against archive SHA-256 `41c2b7bd56beb58d2e209544eb3e01f463c765e5c24005049b7c8caa61f342f1`. Its 1,481-byte lock SHA-256 is `64867035a0fb1af3215e8db9b5a914b5de51e03da5660de78d88969346a9cec8`. The job installed AWS provider 6.75.0 signed by HashiCorp and passed validation and both mock tests. Preserve the exact lock, require read-only installation and reject lock drift in subsequent CI.

These are historical verified runs. The release-readiness candidate adds no workload or policy changes; the new reference review and exact-source gates must still pass. No stable release or real AWS provisioning is claimed.
