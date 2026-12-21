# Live operator console

The console is a host-side standard-library HTTP interface to the existing lab, not another deployed business service. The workload images, Helm chart, policies and cloud infrastructure are unchanged from v1.0.0.

## Run

Start the Helm lab following the README, or use a separately created GitOps lab. Launch `python3 scripts/operator_console.py`, passing `--linux-sudo` only when the lab was created with it. Use the private URL printed by the terminal. A random free loopback port is the default. Keep that URL private. The optional workload UI is separate: `python3 scripts/lab.py open --port 0`.

## Evidence versus configuration

- Nodes, Deployments, Pod identities, Service endpoint membership, policies, events, HPA status and Helm history or Argo status are read from the scoped live Kubernetes API. No Secret objects are fetched. Credential references do not establish rotation, mTLS or external vault integration.
- CPU history is session-local observation. The chart omits missing values; it does not predict measurements. During canary the existing workshop disables HPA intentionally.
- The traffic bars and load counts are parsed from actual command output, not a fixed simulation. Success requires the existing guarded command to finish successfully. Log history and results are bounded in-memory, reset on console restart.
- The hosted runtime gate runs the existing quote browser acceptance and then the exact check/recovery/scale/canary/rollback/check sequence through real browser controls. It verifies origin and session restrictions, actual state, actual drill results, and responsive layout. The main-only GitOps gate runs the real drift drill through the GitOps console. No mocked runtime response is counted as a pass.
- GitOps mode exposes read-only status and the existing check/drift drill. Cloud design/mock plan commands are documentation, not cloud provisioning.

## Local trust boundary

The server is bound to 127.0.0.1. A random session fragment is sent only as an API request header; exact Host and POST Origin are required. No CORS, cookies, remote listeners, arbitrary command arguments, generic Kubernetes mutation routes or credentials are exposed. All operations re-check lab identity and use fixed argv. One console holds a per-checkout lock and allows one operation at a time; do not launch mutating CLI commands concurrently. The local OS user already owns the lab kubeconfig; this is not a multi-tenant admin service. Keep the console and its URL local. Never reverse-proxy it to a public network. The operator does not read or write AWS accounts.

The existing v1.0.0 release remains immutable. This extension is a candidate until its own exact-source CI and independent review succeed.

## Failed browser-driven review

The verifier treats both PASSED and FAILED as terminal states, then requires the exact submitted operation ID, matching action and exit code zero. On a scale-out experiment a terminal failure also interrupts the metric wait. On failure it prints the bounded real operation log and stores a local `.lab/console-evidence/run-*/failure.json` report containing only the operation identity/status, source commit, mode and bounded drill output. Failure reports are not published as release evidence. No session URL or raw Secret object is stored. The underlying runtime and security gates remain unchanged. This diagnostic change does not itself resolve an underlying failed operation.

## External secrets screen

Fresh Helm labs with `up --external-secrets` enable the External secrets screen and fixed `secret-verify`, `secret-rotate` and `secret-reconcile` actions. Other modes cannot invoke them. Snapshots expose only ESO Ready conditions and synchronization time. Rotation evidence is allowlisted: previous/current versions, new/old HTTP status, count of newly audited reads. Privileged local drills compare the credential in memory; the web snapshot never fetches Secret values. Interrupted rotation stays failed. See [trust model](SECRETS.md).
