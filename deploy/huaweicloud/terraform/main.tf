variable "region" {
  type = string
  validation {
    condition     = can(regex("^[a-z]{2,}-[a-z]+[0-9]*-[0-9]+$", var.region))
    error_message = "请使用 ECS 所在区域的 Region ID，例如 cn-north-4。"
  }
}

variable "ecs_id" {
  type = string
  validation {
    condition     = can(regex("^[a-fA-F0-9]{8}(-[a-fA-F0-9]{4}){3}-[a-fA-F0-9]{12}$", var.ecs_id))
    error_message = "请填写现有 ECS 的实例 UUID。"
  }
}

variable "ecs_private_ip" {
  type        = string
  default     = ""
  description = "仅多网卡时需要指定 ECS 访问云服务的内网 IPv4。"
}

variable "service_az" {
  type        = string
  default     = ""
  description = "默认与 ECS 同一可用区。缺货时可选同区域的其他可用区。"
}

variable "pg_flavor" {
  type    = string
  default = "rds.pg.n1.large.2"
}

variable "pg_version" {
  type    = string
  default = "15"
}

variable "redis_gb" {
  type    = number
  default = 0.125
  validation {
    condition     = contains([0.125, 0.25, 0.5, 1], var.redis_gb)
    error_message = "本演示单机 Redis 只接受 0.125、0.25、0.5 或 1 GB。"
  }
}

# The two data sources are read-only. Never manage the demo ECS or its security groups.
data "huaweicloud_compute_instance" "web" {
  instance_id = var.ecs_id
  lifecycle {
    postcondition {
      condition = length([for nic in self.network : nic if nic.uuid != "" && can(cidrnetmask("${nic.fixed_ip_v4}/32")) &&
      (var.ecs_private_ip == "" || nic.fixed_ip_v4 == var.ecs_private_ip)]) == 1
      error_message = "未唯一匹配 ECS 内网网卡。检查端口查询权限，多网卡时指定 ecs_private_ip。"
    }
  }
}

locals {
  name = "zhishao-${substr(var.ecs_id, 0, 8)}"
  az   = coalesce(var.service_az, data.huaweicloud_compute_instance.web.availability_zone)
  nic = one([for nic in data.huaweicloud_compute_instance.web.network : nic
    if nic.uuid != "" && can(cidrnetmask("${nic.fixed_ip_v4}/32")) &&
  (var.ecs_private_ip == "" || nic.fixed_ip_v4 == var.ecs_private_ip)])
}

data "huaweicloud_vpc_subnet" "web" {
  id = local.nic.uuid
}

data "huaweicloud_rds_flavors" "pg" {
  db_type           = "PostgreSQL"
  db_version        = var.pg_version
  instance_mode     = "single"
  availability_zone = local.az
  lifecycle {
    postcondition {
      condition     = anytrue([for f in self.flavors : f.name == var.pg_flavor && contains(f.availability_zones, local.az)])
      error_message = "目标可用区没有在售的指定单机 PostgreSQL 规格，请核对 pg_version、pg_flavor 和 service_az。"
    }
  }
}

data "huaweicloud_dcs_flavors" "redis" {
  engine         = "Redis"
  engine_version = "6.0"
  cache_mode     = "single"
  capacity       = var.redis_gb
  lifecycle {
    postcondition {
      condition     = anytrue([for f in self.flavors : contains(f.available_zones, local.az)])
      error_message = "该可用区没有匹配的单机 Redis 6.0，请调整 redis_gb 或 service_az 后重新预览。"
    }
  }
}

resource "random_password" "credential" {
  for_each         = toset(["admin", "app", "redis"])
  length           = 28
  min_upper        = 2
  min_lower        = 2
  min_numeric      = 2
  min_special      = 2
  override_special = "_-!"
}

resource "huaweicloud_networking_secgroup" "pg" {
  name                 = "${local.name}-pg"
  delete_default_rules = true
}

resource "huaweicloud_networking_secgroup_rule" "web_to_pg" {
  security_group_id = huaweicloud_networking_secgroup.pg.id
  direction         = "ingress"
  ethertype         = "IPv4"
  protocol          = "tcp"
  port_range_min    = 5432
  port_range_max    = 5432
  remote_ip_prefix  = "${local.nic.fixed_ip_v4}/32"
}

resource "huaweicloud_rds_instance" "pg" {
  name              = "${local.name}-pg"
  flavor            = var.pg_flavor
  charging_mode     = "postPaid"
  availability_zone = [local.az]
  vpc_id            = data.huaweicloud_vpc_subnet.web.vpc_id
  subnet_id         = data.huaweicloud_vpc_subnet.web.id
  security_group_id = huaweicloud_networking_secgroup.pg.id
  depends_on        = [data.huaweicloud_rds_flavors.pg, huaweicloud_networking_secgroup_rule.web_to_pg]

  db {
    type     = "PostgreSQL"
    version  = var.pg_version
    port     = 5432
    password = random_password.credential["admin"].result
  }

  volume {
    type = "CLOUDSSD"
    size = 40
  }
}

resource "huaweicloud_rds_pg_account" "app" {
  instance_id = huaweicloud_rds_instance.pg.id
  name        = "zhishao_app"
  password    = random_password.credential["app"].result
}

resource "huaweicloud_rds_pg_database" "app" {
  instance_id = huaweicloud_rds_instance.pg.id
  name        = "zhishao_demo"
  owner       = huaweicloud_rds_pg_account.app.name
}

resource "huaweicloud_dcs_instance" "redis" {
  name               = "${local.name}-redis"
  engine             = "Redis"
  engine_version     = "6.0"
  capacity           = var.redis_gb
  charging_mode      = "postPaid"
  flavor             = sort([for f in data.huaweicloud_dcs_flavors.redis.flavors : f.name if contains(f.available_zones, local.az)])[0]
  availability_zones = [local.az]
  vpc_id             = data.huaweicloud_vpc_subnet.web.vpc_id
  subnet_id          = data.huaweicloud_vpc_subnet.web.id
  password           = random_password.credential["redis"].result
  whitelist_enable   = true

  whitelists {
    group_name = "zhishaoECS"
    ip_address = [local.nic.fixed_ip_v4]
  }
}

# Only the deployment wrapper reads this output. Never print it in a terminal or agent context.
output "runtime" {
  sensitive = true
  value = {
    ecs_ip   = local.nic.fixed_ip_v4
    pg_host  = huaweicloud_rds_instance.pg.private_ips[0]
    pg_user  = huaweicloud_rds_pg_account.app.name
    pg_db    = huaweicloud_rds_pg_database.app.name
    pg_pass  = random_password.credential["app"].result
    dcs_host = huaweicloud_dcs_instance.redis.private_ip
    dcs_port = huaweicloud_dcs_instance.redis.port
    dcs_pass = random_password.credential["redis"].result
  }
}
