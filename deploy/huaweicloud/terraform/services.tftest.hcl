# No Huawei Cloud credentials, API calls or billing. Exercise real module expressions.
mock_provider "huaweicloud" {
  mock_data "huaweicloud_compute_instance" {
    defaults = {
      availability_zone = "cn-north-4a"
      network           = [{ fixed_ip_v4 = "192.168.8.7", uuid = "0c98a7ef-aaf9-4413-9b16-8f52cf901992" }]
    }
  }
  mock_data "huaweicloud_vpc_subnet" {
    defaults = { vpc_id = "38dbe207-a5a0-44e9-8a3a-dcf61d37a98e" }
  }
  mock_data "huaweicloud_rds_flavors" {
    defaults = { flavors = [{ name = "rds.pg.n1.large.2", availability_zones = ["cn-north-4a"] }] }
  }
  mock_data "huaweicloud_dcs_flavors" {
    defaults = {
      flavors = [
        { name = "redis.single.other", available_zones = ["cn-north-4b"] },
        { name = "redis.single.xu1.tiny.128", available_zones = ["cn-north-4a"] }
      ]
    }
  }
  mock_resource "huaweicloud_rds_instance" {
    defaults = { private_ips = ["192.168.8.22"] }
  }
  mock_resource "huaweicloud_dcs_instance" {
    defaults = { private_ip = "192.168.8.23", port = 6379 }
  }
}

variables {
  region = "cn-north-4"
  ecs_id = "4bfde350-17d7-48e7-8399-79d1ee48c996"
}

run "bind_existing_ecs" {
  command = apply
  assert {
    condition = (
      huaweicloud_rds_instance.pg.subnet_id == "0c98a7ef-aaf9-4413-9b16-8f52cf901992" &&
      huaweicloud_dcs_instance.redis.subnet_id == huaweicloud_rds_instance.pg.subnet_id &&
      huaweicloud_dcs_instance.redis.vpc_id == "38dbe207-a5a0-44e9-8a3a-dcf61d37a98e" &&
      huaweicloud_dcs_instance.redis.flavor == "redis.single.xu1.tiny.128" &&
      huaweicloud_networking_secgroup_rule.web_to_pg.remote_ip_prefix == "192.168.8.7/32" &&
      huaweicloud_dcs_instance.redis.whitelist_enable &&
      one(one(huaweicloud_dcs_instance.redis.whitelists).ip_address) == "192.168.8.7"
    )
    error_message = "服务必须复用 ECS 子网，数据库和缓存只允许 ECS 的内网 IP。"
  }
  assert {
    condition = (
      output.runtime.pg_host == "192.168.8.22" && output.runtime.dcs_host == "192.168.8.23" &&
      output.runtime.pg_user == huaweicloud_rds_pg_database.app.owner &&
      output.runtime.pg_pass != random_password.credential["admin"].result &&
      output.runtime.pg_pass != output.runtime.dcs_pass &&
      huaweicloud_rds_instance.pg.charging_mode == "postPaid" && huaweicloud_dcs_instance.redis.charging_mode == "postPaid"
    )
    error_message = "部署必须取得独立的数据库应用账号及缓存连接，服务均为按需。"
  }
}

run "reject_unavailable_zone" {
  command = plan
  variables { service_az = "cn-north-4g" }
  expect_failures = [
    data.huaweicloud_rds_flavors.pg,
    data.huaweicloud_dcs_flavors.redis
  ]
}

run "reject_ambiguous_network" {
  command = plan
  override_data {
    target = data.huaweicloud_compute_instance.web
    values = {
      network = [
        { fixed_ip_v4 = "192.168.1.10", uuid = "0c98a7ef-aaf9-4413-9b16-8f52cf901992" },
        { fixed_ip_v4 = "192.168.2.10", uuid = "1c98a7ef-aaf9-4413-9b16-8f52cf901992" }
      ]
    }
  }
  expect_failures = [data.huaweicloud_compute_instance.web]
}
