# Ten measurements may be watched for nothing, and these use four.

resource "azurerm_monitor_action_group" "owner" {
  name                = "${local.name}-owner"
  resource_group_name = data.azurerm_resource_group.regs.name
  short_name          = "regs"

  arm_role_receiver {
    name    = "owner"
    role_id = "8e3af657-a8ff-443c-a75c-2fe8c4bcb635" # Azure's id for Owner, so no address is kept here
  }
}

locals {
  alerts = {
    errors = {
      why       = "Visitors are seeing errors."
      scope     = azurerm_container_app.regs.id
      namespace = "Microsoft.App/containerapps"
      metric    = "Requests"
      above     = 3
      statuses  = ["5xx"]
    }
    restarts = {
      why       = "The app keeps stopping and starting."
      scope     = azurerm_container_app.regs.id
      namespace = "Microsoft.App/containerapps"
      metric    = "RestartCount"
      above     = 2
      statuses  = []
    }
    simpler-search = {
      why       = "The re-ranker is broken or too busy, so visitors are getting the simpler search."
      scope     = data.azurerm_application_insights.traces.id
      namespace = "azure.applicationinsights"
      metric    = "search.simpler"
      above     = 5
      statuses  = []
    }
    failed-questions = {
      why       = "Questions are failing outright."
      scope     = data.azurerm_application_insights.traces.id
      namespace = "azure.applicationinsights"
      metric    = "ask.failed"
      above     = 0
      statuses  = []
    }
  }
}

resource "azurerm_monitor_metric_alert" "regs" {
  for_each = local.alerts

  name                = "${local.name}-${each.key}"
  resource_group_name = data.azurerm_resource_group.regs.name
  description         = each.value.why
  scopes              = [each.value.scope]
  frequency           = "PT5M"
  window_size         = "PT15M"
  tags                = local.tags

  criteria {
    metric_namespace       = each.value.namespace
    metric_name            = each.value.metric
    aggregation            = "Total"
    operator               = "GreaterThan"
    threshold              = each.value.above
    skip_metric_validation = true # the app's own counts don't exist until the first one is sent

    dynamic "dimension" {
      for_each = length(each.value.statuses) > 0 ? [each.value.statuses] : []

      content {
        name     = "statusCodeCategory"
        operator = "Include"
        values   = dimension.value
      }
    }
  }

  action {
    action_group_id = azurerm_monitor_action_group.owner.id
  }
}
