mock_provider "huaweicloud" {
  mock_data "huaweicloud_compute_instance" {
    defaults = {
      availability_zone = "cn-north-4g"
      network           = [{ fixed_ip_v4 = "192.168.8.7", uuid = "0c98a7ef-aaf9-4413-9b16-8f52cf901992" }]
    }
  }
  mock_data "huaweicloud_vpc_subnet" {
    defaults = { vpc_id = "38dbe207-a5a0-44e9-8a3a-dcf61d37a98e" }
  }
  mock_data "huaweicloud_rds_instances" {
    defaults = {
      instances = [
        { name = "zhishao-4bfde350-pg", vpc_id = "38dbe207-a5a0-44e9-8a3a-dcf61d37a98e", db = [{ type = "PostgreSQL" }] },
        { name = "another", vpc_id = "38dbe207-a5a0-44e9-8a3a-dcf61d37a98e", db = [{ type = "MySQL" }] }
      ]
    }
  }
  mock_data "huaweicloud_dcs_instances" {
    defaults = {
      instances = [
        { name = "zhishao-4bfde350-redis", vpc_id = "other", engine = "Redis" },
        { name = "cache", vpc_id = "38dbe207-a5a0-44e9-8a3a-dcf61d37a98e", engine = "Redis" },
        { name = "other", vpc_id = "38dbe207-a5a0-44e9-8a3a-dcf61d37a98e", engine = "Memcached" }
      ]
    }
  }
}

variables {
  region = "cn-north-4"
  ecs_id = "4bfde350-17d7-48e7-8399-79d1ee48c996"
}

run "inventory_only" {
  command = plan
  plan_options {
    target = [data.huaweicloud_rds_instances.existing, data.huaweicloud_dcs_instances.existing]
  }
  assert {
    condition = (
      output.inventory.postgresql == 1 && output.inventory.redis == 1 &&
      output.inventory.pg_conflict && !output.inventory.redis_conflict &&
      output.inventory.ecs_zone == "cn-north-4g"
    )
    error_message = "只读盘点必须按 ECS 所在 VPC 和引擎统计，并识别本项目的同名实例。"
  }
}
