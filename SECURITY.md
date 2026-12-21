# Security policy

This is a disposable local engineering lab, not a public-facing service. Do not use real customer information, payment credentials or production infrastructure. The intentional broken release and bounded load endpoint are for synthetic exercises only.

Please report security issues through a private GitHub security advisory if enabled, or contact the maintainer privately. Include reproducible steps, affected revision, actual versus expected behavior and mitigation; do not publish secrets or exploit third-party systems.

The release candidate must pass source/process, IaC, secret, image and real runtime gates. Do not suppress findings, relax namespace policy, skip a scenario or label an untested cloud deployment as verified. Routine dependency PR automation is not enabled in this initial repository; dependency and security updates still require explicit review.

The external-secret track is disposable: single-node OpenBao with TLS, encrypted Raft, HMAC audit and scoped short-lived JWT. Kubernetes holds an encrypted synchronized copy; local engine/API administrators remain trusted. Never export ignored .lab files, audit data, unseal share, operator token or private certificates. See [external secrets](docs/SECRETS.md). AWS Secrets Manager is a design only. Do not bypass network controls.
