variable "release" {
  type        = string
  description = "The release to run, named after its commit."

  validation {
    condition     = can(regex("^r[0-9a-f]{12}$", var.release))
    error_message = "A release is the letter r and the first 12 characters of its commit."
  }
}

variable "live" {
  type        = string
  description = "The release that visitors get. The same as `release`, or an older one to go back to."
}

variable "images" {
  type        = string
  description = "Where the images are kept, such as ghcr.io/owner/repository."
}

variable "registry_user" {
  type = string
}

variable "registry_token" {
  type        = string
  sensitive   = true
  description = "A GitHub token that can only read packages. Azure fetches the images each time it wakes the app."
}

variable "free_hours" {
  type        = number
  default     = 36
  description = "Hours awake in a month before the page is paused. The free allowance is 50."
}
