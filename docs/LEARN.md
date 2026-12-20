# Operator field guide

## The mental model

1. An image is a packaged executable and filesystem. A Pod is a scheduled runtime instance. A Deployment continuously reconciles the requested replicas.
2. A Service provides a stable network identity. DNS resolves it; eligible EndpointSlices point at ready backing Pods. A service does not create Pods.
3. Readiness controls eligibility for traffic; liveness detects a process needing restart. An unavailable dependency should not automatically cause a restart storm.
4. HPA reads metrics, calculates a desired replica count, then writes the scale subresource of the Deployment. The scheduler still needs node capacity. CPU percentage is relative to the CPU request, not the CPU limit.
5. NetworkPolicy permits reachability; authentication decides whether a request is authorized. The gateway has both permission and a token. The probe has neither inventory egress permission nor a secret.
6. Helm packages a desired release; Argo CD continuously reconciles desired state from Git. Using both as independent owners of the same object causes conflict.

## Exercises — predict, run, verify, explain

### 1. Request path

Before running `check`, predict what happens if the internal service is reachable but the token is wrong. The source test demonstrates HTTP 401 on the inventory side and 503 at the gateway. The cluster test resolves the exact inventory Service and checks its real Pod IP too. A real gateway Pod on the same node must receive HTTP 401 without credentials before and after the restricted probe tests both addresses. The restricted probe must fail TCP establishment on every attempt (timeout or refusal), while its authorized catalog requests through the gateway work. A refusal by itself is not proof of isolation. Explain why 401 from the restricted probe would prove network reachability rather than NetworkPolicy enforcement.

Optional browser experiment: run the hash-locked browser review from the README. Predict the shipping cost in v1 and v2, then compare the browser's rendered total to the actual JSON response and Pod identity. Explain why a port-forward proves one selected backend, not Service traffic distribution.

Read `cmd/platform/main.go`, then `charts/platform/templates/network.yaml`. Draw Browser → gateway Pod → inventory Service → inventory Pod. Explain where the Secret is injected, why probes cannot read it and why an environment-injected secret requires restart to rotate. Never print the Secret value to prove it exists.

### 2. Recovery

Run `python3 scripts/lab.py recovery`. The launcher saves the old Pod UID, deletes one Pod, waits for a replacement and checks an actual request. Inspect the Deployment and ReplicaSet events. Why does the Deployment not need you to manually start another process? What if both replicas are on the same physical node? K3d nodes are containers on one physical host, not independent failure domains.

### 3. Scaling

Run `python3 scripts/lab.py scale`. In a second terminal run `.lab/bin/kubectl --kubeconfig .lab/kubeconfig -n cloud-native get hpa -w`. Observe target 55%, desired and current replica count. Explain the approximate formula `ceil(currentReplicas * currentUtilization / targetUtilization)` and why controller tolerances, missing samples and stabilization change timing. The drill does not manually scale a Deployment. Check actual completed requests and observe the scale-down stabilization window.

### 4. Progressive release

v1 charges $7 shipping; v2 waives shipping for a subtotal of at least $100. With two v1 Pods and one v2 Pod, predict an approximate 2:1 split. `canary` samples 90 independent connections and checks both real versions. Read `gateway` Service selector and both Deployment selectors. What happens to approximate exposure if HPA changes the stable replica count? Why are the observed counts not an exact traffic weight? Promote v2 and prove all sampled responses are from v2, then restore baseline.

### 5. Failure and rollback

`rollback` deploys an image that answers readiness with HTTP 503 while remaining alive. It requires a real Kubernetes probe failure and proves only v1 serves while Helm waits. Inspect `helm history`. What is the difference between a Deployment's rolling update and Helm's release rollback? Why could a successful rollout still contain a business logic bug? Why would reverting image configuration not automatically revert a database schema migration?

### 6. GitOps

Use a separate fresh public checkout and `up --mode gitops`. Inspect the generated `.lab/application.json` (no token). Identify the repo URL, exact commit, chart path, allowed destination and sync policy. Run `gitops-drill`. Explain how Argo CD detects and restores drift. Why is the HPA replica count excluded? Describe how a real promotion would change an immutable image reference in Git, with a reviewed commit. Do not confuse the local bootstrap's imported image tags with registry-backed production delivery.

### 7. AWS

Read the Terraform graph and [AWS guide](AWS.md), then run the mock plan tests. Identify the difference between the control-plane role, node role, CNI role and human operator access entry. Explain why the local cluster API and EKS private endpoint are different network paths, and why an EKS cluster with HPA still needs metrics-server and sufficient node capacity. Describe which resources incur cost and why a private endpoint alone does not guarantee workload security.

## Independent acceptance checklist

- Reproduce a real quote and read actual release/Pod identifiers.
- Demonstrate correct and incorrect internal network reachability without printing credentials.
- Show the original Pod UID and its replacement.
- Demonstrate HPA scale-out/scale-in and real request counts.
- Measure canary release distribution, promotion and restoration.
- Observe readiness failure and rollback evidence; do not accept an arbitrary nonzero exit as proof.
- Demonstrate Argo CD live-state reconciliation on the exact Git revision.
- Explain the difference between mock AWS plan, real cloud plan, and real cloud runtime acceptance.

If any command fails, preserve the evidence and inspect the underlying state; never disable policy, fake a signal or mark the release stable to make the workflow green.
