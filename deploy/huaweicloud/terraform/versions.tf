terraform {
  required_version = ">= 1.7, < 2"
  required_providers {
    random = {
      source  = "hashicorp/random"
      version = "3.7.2"
    }
    huaweicloud = {
      source  = "huaweicloud/huaweicloud"
      version = "1.101.0"
    }
  }
}

provider "huaweicloud" {
  region = var.region
}
