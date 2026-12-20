mock_provider "aws" {}

run "private_cluster_plan" {
  command = plan
  variables {
    admin_principal_arn = "arn:aws:iam::111122223333:role/ExampleLabOperator"
  }
  assert {
    condition     = aws_eks_cluster.lab.vpc_config[0].endpoint_private_access && !aws_eks_cluster.lab.vpc_config[0].endpoint_public_access
    error_message = "The Kubernetes API must be private."
  }
  assert {
    condition     = !aws_eks_cluster.lab.access_config[0].bootstrap_cluster_creator_admin_permissions
    error_message = "Only explicitly declared operator access is allowed."
  }
  assert {
    condition     = length(aws_subnet.private) == 2 && alltrue([for s in aws_subnet.private : !s.map_public_ip_on_launch])
    error_message = "Workers require two private AZ subnets."
  }
  assert {
    condition     = jsondecode(aws_eks_addon.cni.configuration_values).enableNetworkPolicy == "true"
    error_message = "VPC CNI network-policy enforcement is mandatory."
  }
  assert {
    condition     = aws_launch_template.nodes.metadata_options[0].http_tokens == "required"
    error_message = "IMDSv2 must be required."
  }
  assert {
    condition     = aws_ecr_repository.app.image_tag_mutability == "IMMUTABLE" && !aws_ecr_repository.app.force_delete
    error_message = "Release images must have immutable tags and protected deletion."
  }
}

run "reject_wildcard_admin" {
  command = plan
  variables {
    admin_principal_arn = "*"
  }
  expect_failures = [var.admin_principal_arn]
}
