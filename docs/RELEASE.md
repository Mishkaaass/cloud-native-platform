# Release readiness and local verification

The stable tag is not an automatic reward for a green pull request. Release the exact reviewed public main revision only.

## Hosted evidence

- [Initial full Kubernetes acceptance](https://github.com/Mishkaaass/cloud-native-platform/actions/runs/50682708866)
- [All five gates on main, including GitOps](https://github.com/Mishkaaass/cloud-native-platform/actions/runs/50684074303)
- [Real browser and repeated runtime acceptance](https://github.com/Mishkaaass/cloud-native-platform/actions/runs/50684388158)
- [Original browser receipt](evidence/browser-acceptance-50684388158.json)
- [Provenance and SHA-256 details](VALIDATION.md)

Historic artifacts expire; retain the actual PNGs and JSON from the final successful main run as release assets. Do not create simulated screenshots or copy a historical receipt as if it came from a new run.

## Before publishing a new stable release

1. Review every current PR. Require all four mandatory PR checks on the exact head, squash merge without bypass, and verify the resulting main commit.
2. Require all five jobs (source/process, Helm/Terraform, secrets/IaC, actual runtime/browser, and Argo CD reconciliation) on the exact published main revision. Verify the current-run workload, Helm console (including rotation), GitOps console and Terraform-lock artifacts. The latter must match the checked-in lock.
3. From a checkout of that main, inspect `python3 scripts/protect.py`, then explicitly run it with `--apply` to enable a new strict branch ruleset with no bypass. If protection already exists, inspect it instead of replacing it. The Argo main-only check is a release prerequisite, not a skipped PR merge gate.
4. On an independent Linux x86-64 reference machine with CPython 3.13/3.14, local Docker and Google Chrome, clone current main into a fresh directory. Run `python3 scripts/review.py` (or add `--linux-sudo` if necessary). It verifies exact source, real browser pricing/invalid input/recovery and console-driven external-secret identity/rotation, isolation, HPA, replacement, canary and rollback. It leaves the owned lab for hands-on use. On failure, inspect the existing lab; do not publish.
5. Review `.lab/reference-review.json`, confirm its source equals the current main SHA, and verify workload and console receipt hashes, rotation evidence and actual screenshot hashes. No open PRs, no failed required checks, no branch-protection bypass. Confirm the tag does not exist; never rewrite an existing release.
6. Download the final main's successful browser artifact, verify archive and individual screenshot hashes, and attach the actual workload and console PNGs and redacted receipts. Never upload raw audit data, credentials, kubeconfig or private host files. Use the exact reviewed source commit when publishing a new stable release. State that the AWS track is mock-plan verified, not deployed.

## Local exploration after the reference review

The script retains the local cluster. In the same checkout:

```bash
python3 scripts/lab.py open
```

If the review used `--linux-sudo`, use `python3 scripts/lab.py --linux-sudo open` instead. Keep the port-forward terminal open and visit http://127.0.0.1:18080. See [the workshop](../README.md#operator-workshop). Stop only the tunnel with Ctrl+C. Cleanup of the verified owned cluster requires the matching flag and explicit `down --yes`.

No release command is executed by the reference review. No AWS plan/apply, external credentials, production certification, cross-platform runtime acceptance or cloud billing authorization is implied.
