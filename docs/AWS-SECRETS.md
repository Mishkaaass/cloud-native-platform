# AWS Secrets Manager — optional cloud design

**Not deployed or tested against AWS.** This is an alternative to OpenBao for a separately approved EKS pilot. The local workshop never creates AWS resources or costs.

Scope ESO to cloud-native. Disable unrestricted TokenRequest permissions, grant named service-account TokenRequest permission and validate the EKS OIDC issuer. IAM trust must bind StringEquals on the actual issuer's :sub to system:serviceaccount:cloud-native:eso-aws-reader and :aud to sts.amazonaws.com. The application service accounts need no AWS permissions.

Grant secretsmanager:GetSecretValue and secretsmanager:DescribeSecret only on the exact existing secret ARN, including its generated suffix. For a customer-managed secret key grant kms:Decrypt only on that key with kms:ViaService and SecretARN encryption-context constraints. Review identity and key policies, use approved short-lived credentials and never put secret bytes into Git or Terraform state. AWS resources can incur costs.

Illustrative manifests; replace example account, region, role and secret name. **Do not apply them automatically.**

    apiVersion: v1
    kind: ServiceAccount
    metadata:
      name: eso-aws-reader
      namespace: cloud-native
      annotations:
        eks.amazonaws.com/role-arn: arn:aws:iam::111122223333:role/REPLACE-approved-eso-reader
    automountServiceAccountToken: false
    ---
    apiVersion: external-secrets.io/v1
    kind: SecretStore
    metadata:
      name: dispatch-aws
      namespace: cloud-native
    spec:
      provider:
        aws:
          service: SecretsManager
          region: us-east-1
          auth:
            jwt:
              serviceAccountRef:
                name: eso-aws-reader
    ---
    apiVersion: external-secrets.io/v1
    kind: ExternalSecret
    metadata:
      name: inventory-credentials
      namespace: cloud-native
    spec:
      refreshInterval: 1m
      secretStoreRef:
        kind: SecretStore
        name: dispatch-aws
      target:
        name: inventory-credentials
        creationPolicy: Owner
        deletionPolicy: Retain
      data:
        - secretKey: token
          remoteRef:
            key: REPLACE-approved-dispatch-secret
            property: token

Before an approved pilot, test allowed identity, denied cross-secret access, CloudTrail, KMS, private networking, and actual rotation with old-credential rejection. ESO sync neither rotates the remote secret nor restarts environment-variable consumers by itself.

[ESO AWS provider](https://external-secrets.io/v3.0.0/provider/aws-secrets-manager/) · [EKS IRSA](https://docs.aws.amazon.com/eks/latest/userguide/iam-roles-for-service-accounts.html)
