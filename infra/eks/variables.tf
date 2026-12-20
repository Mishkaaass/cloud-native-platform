variable "region" {
  type        = string
  description = "Commercial AWS region; the availability zones must match."
  default     = "us-east-1"
}

variable "availability_zones" {
  type        = list(string)
  description = "Two available AZs in the selected region."
  default     = ["us-east-1a", "us-east-1b"]
  validation {
    condition     = length(var.availability_zones) == 2 && length(distinct(var.availability_zones)) == 2
    error_message = "Supply exactly two distinct availability zones."
  }
}

variable "admin_principal_arn" {
  type        = string
  description = "Existing dedicated IAM role ARN; never a wildcard or an STS session ARN."
  validation {
    condition     = can(regex("^arn:aws:iam::[0-9]{12}:role/[A-Za-z0-9_+=,.@/-]+$", var.admin_principal_arn))
    error_message = "An explicit existing IAM role ARN is required."
  }
}

variable "cluster_name" {
  type    = string
  default = "dispatch-eks-lab"
  validation {
    condition     = can(regex("^[a-z][a-z0-9-]{2,35}$", var.cluster_name))
    error_message = "Use a 3-36 character lowercase cluster name."
  }
}
