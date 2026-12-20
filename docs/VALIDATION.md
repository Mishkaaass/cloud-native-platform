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
