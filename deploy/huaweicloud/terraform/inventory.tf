# Read-only inventory. Never import, modify or publish existing service endpoints.
data "huaweicloud_rds_instances" "existing" {
  vpc_id = data.huaweicloud_vpc_subnet.web.vpc_id
}

data "huaweicloud_dcs_instances" "existing" {}

locals {
  existing_pg = [
    for item in data.huaweicloud_rds_instances.existing.instances : item
    if item.vpc_id == data.huaweicloud_vpc_subnet.web.vpc_id
  ]
  existing_cache = [
    for item in data.huaweicloud_dcs_instances.existing.instances : item
    if item.vpc_id == data.huaweicloud_vpc_subnet.web.vpc_id
  ]
}

output "inventory" {
  description = "Only counts and conflicts for the existing ECS network."
  value = {
    region         = var.region
    ecs_zone       = data.huaweicloud_compute_instance.web.availability_zone
    service_zone   = local.az
    postgresql     = length([for item in local.existing_pg : 1 if anytrue([for db in item.db : lower(db.type) == "postgresql"])])
    redis          = length([for item in local.existing_cache : 1 if lower(item.engine) == "redis"])
    pg_conflict    = anytrue([for item in local.existing_pg : item.name == "${local.name}-pg"])
    redis_conflict = anytrue([for item in local.existing_cache : item.name == "${local.name}-redis"])
  }
}
