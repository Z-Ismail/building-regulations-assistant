# Running it on Azure

The page is designed to cost nothing. It sleeps when nobody is using it, and is paused before the month's free hours run out.

| Folder | What it holds | Who applies it |
| --- | --- | --- |
| `base` | Spending limits, logs, and the identities that GitHub and the hours check use | The owner, once, by hand |
| `app` | The page, its alerts and the hours check | GitHub, with every release |

## What keeps it free

| Free each month | What stops it going over |
| --- | --- |
| 180,000 processor-seconds and 360,000 GB-seconds, which is 50 hours for one processor and 2 GB | One copy at most. A check every six hours pauses the page after 36 hours awake, and wakes it the next month |
| 5 GB of logs | A daily cap of 0.15 GB |
| 10 measurements watched for alerts | Four are used |

The gap between 36 and 50 hours covers what could run between two checks, even while a new release is being tried beside the old one. A budget of 1 a month, in the account's own currency, sends an email as a last warning. The file where Terraform keeps its records is the one thing with no free allowance. It is a few kilobytes, so it should cost less than a penny a month.

The allowance belongs to the whole subscription. Anything else in it that uses Container Apps would share the same 50 hours.

## Setting it up

You need the [Azure command line](https://learn.microsoft.com/cli/azure/install-azure-cli), Terraform, and the Owner role on the subscription.

```sh
az login
az provider register --namespace Microsoft.Insights --wait   # Terraform did not switch this one on by itself
cd infra/base
terraform init
terraform plan     # read this first; it switches on the other Azure services but creates nothing
terraform apply
```

Terraform asks for a few values. `repository` includes GitHub's ids, because GitHub puts them in the pass for any repository made after 15 July 2026: `gh api repos/OWNER/NAME --jq '"\(.owner.login)@\(.owner.id)/\(.name)@\(.id)"'` prints it.

Keep the `terraform.tfstate` file that this leaves in the folder. It is Terraform's only record of what it made here.

Then, in the GitHub repository's settings:

1. Save `AZURE_CLIENT_ID`, `AZURE_TENANT_ID` and `AZURE_SUBSCRIPTION_ID` from `terraform output github` as repository secrets, and `STATE_ACCOUNT` as a repository variable. None of them is a password, but the logs of a public repository can be read by anyone.
2. After the first images are stored, open the package's settings on GitHub and make it public. Azure then fetches them without a password, so there is no token to keep or renew.
3. Set a repository variable `AZURE_READY` to `true`, and run the `release` workflow on `main` again.

Azure accepts a sign-in from GitHub only when the job runs on `main`. A pull request can't, whoever opens it.

## A release

1. The app, its search models and a freshly built index are packed into two images.
2. The images are started together with the same processor and memory limits as on Azure. The 63 open questions must be answered at least as well as `evals/least.toml` says.
3. The release starts on Azure at an address of its own, where it is asked a question.
4. Visitors are moved to it. The old release is kept.

To undo a release, run the `deploy` workflow with the older one's name. Nothing is built, so it only has to move visitors back. That took 91 seconds when it was tested.
