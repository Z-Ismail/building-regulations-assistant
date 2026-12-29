variable "subscription" {
  type        = string
  description = "The Azure subscription's id."
}

variable "location" {
  type    = string
  default = "uksouth"
}

variable "repository" {
  type        = string
  description = "The GitHub repository that may release the app, as owner/name."
}

variable "state_account" {
  type        = string
  description = "A storage account name nobody else in the world has used: 3 to 24 letters and digits."
}

variable "budget_from" {
  type        = string
  description = "The first day of this month, such as 2027-01-01T00:00:00Z."
}
