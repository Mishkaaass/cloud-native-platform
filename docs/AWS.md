# AWS EKS deployment track — review before creating anything

This directory is a **Terraform candidate**. No AWS apply, real AWS plan, node startup, or cloud workload acceptance is claimed. The local workshop never contacts AWS. The mock Terraform tests run with a fake provider and only assert configuration contracts. They cannot prove AWS API compatibility or runtime behavior. The checked-in provider lock was generated in the successful hosted plan-contract job using the HashiCorp-signed AWS 6.75.0 provider. Use read-only lock initialization; review any intentional dependency update.

## What the configuration defines

- A commercial-region VPC with two AZs, private node subnets, public NAT routing subnets and one NAT gateway (cost-saving single point of failure).
- Private EKS 1.37 API, no implicit creator admin, explicit pre-existing operator IAM role, all control-plane log categories, managed two-node AL2023 x86_64 group and IMDSv2-required encrypted node disks.
- Dedicated symmetric customer-managed KMS key with automatic rotation and a 30-day deletion window. EKS already encrypts Kubernetes API data by default from Kubernetes 1.28; the explicit key adds customer lifecycle control and auditability. The provider's legacy `resources = ["secrets"]` setting does not limit the encryption scope of newer EKS versions. The default account KMS key policy enables IAM delegation; grant the approved provisioning role the required narrowly scoped KMS permissions (including key creation, management, DescribeKey and CreateGrant for the cluster), not arbitrary application access. Never disable or schedule deletion of an active cluster key.
- Separate control-plane and EC2 node IAM roles. An OIDC provider and IRSA role bind VPC CNI permissions to the exact `kube-system/aws-node` service account. VPC CNI add-on enables network policy enforcement. CoreDNS and kube-proxy are AWS-compatible selected add-ons; inspect the resolved versions in the plan.
- Private ECR repository with immutable tags and scanning on push. The workload roles have no AWS API credentials. The local external-secret Helm track uses OpenBao and scoped ESO to create a Kubernetes Secret copy. The [AWS Secrets Manager / IRSA example](AWS-SECRETS.md) is a separate unprovisioned cloud design.

## Review gates (no AWS account required)

From the project root:

```bash
python3 scripts/tools.py --terraform
.lab/bin/terraform -chdir=infra/eks init -backend=false -lockfile=readonly
.lab/bin/terraform -chdir=infra/eks validate
.lab/bin/terraform -chdir=infra/eks test
```

Review the committed `.terraform.lock.hcl`, inspect the plan test assertions, and run a blocking IaC security scan. The provider is pinned to 6.75.0 and Terraform to 1.17.3. Mock tests must pass before further review.

## Paid pilot decision

Customer-managed KMS key storage and requests, EKS control plane, EC2, EBS, NAT gateway (hourly and data charges), public IPv4/EIP, CloudWatch logs, ECR storage and network transfer can all incur charges. A NAT gateway is not free even if no traffic is flowing. Review [AWS EKS pricing](https://aws.amazon.com/eks/pricing/), [VPC pricing](https://aws.amazon.com/vpc/pricing/) and your actual region, quotas and budget before creating anything. Establish an approved budget, owner, expiry and cleanup plan; do not assume a free tier applies.

An existing IAM provisioning principal needs the exact permissions required by the resources in the reviewed plan, including creating EKS/IAM/VPC/ECR resources and passing the specified roles. Do not use root or publish AWS credentials. Prepare an existing, authorized private-network administration path (for example, a VPN or approved VPC-connected runner). The private endpoint cannot be used directly from an ordinary laptop internet connection. The infrastructure does not create this access path or a public bastion.

Only in a dedicated approved AWS sandbox, with credentials from short-lived AWS SSO/role sessions, use `aws sts get-caller-identity` and confirm the expected account and principal. Copy `terraform.tfvars.example` to an ignored local `terraform.tfvars` and replace the example ARN with an existing dedicated role. Confirm availability zones, CIDR non-overlap, Kubernetes version support, add-on compatibility and quotas. Create a reviewed **real plan** only after approval:

```bash
.lab/bin/terraform -chdir=infra/eks plan -out=reviewed.tfplan
.lab/bin/terraform -chdir=infra/eks show reviewed.tfplan
```

Plan files may contain sensitive data. Never commit them. There is deliberately no automated apply, credentials workflow, `-auto-approve` or cloud destruction command in the kit. Applying that reviewed plan is a separate authorization decision.

## After a separately approved and successful cloud provision

These are deployment prerequisites and an operator roadmap, not verified cloud results:

1. Establish private API access using a separate kubeconfig and confirm the intended AWS account, cluster ARN and context. Verify node readiness, CNI add-on status and actual network-policy enforcement, not just Kubernetes objects. The lab launcher intentionally refuses this non-loopback cluster.
2. Build **linux/amd64** application images from the reviewed Git revision, run vulnerability scans, record image digests and push immutable release tags to the exact Terraform ECR output using approved ECR authentication. Do not publish `broken` to an operational release registry. Chart cloud values must use the ECR repository, immutable `stable.tag`, `inventory.tag`, optional canary tag and `image.pullPolicy: IfNotPresent` or `Always` (never use the local `Never` setting with missing images).
3. Install a reviewed Kubernetes Metrics Server release with correct kubelet trust; verify `kubectl top`. No `--kubelet-insecure-tls` workaround in a real cloud environment. Check capacity and install a reviewed node autoscaler if required. HPA does not change EC2 node-group desired capacity by itself.
4. Create the `cloud-native` namespace with Restricted PSA, provision the inventory credential through the approved organization secret workflow (do not put it in Git or Terraform state), and review the chart against the real cluster. Keep the API private; for real external access design TLS, authentication, rate limiting and ingress separately. The synthetic CPU-work endpoint must never be public.
5. Render and review Helm values before deployment. Alternatively install and harden Argo CD, configure repository identity, SSO/RBAC, private access, scoped AppProject, signed/provenance-verified registry images and a separate environment configuration repo. Use exactly one desired-state owner. The local Argo bootstrap cannot deploy to AWS.
6. Verify real quotes, direct-network denial, HPA, canary, rollback, service health, CloudWatch signals and cost. Run fresh acceptance against the exact cloud configuration. The local test runner must not be pointed at this cluster.
7. For teardown, inventory the exact state and independently account for ECR image retention (`force_delete=false`), persistent resources, NAT/EIP, EC2, EKS, log groups and any manually created add-ons/ingress. Review a destroy plan with the owner and confirm resources and billing are cleared. Do not blindly delete state or run a global cleanup.

## Production gaps

Private access provisioning, multi-AZ NAT resilience, centralized state locking/encryption, workload identity for external secret access, secret rotation and mTLS, exact weighted delivery, artifact signatures, full cluster-image SBOMs/scans, node autoscaling, production monitoring, SLOs, disaster recovery and independent AWS acceptance. This portfolio project is an engineering lab with a cloud foundation candidate, not a promise of production readiness.

## Official references

- [EKS API data envelope encryption](https://docs.aws.amazon.com/eks/latest/userguide/envelope-encryption.html)
- [AWS VPC CNI and versions](https://docs.aws.amazon.com/eks/latest/userguide/managing-vpc-cni.html)
- [EKS NetworkPolicy configuration](https://docs.aws.amazon.com/eks/latest/userguide/cni-network-policy-configure.html)
- [EKS VPC CNI IAM best practices](https://docs.aws.amazon.com/eks/latest/best-practices/vpc-cni.html)
- [Helm upgrade/rollback](https://helm.sh/docs/v3/intro/using_helm/)
- [Argo CD self-healing](https://argo-cd.readthedocs.io/en/stable/user-guide/auto_sync/)
