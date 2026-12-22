# External secrets workshop

The fresh **Helm lab** adds a secret-management trust boundary outside Kubernetes. It never changes OS DNS, corporate network settings, global kubeconfig or existing labs. Core and separate GitOps tracks remain available. Initial downloads require approved outbound HTTPS; stop if blocked.

## Architecture

OpenBao 2.7.4 runs from a locally patched image derived from the pinned upstream digest in a separate non-root Docker container on the owned k3d network, with encrypted integrated Raft storage, a private lab TLS CA and declarative HMAC audit logs. Its randomly allocated host API port is bound to loopback. ESO connects through a selectorless Service and EndpointSlice pointing to the external container. No OpenBao Pod, public Ingress, Docker socket in a Pod, persisted root token or insecure TLS bypass.

External Secrets Operator 3.0.0 uses a namespaced SecretStore, scoped controller RBAC and TokenRequest permission for the dedicated bao-reader ServiceAccount. A short-lived JWT is bound to the exact cluster's RS256 public signing key, issuer, audience and subject. OpenBao issues a five-minute token scoped to reading one KV v2 data path. No static vault token or AppRole SecretID is stored in Kubernetes. The signing key is pinned during bootstrap; automated issuer-key rotation is not implemented. ESO retains namespaced Secret access and its webhook/certificate controller has admission-related cluster permissions. Restrict who can change SecretStore and ExternalSecret objects.

OpenBao is authoritative for kv/data/dispatch/inventory. ESO owns inventory-credentials; Kubernetes holds an encrypted copy, not direct CSI injection. Workload service accounts have no automatically mounted API tokens and cannot read Secret objects using the API. Application-to-application HTTP uses an authentication token, not mTLS.

## Run and learn

In a fresh clone:

    python3 scripts/tools.py
    python3 scripts/lab.py up --external-secrets
    python3 scripts/operator_console.py

If Docker requires sudo on Linux, put --linux-sudo before every lab command and on the console launcher. OpenSSL is required. Open the private session URL printed by the console. The startup checks CoreDNS and metrics-server before deployment and reports unavailable dependencies without changing the host network. Public OpenBao/ESO image pulls and the OpenBao patch build use fresh private credential-free CLI configs inside the ignored lab directory, with the explicitly selected local Unix Docker endpoint. Existing Docker credentials and contexts are not changed. The normal context lookup remains read-only. Registry failures fail closed, without falling back to cached or unreviewed images.

**Slow OpenBao initialization:** the one-shot Raft initialization and unseal API calls have a 180-second client response timeout; routine TLS requests still use 10 seconds. Initialization must not be retried if its response is lost: the server may have committed the initial state even when the client did not receive the unseal share and bootstrap root token. A read-only status probe reports initialized=true/false/unknown without printing credentials. Keep the failed owned lab for diagnosis. If the initialization response was lost, only explicitly clean up that disposable lab using the ownership-checked `down --yes` command and start a fresh lab. Do not reset another store, disable TLS, expose credentials, or substitute the core mode for full release acceptance.

In **External secrets**, run the identity experiment, then rotate the credential. Alternatively stop the console before CLI mutations:

    python3 scripts/lab.py secret-verify
    python3 scripts/lab.py secret-rotate

Identity verification requires the owned bootstrap encryption-status record, workload Secret RBAC denials, scoped ESO and denied cross-namespace read, actual wrong-subject and wrong-audience JWT rejection, allowed KV read and denied unrelated read/write, HMAC audit evidence and an actual authenticated catalog request.

Rotation first proves that the old credential works, then writes a new OpenBao version with CAS, waits for ESO Ready, ownership UID and exact value equality, restarts inventory then stable gateway, waits for matching EndpointSlices and real data-plane controls (unauthenticated HTTP 401 from every ready stable gateway to the Service and Pod addresses, plus three consecutive authenticated catalog HTTP 200 responses), then requires new=HTTP 200 and old=HTTP 401 from every ready stable gateway. Credential challenges are strict; a wrong response, execution failure or changed gateway set fails the operation, with only sanitized error categories recorded. New audited scoped reads and a working catalog are required. Secret bytes travel only in memory, stdin and private TLS API bodies, never in screenshots or receipts. Failed operations remain failed.

**Availability:** environment variables do not update in running containers. This single-key maintenance rotation may briefly interrupt catalog requests; it is not seamless dual-key rotation. Finish any canary first. If interrupted, run secret-reconcile to converge on the CURRENT external version rather than restoring a stale token.

## Lifecycle and limitations

- Single-node Raft, not HA. mlock is disabled in the constrained container. The single Shamir unseal share and 24-hour scoped operator token are in ignored mode-0600 host files. Bootstrap root is revoked and never persisted. The TLS certificate lasts seven days. This is an ephemeral workshop, not a permanent secret service.
- The OpenBao upstream digest and ESO chart SHA-256 are committed. The [OpenBao patch recipe](../images/openbao/Dockerfile) refreshes signed Alpine packages and requires the BusyBox fix for CVE-2026-124747 (at least 1.38.0-r12). It rebuilds without cache, with a text-only context; the OpenBao binary is not replaced. CI scans the recipe and the exact built image ID, then runs that same ID. No vulnerable upstream fallback or CVE exception. The official ESO version tag resolves to a digest at bootstrap; the exact resolved image is used and scanned in CI, but a precommitted ESO image digest is not yet locked. Both runtime images must pass CRITICAL and fixable HIGH gates. The private images.json records the upstream digest, local patched image ID and ESO digest. Alpine package refresh is time-dependent, not a bit-for-bit reproducible build. K3s and Argo are not exhaustively audited.
- Fresh K3s clusters enable Secret encryption at startup; the external bootstrap verifies the actual server status. The identity drill checks the owned bootstrap receipt, not live encryption key configuration or raw database contents. Existing clusters are never silently migrated.
- Console snapshots project ESO conditions and timestamps, never Secret objects. Privileged drills compare the specific credential without printing it. Local engine and Kubernetes administrators remain trusted. HMAC protects audit values, but the file is local and not tamper-proof.
- Explicit down --yes removes only the owned external container and owned cluster, and their generated operator/unseal/TLS private keys; encrypted data and private audit evidence remain. No global prune. Do not expect recovery after destroying unlock material.
- [AWS Secrets Manager](AWS-SECRETS.md) is an unprovisioned design, not a tested cloud connection. No local AWS cost or resources.

Upstream: [OpenBao 2.7.4](https://github.com/openbao/openbao/releases/tag/v2.7.4) · [ESO 3.0.0](https://github.com/external-secrets/external-secrets/releases/tag/v3.0.0) · [JWT provider](https://external-secrets.io/v3.0.0/provider/hashicorp-vault/) · [K3s encryption](https://docs.k3s.io/security/secrets-encryption).
