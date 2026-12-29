# None of these are secret. Set them as variables of the GitHub "production" environment.
output "github" {
  value = {
    AZURE_CLIENT_ID       = azurerm_user_assigned_identity.github.client_id
    AZURE_TENANT_ID       = data.azurerm_client_config.me.tenant_id
    AZURE_SUBSCRIPTION_ID = data.azurerm_client_config.me.subscription_id
    STATE_ACCOUNT         = azurerm_storage_account.state.name
  }
}
