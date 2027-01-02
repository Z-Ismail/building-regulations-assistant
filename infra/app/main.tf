# The app itself. Everything here can be deleted and made again by a release.

terraform {
  required_version = ">= 1.10"

  required_providers {
    azurerm = {
      source  = "hashicorp/azurerm"
      version = "~> 5.16"
    }
  }

  backend "azurerm" {
    resource_group_name = "building-regs"
    container_name      = "state"
    key                 = "app.tfstate"
    use_azuread_auth    = true
    use_oidc            = true
  }
}

provider "azurerm" {
  features {}
  use_oidc                        = true
  resource_provider_registrations = "none"
}

locals {
  name = "building-regs"
  tags = { project = "building-regulations-assistant" }

  # While a new release is being tried, the live one keeps every visitor.
  traffic = var.live == var.release ? { live = 100 } : { live = 100, next = 0 }
  serving = { live = var.live, next = var.release }
}

data "azurerm_resource_group" "regs" {
  name = "building-regs"
}

data "azurerm_log_analytics_workspace" "logs" {
  name                = "building-regs-logs"
  resource_group_name = data.azurerm_resource_group.regs.name
}

data "azurerm_application_insights" "traces" {
  name                = "building-regs-traces"
  resource_group_name = data.azurerm_resource_group.regs.name
}

data "azurerm_user_assigned_identity" "keeper" {
  name                = "building-regs-keeper"
  resource_group_name = data.azurerm_resource_group.regs.name
}

resource "azurerm_container_app_environment" "regs" {
  name                       = local.name
  location                   = data.azurerm_resource_group.regs.location
  resource_group_name        = data.azurerm_resource_group.regs.name
  logs_destination           = "log-analytics"
  log_analytics_workspace_id = data.azurerm_log_analytics_workspace.logs.id
  tags                       = local.tags

  # Azure adds this by itself. Saying so stops every release from "changing" it back.
  workload_profile {
    name                  = "Consumption"
    workload_profile_type = "Consumption"
  }
}

resource "azurerm_container_app" "regs" {
  name                         = local.name
  resource_group_name          = data.azurerm_resource_group.regs.name
  container_app_environment_id = azurerm_container_app_environment.regs.id
  workload_profile_name        = "Consumption"
  revision_mode                = "Multiple" # so that the last release is there to go back to
  max_inactive_revisions       = 5
  tags                         = local.tags

  secret {
    name  = "traces"
    value = data.azurerm_application_insights.traces.connection_string
  }

  ingress {
    external_enabled = true
    target_port      = 8000

    dynamic "traffic_weight" {
      for_each = local.traffic

      content {
        label           = traffic_weight.key
        percentage      = traffic_weight.value
        revision_suffix = local.serving[traffic_weight.key]
      }
    }
  }

  template {
    revision_suffix = var.release
    min_replicas    = 0 # asleep when nobody is using it
    max_replicas    = 1 # a crowd waits a little instead of costing money

    http_scale_rule {
      name                = "visitors"
      concurrent_requests = "50"
    }

    # Together these use one processor and 2 GB, which is what the free hours are worked out on.
    container {
      name   = "app"
      image  = "${var.images}:app-${var.release}"
      cpu    = 0.75
      memory = "1.5Gi"
      args   = ["*.${azurerm_container_app_environment.regs.default_domain}"]

      env {
        name        = "APPLICATIONINSIGHTS_CONNECTION_STRING"
        secret_name = "traces"
      }

      # Loading the search models takes several seconds, so allow a minute before giving up.
      startup_probe {
        transport               = "HTTP"
        path                    = "/health"
        port                    = 8000
        interval_seconds        = 2
        failure_count_threshold = 30

        header {
          name  = "Host"
          value = "localhost"
        }
      }

      # One pass is enough. The usual three, 30 seconds apart, added a minute to every first visit.
      readiness_probe {
        transport               = "HTTP"
        path                    = "/health"
        port                    = 8000
        interval_seconds        = 5
        timeout                 = 5
        success_count_threshold = 1

        header {
          name  = "Host"
          value = "localhost"
        }
      }
    }

    container {
      name   = "database"
      image  = "${var.images}:database-${var.release}"
      cpu    = 0.25
      memory = "0.5Gi"
    }
  }
}

# Every six hours: pause the page if the free hours are nearly used up. Once a day, ask it a question.
resource "azurerm_container_app_job" "keeper" {
  name                         = "${local.name}-keeper"
  location                     = data.azurerm_resource_group.regs.location
  resource_group_name          = data.azurerm_resource_group.regs.name
  container_app_environment_id = azurerm_container_app_environment.regs.id
  workload_profile_name        = "Consumption"
  replica_timeout_in_seconds   = 300
  replica_retry_limit          = 1
  tags                         = local.tags

  schedule_trigger_config {
    cron_expression = "0 */6 * * *"
  }

  identity {
    type         = "UserAssigned"
    identity_ids = [data.azurerm_user_assigned_identity.keeper.id]
  }

  template {
    container {
      name    = "keeper"
      image   = "${var.images}:app-${var.live}"
      cpu     = 0.25
      memory  = "0.5Gi"
      command = ["python", "-m", "regs.allowance"]

      env {
        name  = "AZURE_CLIENT_ID"
        value = data.azurerm_user_assigned_identity.keeper.client_id
      }

      env {
        name  = "REGS_APP_ID"
        value = azurerm_container_app.regs.id
      }

      env {
        name  = "REGS_APP_URL"
        value = "https://${azurerm_container_app.regs.ingress[0].fqdn}"
      }

      env {
        name  = "REGS_FREE_HOURS"
        value = tostring(var.free_hours)
      }
    }
  }
}
