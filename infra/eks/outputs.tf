output "cluster_name" {
  value = aws_eks_cluster.lab.name
}

output "private_endpoint" {
  value = aws_eks_cluster.lab.endpoint
}

output "ecr_repository" {
  value = aws_ecr_repository.app.repository_url
}

output "private_subnets" {
  value = aws_subnet.private[*].id
}
