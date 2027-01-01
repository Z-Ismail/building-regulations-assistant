output "release" {
  value = var.release
}

output "live" {
  value = var.live
}

output "address" {
  value = "https://${azurerm_container_app.regs.ingress[0].fqdn}"
}

# The new release has its own address, so it can be tried before any visitor sees it.
output "next_address" {
  value = "https://${local.name}---${var.live == var.release ? "live" : "next"}.${azurerm_container_app_environment.regs.default_domain}"
}
