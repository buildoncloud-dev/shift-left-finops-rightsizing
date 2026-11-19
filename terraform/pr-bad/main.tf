terraform {
  required_version = ">= 1.6.0"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "5.82.2"
    }
  }
}

provider "aws" {
  region = "us-east-1"
}

resource "aws_eks_cluster" "main" {
  name     = "finops-poc"
  role_arn = "arn:aws:iam::111122223333:role/eks-control-plane"
  version  = "1.31"

  vpc_config {
    subnet_ids = ["subnet-aaaaaaaa", "subnet-bbbbbbbb"]
  }
}

resource "aws_eks_node_group" "apps" {
  cluster_name    = aws_eks_cluster.main.name
  node_group_name = "apps"
  node_role_arn   = "arn:aws:iam::111122223333:role/eks-node"
  subnet_ids      = ["subnet-aaaaaaaa", "subnet-bbbbbbbb"]
  instance_types  = ["t3.xlarge"]

  scaling_config {
    desired_size = 4
    min_size     = 1
    max_size     = 8
  }
}

resource "aws_instance" "batch" {
  ami           = "ami-0123456789abcdef0"
  instance_type = "t3.xlarge"

  tags = {
    Name        = "finops-batch"
    cost-center = "cc-finops-demo"
  }
}

resource "aws_db_instance" "orders" {
  identifier                  = "orders"
  engine                      = "postgres"
  instance_class              = "db.t3.large"
  allocated_storage           = 100
  storage_type                = "gp3"
  username                    = "finops"
  manage_master_user_password = true
  skip_final_snapshot         = true
}

resource "aws_ebs_volume" "data" {
  availability_zone = "us-east-1a"
  size              = 200
  type              = "gp3"
}
