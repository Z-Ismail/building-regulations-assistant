# Made once, by hand, by the owner: spending limits, and what GitHub needs to release the app.
# Nothing here is rebuilt by a release.

terraform {
  required_version = ">= 1.10"

  required_providers {
    azurerm = {
      source  = "hashicorp/azurerm"
      version = "~> 5.16"
    }
  }
}

provider "azurerm" {
  features {}
  subscription_id                 = var.subscription
  resource_provider_registrations = "none"
  resource_providers_to_register  = ["Microsoft.App", "Microsoft.OperationalInsights", "Microsoft.Insights"]
  storage_use_azuread             = true
}

data "azurerm_client_config" "me" {}

resource "azurerm_resource_group" "regs" {
  name     = "building-regs"
  location = var.location
}

# The budget only warns, and Azure's figures can be hours old. The caps that stop spending are the
# daily limit on logs, below, and the check on the app's hours (src/regs/allowance.py).
resource "azurerm_consumption_budget_resource_group" "zero" {
  name              = "stay-free"
  resource_group_id = azurerm_resource_group.regs.id
  amount            = 1
  time_grain        = "Monthly"

  time_period {
    start_date = var.budget_from
  }

  dynamic "notification" {
    for_each = [10, 50, 100]

    content {
      operator      = "GreaterThan"
      threshold     = notification.value
      contact_roles = ["Owner"] # by role, so that no address is written down
    }
  }
}

resource "azurerm_log_analytics_workspace" "logs" {
  name                = "building-regs-logs"
  location            = azurerm_resource_group.regs.location
  resource_group_name = azurerm_resource_group.regs.name
  sku                 = "PerGB2018"
  retention_in_days   = 30
  daily_quota_gb      = 0.15 # at most 4.65 GB in a month, and the first 5 GB are free
}

resource "azurerm_application_insights" "traces" {
  name                = "building-regs-traces"
  location            = azurerm_resource_group.regs.location
  resource_group_name = azurerm_resource_group.regs.name
  workspace_id        = azurerm_log_analytics_workspace.logs.id
  application_type    = "web"
}

# Terraform's record of the app. GitHub reads and writes it by identity, so it has no key to leak.
# It can be reached from any network, because GitHub's machines have no fixed addresses.
#trivy:ignore:AZU-0012
resource "azurerm_storage_account" "state" {
  name                            = var.state_account
  location                        = azurerm_resource_group.regs.location
  resource_group_name             = azurerm_resource_group.regs.name
  account_tier                    = "Standard"
  account_replication_type        = "LRS"
  min_tls_version                 = "TLS1_2"
  shared_access_key_enabled       = false
  allow_nested_items_to_be_public = false

  blob_properties {
    versioning_enabled = true
  }
}

resource "azurerm_storage_container" "state" {
  name                  = "state"
  storage_account_id    = azurerm_storage_account.state.id
  container_access_type = "private"
}

# GitHub signs in as this identity with a pass that lasts minutes. Only a job that runs in the
# repository's "production" environment gets one.
resource "azurerm_user_assigned_identity" "github" {
  name                = "building-regs-github"
  location            = azurerm_resource_group.regs.location
  resource_group_name = azurerm_resource_group.regs.name
}

resource "azurerm_federated_identity_credential" "github" {
  name                      = "github-production"
  user_assigned_identity_id = azurerm_user_assigned_identity.github.id
  issuer                    = "https://token.actions.githubusercontent.com"
  subject                   = "repo:${var.repository}:environment:production"
  audience                  = ["api://AzureADTokenExchange"]
}

resource "azurerm_role_assignment" "github" {
  for_each = {
    "Contributor"                   = azurerm_resource_group.regs.id
    "Storage Blob Data Contributor" = azurerm_storage_account.state.id
  }

  role_definition_name = each.key
  scope                = each.value
  principal_id         = azurerm_user_assigned_identity.github.principal_id
}

# The hours check may look at the app, stop it and start it. It can do nothing else.
resource "azurerm_user_assigned_identity" "keeper" {
  name                = "building-regs-keeper"
  location            = azurerm_resource_group.regs.location
  resource_group_name = azurerm_resource_group.regs.name
}

resource "azurerm_role_definition" "keeper" {
  name        = "Stop and start the building regulations app"
  scope       = azurerm_resource_group.regs.id
  description = "Reads the app's hours, and pauses it before the free allowance runs out."

  permissions {
    actions = [
      "Microsoft.App/containerApps/read",
      "Microsoft.App/containerApps/start/action",
      "Microsoft.App/containerApps/stop/action",
      "Microsoft.Insights/metrics/read",
    ]
  }
}

resource "azurerm_role_assignment" "keeper" {
  role_definition_id = azurerm_role_definition.keeper.role_definition_resource_id
  scope              = azurerm_resource_group.regs.id
  principal_id       = azurerm_user_assigned_identity.keeper.principal_id
}
