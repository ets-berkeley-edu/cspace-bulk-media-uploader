# The BMU in AWS

`./bmu aws` deploys the BMU to an AWS account and looks after it. The deployment is the same app as the local
prototype: the image is built from this repository and runs on ECS Fargate. Demo tools are always off.

- **One environment per account.** Each environment has a settings file in `deploy/environments/`.
  - `personal-dev.conf` is Richard's personal account and the default.
  - `ucb-qa.conf` is the BMU's QA instance (stage 2) in UC Berkeley's account ("Stage 2: UC Berkeley's account" below),
    deployed by its deploy pipeline ("The deploy pipeline" below).
  - `personal-rehearsal.conf` rehearses the UC Berkeley deployment in the personal account ("Rehearsing the deploy
    in your own account" below).
- **Two front doors** (`FRONT_DOOR`). `cloudfront`, the default (personal-dev): CloudFront at a `*.cloudfront.net`
  address with an IP allowlist, in front of an internal load balancer. `alb` (stage 2 and its rehearsal): no
  CloudFront; an internet-facing load balancer on the BMU's own name (`DOMAIN_NAME`), HTTPS only, that admits only
  the allowed addresses, with a regional WAF. A deployed environment's front door never changes.
- **Infrastructure as code.** Everything is created by Terraform (`deploy/terraform/`), so nothing has to be
  clicked together in the console, and the whole environment can be deleted and created again.
- **No keys or passwords in files.** You sign in with IAM Identity Center (`aws sso login`). The app's own
  secrets are KMS keys that never leave AWS.

## Commands

| Command | What it does |
| --- | --- |
| `./bmu aws deploy` | Builds the image and pushes it, then shows Terraform's plan and, after you type `yes`, applies it and waits until the app is up. Prints the address and saves it for `./bmu open aws`. With a real CollectionSpace it first asks you to type the account's number (UC Berkeley data only in UC Berkeley accounts); in an environment with a deploy pipeline it is a break-glass deploy (see "The deploy pipeline"). |
| `./bmu aws plan` | Shows what a deploy of the running image would change, without changing anything. |
| `./bmu aws status` | Shows the address, the running tasks, the deployed image, the allowed addresses, and each museum with its server and whether its read-only account is set. |
| `./bmu aws url` | Prints the address. |
| `./bmu aws logs web` / `worker` / `fakecspace` | Follows a service's logs, starting with the last 30 minutes. `fakecspace` only with the simulated CollectionSpace. |
| `./bmu aws pause` / `resume` | Stops or starts both services to save money. The data stays. Terraform shows the change and asks first. In an environment with a deploy pipeline, it sets `RUNNING` in SSM instead, as `SETTINGS_PROFILE` or the account's administrator, and the next pipeline run applies it. |
| `./bmu aws allow-my-ip` | Adds this computer's current address to the allowlist, and applies it. With `SETTINGS=ssm` it says what to add to `ALLOWED_CIDRS` instead. |
| `./bmu aws reader-secret [museum]` | Sets or changes the sign-in of a museum's read-only CollectionSpace account, which checks its interns' drafts. It asks for the user name and password; see below. The museum can be left out when the environment serves only one. |
| `./bmu aws destroy` | Deletes everything in AWS for the environment, data included. It asks for the environment's name first. |
| `./bmu aws rehearsal-vpc [destroy]` | A rehearsal environment only (`REHEARSAL=true`): makes, or deletes, what Operations provides in UC Berkeley's account, a VPC with a NAT gateway and a deployer role with only the deployer policy, signed in as the account's administrator. See "Rehearsing the deploy in your own account". |
| `./bmu aws settings push` / `set` / `pull` / `show` / `migrate` / `delete` | An environment with `SETTINGS=ssm`, where one SSM parameter, the settings document `/bmu-<env>/settings/all`, holds the settings: `push` adds the settings SSM doesn't have yet from the files; `set SETTING [VALUE]` changes one (no value removes it), in SSM and in the files here; `pull` brings the files here up to date with SSM; `show` lists them; `migrate` moves an environment from one parameter per setting into the document. `push`, `set` and `migrate` run as `SETTINGS_PROFILE` or the account's administrator, `pull` and `show` as the deployer; `delete` removes them once the environment is destroyed, as the administrator. See "Settings in SSM Parameter Store". |
| `./bmu aws pipeline [destroy]` | An environment with `SETTINGS=ssm`, as the account's administrator: makes, or deletes, its deploy pipeline. See "The deploy pipeline". |
| `./bmu aws sim-secrets` | With the simulated CollectionSpace, in an environment the pipeline deploys: sets the simulator's read-only account, which a deploy from a laptop sets itself. Nothing is shown. |
| `./bmu aws ci-role` | Once per account: the role CI assumes to sign in to ECR Public (see "CI's sign-in to ECR Public" below). Prints the command that sets the repository's `ECR_PUBLIC_ROLE_ARN` variable. |

**Picking the environment.** Add `--env NAME`, or set `BMU_AWS_ENV`. The default is `personal-dev`.

**The museums.** One environment serves several museums (CollectionSpace tenants), and users choose theirs on the
sign-in page (design: One deployment for several museums). The settings list them, each with its CollectionSpace
server:

```bash
CSPACE_TENANTS="pahma=https://pahma.qa.collectionspace.org bampfa=https://bampfa.qa.collectionspace.org"
```

Each museum needs its configuration, `backend/bmu/tenants/<museum>.yaml`, and `./bmu aws` refuses one without it
(so far only PAHMA has one: the BAMPFA entry is an example). `TENANT` and `CSPACE_URL` (one museum) still work,
but not together with `CSPACE_TENANTS`: a `.local.conf` that changes the museums sets `CSPACE_TENANTS` too. With
one museum the sign-in page asks nothing.

**Once deployed, a museum's server never changes.** A museum's jobs, drafts, saved sign-ins and audit entries belong
to the CollectionSpace server it was deployed for, and a queued job runs on whatever server it points at. So
`deploy`, `plan`, `pause`, `resume` and `allow-my-ip` check the museums against the deployed ones, and stop before
changing anything if a museum's server changed. To use another server, either put the setting back and
`./bmu aws destroy` first (the BMU's data goes with it), or deploy it as another environment, with a different
`BMU_ENV_NAME` in your `.local.conf`.
- **Adding a museum** is allowed: the command says "Adding the museum <name>", and the deploy creates its key and secret.
  Then set its read-only account (`./bmu aws reader-secret <museum>`).
- **Removing a museum** is refused while it has unfinished jobs: anything but Completed, including drafts and jobs
  that need attention or failed, which can still be fixed and run again. Without any, the command asks you to type
  the museum's name. Its secret goes at once, and its staging key 7 days later: from then on its staged files and
  audit files can't be read. Its jobs and audit entries stay in the tables, and its users can't sign in. Never where
  data is protected (`PROTECT_DATA=true`). `plan` shows an allowed removal without asking.
- **An environment deployed before museums were listed** (one staging key and secret for the whole environment)
  can't be updated: `./bmu aws` stops and asks for `./bmu aws destroy`, then a new deploy. There is no migration.

**Skipping the question.** `BMU_AWS_YES=1` applies without Terraform's `yes` prompt.

**What a deploy builds.** `./bmu aws deploy` builds the repository folder as it is on disk, uncommitted changes
included. The image tag then ends in `-dirty`, so `./bmu aws status` shows that the running code isn't a commit.

**Day to day.** Run `./bmu aws pause` at the end of a test session and `./bmu aws resume` at the start of the next
(see Cost). Pause or deploy between job runs (see "No graceful worker stop" below). Use `./bmu aws destroy` only
when the environment is no longer needed: it takes about 15–20 minutes, and a deploy afterwards gives a new
address.

**Checking it without the script.** To see whether the services are paused or running, ask AWS directly:

```bash
aws ecs describe-services --profile bmu-personal --region us-west-2 --cluster bmu-dev \
  --services web worker --query 'services[].[serviceName,desiredCount,runningCount]' --output table
```

The two numbers on each row are the tasks wanted and the tasks running: 0 and 0 when paused, 1 and 1 when
running. After a pause or resume the running count can take a minute to catch up. The console shows the same
under ECS, Clusters, `bmu-dev`. To check the app itself, `curl -s https://<address>/api/health` answers
`{"ok":true}` when the app is up and your address is allowed.

**Names to know (personal-dev).**

| Item | Value |
| --- | --- |
| Settings file | `deploy/environments/personal-dev.conf` |
| AWS CLI profile | `bmu-personal` |
| Region | `us-west-2` |
| ECS cluster | `bmu-dev`: resource names start with `bmu-` and `BMU_ENV_NAME` (`dev`), not with the file's name |
| ECS services | `web` and `worker` |
| Log groups | `/bmu/dev/web` and `/bmu/dev/worker` |
| CollectionSpace | the PAHMA QA tenant (`CSPACE_TENANTS` in the settings file). Jobs create real records there, and they stay. |

## First deploy

**What you need on the Mac**
- Docker Desktop, running.
- AWS CLI v2.
- Terraform 1.10 or later: `brew tap hashicorp/tap && brew install hashicorp/tap/terraform`.
- A signed-in profile: `aws sso login --profile bmu-personal`. The sign-in lasts 8 hours.

**Then run** `./bmu aws deploy`.

1. **Account check.** It shows the AWS account the profile is signed in to and asks whether that's the right
   one. It saves your answer in `deploy/environments/personal-dev.local.conf`, which isn't committed, and from
   then on refuses to deploy to any other account.
   - If the account already has an environment with the same name (`BMU_ENV_NAME`), it asks a second question:
     is it yours? Answer yes if you deployed it from another computer or clone. Answer no if it may be
     someone else's in a shared account: a deploy from here would replace their code and allowed addresses. Then
     give yours a name of its own with `BMU_ENV_NAME=<name>` in your `.local.conf`, and run the deploy again.
2. **Allowlist.** It adds this computer's public address to the allowlist, in the same file. Everyone else gets
   a 403 from CloudFront.
3. **State bucket.** It creates the bucket that holds Terraform's state, once per account (see Terraform
   below).
4. **Image repository.** It creates the image repository, which takes about a minute.
5. **Image.** It builds the image for ARM (Graviton) and pushes it. The Docker login token goes straight from
   the AWS CLI to Docker.
6. **The BMU.** Terraform lists the 67 resources it will create and asks; type `yes`. The first time takes
   about **15–25 minutes**, mostly CloudFront. It finishes when the web app and the worker are running, then
   prints the address (`https://<something>.cloudfront.net`).

**Signing in.** Sign in with your PAHMA QA account. Jobs create real records on the QA tenant, and they stay.
With the simulated CollectionSpace (see "The simulated CollectionSpace"), sign in with the simulator's accounts instead.

**Then set the read-only account's sign-in**, for each museum. Run `./bmu aws reader-secret <museum>` (see the next
section; the museum can be left out with only one). A new environment's secrets are always empty, and
`./bmu aws status` says "NOT SET" until you do. Until then, staff work as
usual, but an intern's drafts can't be checked: the languages list doesn't load ("Couldn't load the languages list:
The BMU can't check this against CollectionSpace now: its secret can't be read.") and every check gives the same
reason. The same applies after `./bmu aws destroy` and a new deploy: with `protect_data = false` (the default),
`destroy` deletes the secret and the deploy creates a new, empty one.

**Later deploys.** Run the same command. Terraform shows only what changed, which takes about 3–5 minutes. Each
deploy pushes a new image tag (commit and time), so `./bmu aws status` shows which code is running.

## The read-only account for interns' checks

Interns have no permissions in CollectionSpace. The lookups their drafts need are made with one CollectionSpace
account per museum that can read and nothing else (design: Roles). Its sign-in is the only one the BMU keeps, in
AWS Secrets Manager.

**In CollectionSpace (the museum's administrator)**
1. Create the role **BMU_Reader** with read permission, and nothing else, on: Objects, Media, the Person and
   Organization authorities, vocabularies and the date parser. At PAHMA also on relations and the Place authority:
   its sensitivity rules walk an object's place hierarchy. Without them, an intern's document linked to an object
   with a field collection place may be protected only in case, with a warning.
2. Create one account for the BMU, for example `bmu-reader@<museum>`, with only that role. Give it a long random
   password from a password manager. Nobody signs in with it by hand.
3. Check both: `scripts/check_cspace_roles.py --tenant <museum>`, signed in as an account that can read roles and
   accounts (it lists the BMU's roles with their permissions, and the reader's roles), then
   `scripts/check_cspace.py --object <a real object number>`, signed in as the reader account (every step `OK`).
   Don't confuse it with the legacy BMU's account, which can write.

**In AWS (you)**
1. `./bmu aws deploy` creates one empty secret per museum, `bmu-<env>/cspace-reader/<museum>`, and lets the web
   app, and nothing else, read them.
2. `./bmu aws reader-secret <museum>`. It asks for the account's user name and its password twice. The password isn't
   shown. It goes straight to Secrets Manager: it is not saved on this computer, not in the shell's history and
   not in Terraform's state.
3. Check it: sign in to the BMU as an intern and open a draft; the languages list loads. A secret set for the first
   time is used from the next request, with no deploy or restart. `./bmu aws status` shows whether the secret is
   set and when it last changed; it never reads the value.

**Changing the password.** Every 90 days, and whenever a staff member who could read the secret leaves:
1. Change the account's password in CollectionSpace.
2. Run `./bmu aws reader-secret <museum>` again with the new one.

The BMU picks the new password up without a deploy or restart: at once if CollectionSpace refuses the old one, and
otherwise within 5 minutes. In between, an intern's checks answer "The BMU can't check this against CollectionSpace
now" and nothing is lost.

**Who can read the secret.** The web app's task role, and anyone with administrator access to the AWS account.
CloudTrail records every read (`GetSecretValue`). The worker's role can't read it.

**With the simulated CollectionSpace** the first deploy sets PAHMA's secret to the simulator's own read-only account;
see "The simulated CollectionSpace".

**If it isn't set.** Interns can still sign in and prepare drafts, but the languages list doesn't load and each
check answers "The BMU can't check this against CollectionSpace now: its secret can't be read." Staff are not
affected.

## The simulated CollectionSpace

For trying the BMU in AWS without a CollectionSpace account: the environment runs its own copy of the simulated
CollectionSpace (the `fakecspace` package, the same one as `./bmu up sim`), and nothing reaches a real server. It
simulates PAHMA, so the environment serves PAHMA alone. It is off by default. To use it, put this in the environment's `.local.conf` before its first deploy:

```bash
SIMULATED_CSPACE=true
ALWAYS_RUN_TIME=true   # optional: queued jobs start at once instead of at PAHMA's run time
```

- **Signing in.** With the simulator's accounts, as in `./bmu up sim` (listed in `README.md`): `admin` and
  `limited` (staff) and `intern`, each with its name as its password. Those passwords are public, so the allowlist
  is what keeps others out.
- **Interns' checks** use the simulator's read-only account, `bmureader`. The first deploy puts it in the secret, so
  `./bmu aws reader-secret` isn't needed (and refuses).
- **Its records don't last.** The simulator keeps them in memory: a pause, a deploy or a restart starts it again
  with its sample data (`deploy/fakecspace_start.py` seeds the BMU's samples at every start), while the BMU keeps
  its jobs. Finished jobs then point at records that are gone. That's
  fine for trying things out; never use it for anything that matters (it can't be combined with `PROTECT_DATA`).
- **The label** reads "AWS · <env> · simulated CollectionSpace", unless `ENV_LABEL` is set in `.local.conf`. As in
  every environment, the header shows the image's tag after it (`BMU_BUILD`, from `image_uri`).
  `CSPACE_TENANTS`, `TENANT` and `CSPACE_URL` are ignored: the museums are PAHMA alone, on the simulator.
- **No switching.** Turning it on or off in a deployed environment changes its CollectionSpace server, which
  `./bmu aws` refuses (see "Once deployed, a museum's server never changes"). Destroy first, or use another
  `BMU_ENV_NAME`.
- **How it runs.** One small task (`fakecspace`, 0.25 vCPU and 512 MB) from its own image
  (`deploy/fakecspace.Dockerfile`: the `fakecspace` package, pinned in `backend/requirements-sim.in`) and repository:
  the BMU's image never contains the simulator. Building it downloads the package from PyPI, which needs IPv4. The web app and the
  worker find it as `fakecspace.bmu-<env>.internal` (a private DNS namespace), and only they can connect to it.
  `./bmu aws status` lists it with the other services; `./bmu aws logs fakecspace` follows its log.

## What it creates

**`deploy/terraform/registry`**
- The image repository. It keeps the 10 newest images, scanned on push.
- With `FRONT_DOOR=alb`: the ACM certificate for `DOMAIN_NAME`, validated by DNS. It is here, not in `app`, so a
  deploy can stop before the app while it isn't issued yet. None with `CERTIFICATE_ARN` (Operations' certificate,
  below).
- With the simulated CollectionSpace: its own repository, `bmu-<env>-fakecspace`, keeping the 3 newest images.

**`deploy/terraform/app`, all in one region**

| Piece | Details |
| --- | --- |
| Network | By default a VPC with two public subnets (the tasks) and two private subnets (the load balancer). No NAT gateway: the tasks have public IPs for outbound HTTPS to CollectionSpace and AWS, and nothing can connect in. S3 and DynamoDB traffic stays inside AWS through free gateway endpoints. In an existing VPC (below), none of that: only the BMU's security groups and, with `CREATE_GATEWAY_ENDPOINTS=true`, the two gateway endpoints. |
| CloudFront | With `FRONT_DOOR=cloudfront` only. The HTTPS address (`*.cloudfront.net`). It forwards to an **internal** load balancer through a VPC origin, so the hop to the load balancer never crosses the internet. A CloudFront Function lets in only the allowed IPv4 addresses. Error answers are never cached. Built app files under `/assets/` are cached. |
| Load balancer | Health check `/api/health`. With `cloudfront`: internal; CloudFront reaches it with HTTP on port 80, inside AWS's network, unless the environment sets `ORIGIN_DOMAIN` and `ORIGIN_CERTIFICATE_ARN` (see HTTPS to the load balancer below): then HTTPS on 443 only. With `alb`: internet-facing, in `LB_SUBNET_IDS`; one HTTPS listener on 443 with `DOMAIN_NAME`'s certificate and a TLS 1.2+ policy, and nothing on port 80; its security group admits only `ALLOWED_CIDRS` (at most 60 ranges, one rule each), so anyone else's connection times out. |
| WAF | With `FRONT_DOOR=alb` and `WAF_ENABLED=true` only (the default there when `PROTECT_DATA=true`; `waf.tf`): a regional web ACL on the load balancer. Per source address, at most 20 sign-in requests (`/api/login`) and 3,000 requests of any kind in 5 minutes, both blocking until the address is under again; AWS's IP reputation, common and known-bad-inputs rule sets, in count mode until `WAF_MANAGED_RULES=block`. Logs in `aws-waf-logs-bmu-<env>` (30 days), with the query string and the Cookie header redacted. About $10 a month plus $0.60 per million requests. |
| ECS Fargate | Cluster `bmu-<env>` with two services. Both run on ARM. The tasks are replaced one by one on deploy and rolled back automatically if they don't start. |
| DynamoDB | `bmu-<env>-jobs`, `-sessions`, `-credentials` and `-audit`: the same keys, index and TTL as the local tables (a test checks this). Point-in-time recovery is on for jobs and audit, and off for the two tables that hold encrypted passwords. |
| S3 | Staging bucket `bmu-<env>-staging-<account>-<region>`: each museum's files under `staging/<museum>/` and `audit/<museum>/`, SSE-KMS with that museum's key (the bucket policy refuses any other key, and any other prefix), S3 Bucket Keys off, versioning, all public access blocked, TLS only, KMS-encrypted uploads only, and CORS for the BMU's address only. With `alb`, uploads only from `ALLOWED_CIDRS` (the browser's) or through the VPC's S3 gateway endpoint (the tasks' own writes). The BMU deletes every version of a staged file; a rule removes any version left behind after a day. Audit files (`audit/`) keep their versions for a year. Access logs go to `bmu-<env>-s3-logs-…`, kept 90 days. |
| Secrets Manager | `bmu-<env>/cspace-reader/<museum>`, one per museum: its read-only CollectionSpace account's sign-in. Terraform creates them empty; `./bmu aws reader-secret <museum>` sets the value. Only the web role may read them. With `protect_data = false` they are deleted at once on `destroy`; with `true`, AWS keeps them for 30 days. |
| KMS | A session key, a job key, and a staging key per museum (`alias/bmu-<env>-staging-<museum>`). Rotation is on. See the key policies below. |
| IAM | Separate roles for the web app and the worker, each with only what its code uses. The web app can save and delete a job's sign-in but not read it; the worker can read and delete it. Only the web app adds staged files; both can read and delete them (the web app makes the TIFF thumbnails). Both can add audit entries and audit files (with a retention, `s3:PutObjectRetention`, where `AUDIT_OBJECT_LOCK` is on), and neither can read, change or delete them, or bypass a retention. The worker role has no access to the session key and can only decrypt with the job key. |
| CloudWatch Logs | `/bmu/<env>/web` and `/bmu/<env>/worker` (and `/bmu/<env>/fakecspace`), kept 30 days. |
| CloudTrail | Only with `AUDIT_TRAIL=true` (`trail.tf`): the trail `bmu-<env>-audit`, which records every write to the audit table and to `audit/` in the staging bucket (data events only, one region, log file validation on), and its bucket `bmu-<env>-audit-trail-<account>-<region>` (SSE-S3, versioning, all public access blocked, TLS only, logs kept two years). The bucket's policy lets only this trail write to it and denies the web and worker roles everything; with `AUDIT_OBJECT_LOCK`, every log file is locked for a year. Management events are in Control Tower's organisation trail. |
| CloudWatch alarms, SNS | Only with `ALERT_EMAIL` set (`alerts.tf`): the alarms `bmu-<env>-web-down`, `-worker-down`, `-run-failed` and `-cspace-refused`, the log metric filters the last two count with, and the topic `bmu-<env>-alerts` with its one email subscription and its own KMS key. |
| Simulated CollectionSpace | Only with `SIMULATED_CSPACE=true` (`fakecspace.tf`): the `fakecspace` service, a private DNS namespace `bmu-<env>.internal`, its own security group (port 8180, from the web app's and the worker's groups only) and log group. No task role: it calls no AWS service. |

**The two services**
- **`web`**: 0.25 vCPU and 1 GB. Runs uvicorn on port 8000 and serves the built Vue app with the API. It keeps an idle
  connection open for 130 seconds, longer than the load balancer's 120, so the load balancer always closes it first.
- **`worker`**: 1 vCPU and 2 GB. Runs `python -m bmu.worker`, one thread per museum. One at a time: the old task
  stops before the new one starts.
- The sizes are Terraform variables (`web_cpu`, `web_memory`, `worker_cpu`, `worker_memory` in
  `app/variables.tf`); Fargate allows only some memory sizes for each CPU size.
- **`fakecspace`** (only with the simulated CollectionSpace): 0.25 vCPU and 512 MB. Runs the simulator on port
  8180. One at a time, like the worker.

**Key policies** (design: Envelope encryption)
- The session key: `GenerateDataKey` and `Decrypt` for the web role.
- The job key: `GenerateDataKey` for the web role and `Decrypt` for the worker role.
- Both are limited to the matching `purpose` in the encryption context.
- The account can manage these two keys and delete them, but can't use them or grant their use.
  An administrator can't decrypt a saved password without first changing the key policy, which CloudTrail
  records.
- Each museum's staging key: used only by the web and worker roles, only through S3, and only for objects under
  that museum's `staging/<museum>/` and `audit/<museum>/` (its policy refuses any other encryption context,
  `aws:s3:arn`). As with the other two keys, the account can manage it but not use it, so an administrator can't
  read staged files (which may be protected) or audit files without first changing the key policy. The roles' own policies
  allow every museum's key: both roles serve every museum, so nothing in IAM separates museums (design: One
  deployment for several museums). With Bucket Keys off, CloudTrail records each file's use of its key.

**Tags.** Every resource is tagged `project=bmu` and `environment=<env>`, so Cost Explorer can show the BMU's
costs.

## Terraform

- **Two configurations per environment.** `registry` (the image repository) and `app` (everything else). The image
  has to be pushed between them, so they are applied in turn. A third, `ci`, is once per account (CI's sign-in to
  ECR Public, above), and a fourth, `rehearsal`, only for a rehearsal in a personal account (above).
- **Versions.** Terraform 1.10 or later and the AWS provider 6.x. `.terraform.lock.hcl` in each folder pins the
  exact provider version (6.67.0 now) for Macs and Linux.
- **State.** Terraform's record of what it created lives in S3, in the same account:
  `s3://bmu-tfstate-<account>-<region>/bmu/<env>/registry.tfstate` and `app.tfstate`. The bucket is versioned
  and private, and a lock file beside the state stops two applies at once. `./bmu aws` passes these settings to
  `terraform init`, so nothing account-specific is in the code. The bucket is shared by every BMU environment in the
  account, and each environment's deployer may read and write only its own `bmu/<env>/` (PA2): an administrator of the
  account makes the bucket and sets it to private and versioned (the first `./bmu aws` command with the account's
  administrator profile does it: `personal-dev`'s, or `ADMIN_PROFILE` for `rehearsal-vpc`, `pipeline` and `ci-role`).
  A deployer only checks it, and stops with a message if it isn't ready.
- **One account only.** Each configuration is told the environment's account number and refuses to run against
  any other. `./bmu aws` also ignores access keys left in the shell, so only the profile's sign-in is used.
- **Settings.** `./bmu aws` passes the environment's settings (`deploy/environments/`) as variables;
  `app/variables.tf` lists them. `protect_data = true` (set `PROTECT_DATA=true` in the settings file) is for an
  environment whose data matters: tables can't be deleted, `destroy` won't empty the buckets, the KMS keys wait 30
  days (not 7) before they are deleted, with `FRONT_DOOR=alb` the WAF is on unless `WAF_ENABLED=false`, and `./bmu aws destroy` refuses
  to start. To destroy such an environment on purpose, set `PROTECT_DATA=false`, deploy, then destroy.
- **`AUDIT_OBJECT_LOCK=true`** (production only; needs `PROTECT_DATA=true`): S3 Object Lock for the staging bucket,
  with no default retention, and each audit file written with a one-year governance retention (`s3.tf`; design:
  Retention and audit, Tamper resistance). The deployer needs `s3:PutBucketObjectLockConfiguration`, in the deployer
  policy since 1 December 2026: Operations adds it to an existing deployer role before the first such deploy. **It
  can't be undone:** S3 never turns Object Lock off for a bucket, and setting it back to `false` only stops new audit
  files getting a retention. **Tearing down production** then needs an account administrator with
  `s3:BypassGovernanceRetention` to delete the audit files' versions (each with the bypass header) until a year after
  the last audit write, or waiting out that year; `destroy` can't empty the bucket before then, even with
  `PROTECT_DATA=false`. Never set it for `ucb-qa` or a personal environment.
- **`AUDIT_TRAIL=true`**: the BMU's own CloudTrail trail of every write to the audit table and to `audit/` in the
  staging bucket (`trail.tf`; design: Retention and audit, Tamper resistance), so that a change made outside the app
  shows who made it. Control Tower's organisation trail records management events only, not these writes. The
  deployer needs the deployer policy's `AuditTrailList` and `AuditTrail` statements (December 2026): Operations
  re-attaches parts 2 and 3, and an administrator applies the environment's pipeline root again, before the first
  such deploy. It can be turned on in `ucb-qa` to try it (its bucket is emptied by `destroy` there; testing checklist
  section 49); with `AUDIT_OBJECT_LOCK` too (production), the trail's log files are locked for a year and its bucket
  can't be emptied before then. Data events are charged per event; the audit writes are few.
- **`ALERT_EMAIL`**: turns the alarms on and says where they are emailed (`alerts.tf`; design: Deploys, Alarms). One
  address; empty, no alarms. It is personal data, so it goes only in SSM
  (`./bmu aws settings set --env <env> ALERT_EMAIL <address>`) or the `.local.conf`; a committed file with it is refused.
  - **Before the first such deploy**, Operations attaches the deployer policy's new parts 2 and 3 (`Alarms` and
    `AlertTopic`, December 2026), and an administrator applies the environment's pipeline root again. Without them the
    deploy fails with `AccessDenied`.
  - **After it**, AWS emails the address a link, which expires after 3 days. Nothing is sent until it is opened;
    `./bmu aws status` says whether it was. For a mailing list, first check that it takes mail from outside: a bounced
    confirmation seems to stop AWS writing to that address, without an error (found with Serena's, December 2026).
    Every alarm email also has an unsubscribe link that works for whoever has the email.
  - **To try it** in `ucb-qa` without breaking anything, set one alarm off by hand; CloudWatch puts it back by itself:
    `aws cloudwatch set-alarm-state --alarm-name bmu-qa-run-failed --state-value ALARM --state-reason "Test"`.
  - **A deploy during a run** stops that job as "worker stopped", so it also sends *run-failed*.
- **`CERTIFICATE_ARN`** (with `FRONT_DOOR=alb`; as Serena's D310): a certificate Operations already has in ACM, such as
  their wildcard for the campus domain, which the load balancer takes in place of the BMU's own. The registry then
  requests none, so there's no validation record to add. The deploy (or the pipeline's plan) goes on only if the
  certificate is in the environment's region and account, `ISSUED`, and names `DOMAIN_NAME`, exactly or as a wildcard
  one label up (`*.example.edu` covers `bmu-qa.example.edu`). It must be one ACM issued (ACM renews it), not an
  imported one. The BMU never changes or deletes it: the deployer's ACM writes need the `project=bmu` tag, which it
  doesn't have. Like `DOMAIN_NAME`, it goes only in SSM (`./bmu aws settings set --env <env> CERTIFICATE_ARN <arn>`)
  or the `.local.conf`, never in a committed file. An environment that had the BMU's own certificate moves in two
  runs, since ACM won't delete a certificate in use: the first moves the load balancer to `CERTIFICATE_ARN`'s and
  keeps the BMU's own, under the name it was issued for (`DOMAIN_NAME` may change at the same time), saying so; the
  next deletes it (in the pipeline, a run that changes only the registry, then a run for the rest, if any).
- **CollectionSpace servers must be HTTPS.** Each user's password is sent to them with every request, so
  `./bmu aws`, Terraform and the app all refuse an `http://` server; only the simulated CollectionSpace is HTTP.
- **`REQUIRE_CLEAN=true`** (stage 2): `deploy`, `pause`, `resume` and `allow-my-ip` refuse a checkout with changes or
  untracked files, and, after fetching `origin/main`, one whose HEAD isn't on it. Only what is on `main` is deployed.
- **Running Terraform yourself.** `./bmu aws init` initializes both folders against the environment's state.
  After that, `terraform -chdir=deploy/terraform/app state list` and other read-only commands work as usual,
  with `AWS_PROFILE` set. For changes, use `./bmu aws deploy`, which supplies the variables.

## Cost

These are rough us-west-2 prices.

| State | Cost | Main items |
| --- | --- | --- |
| Running | About **$2.10 a day** (about $62 a month) | The load balancer (about $16 a month), the worker (about $29), the web app (about $9), two public IPv4 addresses (about $7) and the KMS keys ($1 a month each: two, plus one per museum). CloudFront, DynamoDB, S3, KMS requests (one per file, with Bucket Keys off) and the logs cost cents at test volumes. |
| Paused | About **$0.65 a day** | The load balancer and the KMS keys still bill. |
| Destroyed | Nothing | — |

With `FRONT_DOOR=alb` there is no CloudFront; the WAF adds about $10 a month, and in an existing VPC there are no
public IPv4 addresses for the tasks (the NAT gateway is the VPC owner's).

The alarms (`ALERT_EMAIL`) add about $2 a month: their KMS key ($1), and $0.10 for each alarm and $0.30 for each metric.

The simulated CollectionSpace adds about $13 a month while running (its task, about $9; a public IPv4 address,
about $3.60; the DNS namespace, about $0.60) and nothing while paused, except the namespace.

The `bmu-monthly` budget ($25), which you created in the Billing console when setting up the account, emails you
if a month heads past it. Pause or destroy the environment between test sessions.

## Stage 2: UC Berkeley's account

`ucb-qa.conf`: the cspace account, us-west-2, in Operations' dev/QA VPC (next section), with PAHMA's QA
CollectionSpace, `FRONT_DOOR=alb`, the WAF, and `REQUIRE_CLEAN=true`. Nothing in the Terraform code names an account,
and no state is moved between accounts: everything is created fresh there. Steps 1 to 5 are how it was first deployed,
from a laptop (testing checklist section 23); since then its settings are in SSM (`SETTINGS=ssm`) and its deploy
pipeline deploys it (step 6).

1. **Sign-in.** A profile `bmu-qa-deploy` in `~/.aws/config` that takes the role `rtl-BmuQaDeployer` (`role_arn`)
   from your IAM Identity Center profile (`source_profile`), with `region = us-west-2` and
   `duration_seconds = 3600` (AWS refuses less than 900). The role's policy is `deploy/iam/bmu-deployer-policy.json`
   (`deploy/iam/README.md`). Sign in through the source profile's session (`aws sso login --sso-session <name>`, or
   `--profile <source profile>`), not `--profile bmu-qa-deploy`, which has no sign-in of its own; then
   `aws sts get-caller-identity --profile bmu-qa-deploy` ends in `assumed-role/rtl-BmuQaDeployer/…`. Its sessions
   last an hour; a deploy that outlasts one fails with an expired token and continues when run again.
2. **Settings.** `ucb-qa.local.conf` (not committed) holds the account, the VPC and its subnets, the name from
   Operations (`DOMAIN_NAME`, `bmu-qa.<domain>`) and `ALLOWED_CIDRS` (campus and VPN): the list is in
   `ucb-qa.conf`'s comments.
3. **First deploy, from a clean checkout of `main`:** `./bmu aws deploy --env ucb-qa`. It creates the image
   repository and requests the certificate, prints the certificate's validation record (a CNAME) and stops: Operations
   adds the record once. When the certificate is issued, run the deploy again: it builds the image, applies the app,
   and prints the load balancer's DNS name, which Operations points `DOMAIN_NAME` at.
4. **The read-only account.** `./bmu aws reader-secret pahma --env ucb-qa` (PAHMA QA's `BMU_Reader` account).
5. **After a destroy**, the certificate is requested again under the same name and uses the same validation record,
   but the new load balancer has a new DNS name: Operations repoints the name's record (BQ32).
6. **The deploy pipeline** (testing checklist section 33). Three more sign-ins in UC Berkeley's account:
   - `rtl-BmuQaSettings`, a role that reads and writes only `/bmu-qa/settings/*` in SSM, never `REAL_DATA_ACCOUNT`
     (`deploy/iam/bmu-settings-policy.json` for `qa`): a profile in `~/.aws/config` like `bmu-qa-deploy`'s, named in
     `ucb-qa.local.conf` as `SETTINGS_PROFILE`. `settings push`, `settings set`, `pause` and `resume` run as it.
   - An administrator of the account, which Richard isn't: an Operations administrator runs `./bmu aws pipeline
     --env ucb-qa` once, from their own clone of the repository, with their own administrator sign-in and
     `gh` signed in as an administrator of the repository. Their `ucb-qa.local.conf` holds only `ADMIN_PROFILE`: the
     other settings come from SSM. It was done this way on 17 November 2026, as for Serena's pipeline. `settings delete`
     and `pipeline destroy` need one too.
   - The plans are read in the AWS console (or with `aws logs tail`) with the RTL-Developer permission set, which can
     read the log group `/pipeline/bmu-ucb-qa`; `rtl-BmuQaDeployer` can't.

`PROTECT_DATA` stays false until acceptance passes, then true before PAHMA staff use it. The personal environments are
unaffected.

## Deploying into an existing VPC

Where the account's network is Operations' (UC Berkeley's dev/QA VPC), the BMU doesn't create a VPC. Put the VPC's IDs
in the environment's `.local.conf`, which isn't committed (they identify the account's network; `./bmu aws` refuses
them in the committed `.conf`), before the environment's first deploy:

```bash
VPC_ID=vpc-...                               # the VPC
APP_SUBNET_IDS="subnet-...,subnet-..."       # its private subnets behind its NAT gateway, in two zones: the tasks
LB_SUBNET_IDS="subnet-...,subnet-..."        # FRONT_DOOR=alb: its public subnets, in two zones, for the load balancer
                                             # (cloudfront: optional private subnets for the internal one; default: the app subnets)
CREATE_GATEWAY_ENDPOINTS=false               # true only if the VPC has no S3 and DynamoDB gateway endpoints yet
```

- **What changes.** The tasks run in the app subnets without public IPs and reach CollectionSpace and AWS through
  the VPC's NAT gateway (so the simulated CollectionSpace's image build, which needs IPv4 to PyPI, is unaffected).
  The load balancer goes in the load balancer subnets: with `cloudfront`, an internal one that CloudFront reaches
  through its VPC origin, which needs the VPC to have an internet gateway (one with a NAT gateway does); with `alb`,
  an internet-facing one in the public subnets. Terraform checks that each subnet is in the VPC.
- **The S3 gateway endpoint** (`FRONT_DOOR=alb`). The staging bucket takes the tasks' own writes only through the
  VPC's S3 gateway endpoint (`aws:SourceVpce`); Terraform finds the VPC's endpoint, and the plan fails if it has none.
  The app subnets' route tables must be among the endpoint's, or those writes leave through the NAT gateway and are
  refused, and its policy must allow the BMU's buckets (vpc-devqa's: AWS's default, allowing everything; checked
  November 8, 2026). If Operations ever narrows that policy, the BMU's thumbnails and audit files fail with
  `AccessDenied`.
- **What it creates there.** The BMU's three security groups (four with the simulator) and, if asked, the two
  gateway endpoints on the app subnets' route tables, all tagged `project=bmu`. Nothing else in the VPC is created or
  changed, and `./bmu aws destroy` removes only those.
- **Cost.** No public IPv4 addresses (about $7 a month less); the NAT gateway's data charges are the VPC owner's.
  S3 and DynamoDB traffic avoids them only through gateway endpoints.
- **No switching.** Moving a deployed environment between its own VPC and an existing one replaces its load
  balancer, security groups and services; destroy it first, or use another `BMU_ENV_NAME`.
- **The deployer.** In UC Berkeley's account, a role with only `deploy/iam/bmu-deployer-policy.json`, which can't
  create or change a VPC, subnets, routes or gateways, nor anything of CloudFront: in that account the front door
  is `alb`, with the regional WAF.

## Settings in SSM Parameter Store

An environment's settings can be kept in SSM Parameter Store in its own account instead of in the files on one
person's computer, so that everyone who deploys it, and later the deploy pipeline's build, reads the same values
(design: Deploys, BP4). Every environment the pipeline deploys will; `personal-dev` keeps its files.

- **Switching it on.** Add `SETTINGS=ssm` to the environment's `.local.conf` (or its `.conf`). From then on every
  `./bmu aws` command reads the settings from SSM, from one String parameter, the settings document
  `/bmu-<BMU_ENV_NAME>/settings/all` (below), except `AWS_PROFILE`, `AWS_REGION`, `BMU_ENV_NAME`, `ADMIN_PROFILE`, `SETTINGS` and `REQUIRE_CLEAN`, which always
  come from the files. Its `ACCOUNT_ID` in SSM must be the account it's in. A command whose files disagree with SSM
  says so ("the files on this computer differ from SSM in …") and uses SSM's.
- **SSM is the one copy.** Once an environment's settings are in SSM, a developer's files are only a copy, which may
  be out of date: anyone with access may change a setting in SSM, Operations too, in the AWS console or with
  `aws ssm put-parameter`, and nobody has to tell anyone. No command copies a whole set of files over SSM's.
- **One document (decided 21 November 2026).** The settings are one parameter, `/bmu-<BMU_ENV_NAME>/settings/all`,
  so that Operations can see and change them all at once in the AWS console (Systems Manager › Parameter Store › the
  parameter › Edit). One line per setting, `NAME="value"`, as in the `.conf` files, and comments (`#`, at the start of
  a line or after a space), which stay. A line `NAME=""` sets the setting to nothing, and `settings push` leaves it so.
  It is read as data, never run: a line that isn't a comment, a blank or `NAME="value"` for a setting `./bmu aws`
  reads, a setting given twice, a value with `"`, `$`, `` ` ``, `\`, `'` or a curly quote in it, stops every command
  (and the pipeline's plan, before Terraform) with the line's number. A value read from SSM that could run in a
  `.local.conf` (from before the document too, or in `RUNNING`) is refused before `pull` writes anything, and a read
  that AWS refuses or throttles stops the command; it never counts as "no settings". SSM keeps each version of the document (the console's History
  tab), and CloudTrail records who saved it. `RUNNING` and `REAL_DATA_ACCOUNT` stay parameters of their own beside it,
  so that editing the document can't change them. A standard parameter holds up to 4 KB; the settings are about 1 KB.
- **Putting them there.** `./bmu aws settings push --env <env>`, as the account's administrator (`ADMIN_PROFILE`, as
  for `rehearsal-vpc`), or as `SETTINGS_PROFILE` where the environment has one (below): it adds the settings SSM
  doesn't have yet from the `.conf` and `.local.conf` on this computer, listing them and asking first, even with
  `BMU_AWS_YES=1`. A setting SSM already has stays as SSM has it (push lists any the files here disagree with, and
  names `set` and `pull`), so out-of-date files never undo someone's change.
- **Changing one.** `./bmu aws settings set --env <env> ALLOWED_CIDRS "<cidr>,<cidr>"`, as `SETTINGS_PROFILE` or the
  administrator: it shows the old and new value, asks first (even with `BMU_AWS_YES=1`), writes that one setting to
  SSM and to the `.local.conf` here, and touches nothing else, so another person's change stays: it rewrites that
  setting's line in the document and keeps every other line, comments included. If someone saved the document between
  its read and its write, it stops, and changes nothing. (SSM has no conditional write, so a save in the instant
  between that check and the write could still be replaced; the History tab keeps it.) With no value it
  removes the setting. It refuses `RUNNING`, `REAL_DATA_ACCOUNT` and `ACCOUNT_ID`, and a value that isn't one the
  setting takes (true or false, for example). The next deploy applies the change.
- **Bringing the files here up to date.** `./bmu aws settings pull --env <env>`, as the deployer: it writes each
  setting SSM has that the files here don't (and, as empty, one SSM no longer has) into the `.local.conf`, and lists
  them. It changes nothing in SSM, and keeps the profiles and `SETTINGS`, which are always the files'.
- **Looking at them.** `./bmu aws settings show --env <env>`, as the deployer, lists them with the document's version,
  marking any the files here disagree with (then naming `pull`). `./bmu aws status` says where an environment's
  settings are.
- **From one parameter per setting to the document.** An environment set up before the document (`ucb-qa`, the
  rehearsal) keeps working: every command reads its parameters as before, and `show` says so. `set` and `push` refuse
  until `./bmu aws settings migrate --env <env>`, as `SETTINGS_PROFILE` or the administrator, moves them: it shows the
  document it would write from SSM's values (never the files'), asks, writes it, checks it reads back, and only then
  deletes the old parameters. `RUNNING` and `REAL_DATA_ACCOUNT` stay as they are, and a parameter `./bmu aws` doesn't
  read is left alone.
- **Deleting them.** `./bmu aws settings delete --env <env>`, as the administrator, once the environment is destroyed
  (a rehearsal's VPC too): it refuses while any of its Terraform state holds resources, and asks you to type the environment's name. The
  files stay.
- **The deployer only reads them.** Its policy allows `ssm:DescribeParameters` and `ssm:GetParameters` on
  its environment's `parameter/bmu-<env>/settings/*`, nothing else in SSM. So in an environment with `SETTINGS=ssm`, a command that would
  save a setting stops and says what to change instead: `allow-my-ip` (it names the `settings set` command that adds
  the address to `ALLOWED_CIDRS`), and a first deploy with no `ALLOWED_CIDRS`. `rehearsal-vpc`, which runs as the
  administrator, saves the VPC's IDs to SSM as well as to the `.local.conf`.
- **A role for the settings (`SETTINGS_PROFILE`).** Where the person deploying isn't the account's administrator
  (`ucb-qa`, in UC Berkeley's account), a role that can read and write only that environment's settings, and never
  `REAL_DATA_ACCOUNT`, pushes and shows them and sets `RUNNING`: `SETTINGS_PROFILE` in the `.local.conf` names its
  profile (`deploy/iam/bmu-settings-policy.json`, filled in for the environment; `deploy/iam/README.md`). Like the other profiles, it is always
  read from the files. Without it, all of this is `ADMIN_PROFILE`'s.

The values are private but not secret (the account number, Operations' VPC and subnets, the allowed ranges, the
BMU's name): no password or key is ever a setting.

Two settings are in SSM only, never in the files or the document, and `settings push` leaves them alone: `REAL_DATA_ACCOUNT`, the
account an administrator confirmed for UC Berkeley data (`./bmu aws pipeline` writes it), and `RUNNING`, whether the
services run in an environment with a deploy pipeline (`./bmu aws pause` and `resume` write it). `settings show`
marks both.

## The deploy pipeline

An environment with UC Berkeley data is deployed by its pipeline, not from someone's laptop (design: Deploys, BP1 to
BP14; modelled on Serena's). Someone starts it in GitHub, it plans in AWS CodeBuild in the environment's own account,
a reviewer reads the plan there and approves it in GitHub, and the apply applies exactly that plan. Terraform's plans
never reach the public repository's Actions logs.

**What it is.**

- `.github/workflows/deploy.yml`, started by hand (Actions › Deploy › Run workflow), from `main`, choosing the
  environment (`personal-rehearsal`, `ucb-qa` or `ucb-prod`). One run at a time per environment.
- Two GitHub environments per AWS environment, which you make first (repository Settings › Environments):
  `<env>-plan` (deployments from `main` only, no reviewer) and `<env>` (from `main` only, with required reviewers and
  "Prevent self-review", unless the environment's committed `.conf` says `ALLOW_SELF_REVIEW=true`, for QA only; an
  environment with the simulated CollectionSpace may allow it without). Production's `ucb-prod` also needs "Allow
  administrators to bypass configured protection rules" turned off, and its reviewers are Operations alone (PA5):
  anyone may start the plan, only Operations approves the apply. Each gets the secret `AWS_ROLE_ARN` and the
  variable `AWS_REGION`, which `./bmu aws pipeline` offers to set with `gh`.
- `deploy/terraform/pipeline`, the pipeline's AWS side, applied by `./bmu aws pipeline` as the account's
  administrator (`ADMIN_PROFILE`), never by the deployer: the roles `pipeline-bmu-<env>-plan` and `-apply`, which
  only the matching GitHub environment's jobs can assume, each able only to start its own CodeBuild project and read
  its status; the projects `pipeline-bmu-<env>-plan` and `-apply` (ARM, Docker, no VPC, the public repository at the
  run's commit); the build's role `pipeline-bmu-<env>-build`, with the deployer policy's parts as Operations attaches
  them (and, with the simulator, `iam/bmu-simulator-dns-policy.json`), denied reading or setting any secret's value,
  changing any SSM parameter and writing the pipeline's, the rehearsal's or CI's Terraform state; the log group
  `/pipeline/bmu-<env>`, kept a year; and the private bucket `pipeline-bmu-<env>-plans-<account>-<region>`, whose
  plans are deleted after 7 days. Its state is `bmu/<BMU_ENV_NAME>/pipeline.tfstate`. GitHub's OIDC provider is made
  only where the account has none; in UC Berkeley's account, Operations owns it, outside both apps' Terraform
  (since 1 December 2026), so the pipeline uses it.
- `deploy/pipeline/`: the buildspecs, `prepare.sh` (Terraform at CI's version, checked against its SHA256; the commit
  checked to be on `main`) and `run-build.sh` (what the workflow's jobs run: it starts a build, waits, and reads only
  its exported counts).

**A run.** The plan job starts the plan build, which runs `./bmu aws pipeline-plan`: it plans the registry (image
repositories, certificate), builds and pushes the images tagged with the commit's first 12 characters (skipped if
already pushed), then plans the BMU, writing the plans' text to its log and saving the plan files. The job's summary
shows only the counts and a link to the build in the AWS console: sign in to the account and read the plan there. If
there are changes, the apply job waits for a reviewer in the GitHub environment `<env>`; once approved, the apply
build runs `./bmu aws pipeline-apply`, which applies exactly those files (the same commit, at most 24 hours old, and
Terraform refuses a plan whose state has changed). A run with no changes needs no approval: it is the check that the
environment matches `main`. If the registry changes (a new environment, a new certificate), that run applies only the
registry: run it again for the rest. A certificate not yet issued stops the run at its validation record, which is
in the plan build's log.

**Production takes only what QA ran first (BP14, as Serena's DP9).** An environment whose committed `.conf` names
`PREPRODUCTION` (`ucb-prod.conf`: `PREPRODUCTION=ucb-qa`) is deployed only at a commit whose deployment to that
environment succeeded. The workflow's first job, `deploy/pipeline/check-preproduction.sh`, asks GitHub's Deployments
API, before any job names a GitHub environment or signs in to AWS; a refused run touches neither. GitHub records a
deployment to `ucb-qa` when a `ucb-qa` run's apply job ends, so a commit whose `ucb-qa` run had no changes (its apply
skipped) has none: deploy the next commit that changes QA, or run production from a commit QA applied.
`PREPRODUCTION` goes only in the committed file (`./bmu aws` refuses it in a `.local.conf`), must name another
environment, and can't go with `ALLOW_SELF_REVIEW=true`.

**What changes for `./bmu aws` once an environment has a pipeline.** `deploy` from a laptop is a break-glass deploy:
it asks you to type "break glass", and is only for when the pipeline is broken and a deploy is urgent; the next
pipeline run confirms the environment matches `main`. `pause` and `resume` set `RUNNING` in SSM, as `SETTINGS_PROFILE` or
the account's administrator, and the next pipeline run applies it. `allow-my-ip` refuses (the allowed ranges are a setting:
change them with `settings set`, then run the pipeline). `status` says the pipeline deploys it. `plan`,
`logs`, `url`, `reader-secret` and `destroy` are as before; after a destroy, `./bmu aws pipeline destroy` deletes the
pipeline, then `settings delete`.

**UC Berkeley data only in UC Berkeley accounts.** For an environment with a real CollectionSpace, `./bmu aws
pipeline` asks the administrator to type the account's number and records it as `REAL_DATA_ACCOUNT` in SSM; the
builds refuse UC Berkeley data without it. A deploy from a laptop of such an environment asks the person deploying to
type the account's number every time.

**Secrets never pass through a build.** Terraform creates each secret empty, and an administrator sets it from a
laptop: `./bmu aws reader-secret`, or, with the simulated CollectionSpace, `./bmu aws sim-secrets` after the first
pipeline run (a deploy from a laptop sets the simulator's account itself). The apply build's log ends with the
command to run if one isn't set.

**Making one.** As the account's administrator, for an environment with `SETTINGS=ssm` whose settings are pushed:

```bash
./bmu aws pipeline --env <env>
```

It checks through GitHub's API that both GitHub environments exist with their rules (signed in with `gh` as an
administrator of the repository), asks for the account's number if the environment has UC Berkeley data, shows
Terraform's plan and asks, then offers to set the GitHub environments' secret and variable. `./bmu aws pipeline
--env <env> destroy` deletes it (and GitHub's OIDC provider, if this pipeline made it: answer no if anything else in
the account uses it); then delete the two GitHub environments. Testing checklist section 32 proves it on
`personal-rehearsal`; section 33 moves `ucb-qa` onto it, where an Operations administrator runs `./bmu aws pipeline`
from their own clone ("Stage 2: UC Berkeley's account", step 6).

## Rehearsing the deploy in your own account

Before Operations attaches the deployer policy, the deploy can be tried in a personal account as a role with only
that policy, so that a missing permission shows up there, not as a round trip with Operations. The environment
`personal-rehearsal` (`REHEARSAL=true`) is that rehearsal: the simulated CollectionSpace only, deployed into a VPC like
Operations', as the deployer, with stage 2's front door (`FRONT_DOOR=alb`, the WAF). Its `DOMAIN_NAME`, in
`personal-rehearsal.local.conf`, is a name in a Route 53 zone of the personal account (BQ23); you add its two records
by hand, as Operations will.

1. **What Operations provides.** Sign in as the account's administrator (`aws sso login --profile bmu-personal`), then
   `./bmu aws rehearsal-vpc --env personal-rehearsal`. Terraform (`deploy/terraform/rehearsal`, state
   `bmu/devqar/rehearsal.tfstate`) makes a VPC with two public and two private subnets and a NAT gateway, and the role
   `rehearsal-devqar-deployer` with the policy's parts for `devqar` as managed policies, exactly as
   `deploy/iam/split-policy.py --env devqar` makes them (and as it makes `qa`'s and `prod`'s for Operations), and the app roles' permissions boundary,
   `rtl-BmuDevqarRoleBoundary`, as Operations makes `rtl-BmuQaRoleBoundary` (`deploy/iam/README.md`). It also
   makes the account's Terraform state bucket, if there is none yet: the deployer may only read its settings. It saves `VPC_ID`, `APP_SUBNET_IDS` and `LB_SUBNET_IDS` in `personal-rehearsal.local.conf` and prints the
   deployer's profile for `~/.aws/config` (`bmu-rehearsal-deploy`, which signs in through `bmu-personal`, then
   takes the role).
2. **The deploy, as the deployer.** `./bmu aws deploy --env personal-rehearsal`. Everything `./bmu aws` does for this
   environment, but `rehearsal-vpc`, uses the deployer's profile. The first deploy stops at the certificate's validation
   record: add it in Route 53, wait for ISSUED, deploy again, then add the name's record (a CNAME to the load balancer's
   DNS name it prints). Its sessions last an hour (role chaining), like `rtl-BmuQaDeployer`'s; a deploy that outlasts one fails with an expired token and continues when run again.
3. **Each `AccessDenied`** is the policy's: fix `deploy/iam/bmu-deployer-policy.json`, run
   `./bmu aws rehearsal-vpc --env personal-rehearsal` again (it updates the role's policies), and continue the deploy.
4. **Afterwards**, `./bmu aws destroy --env personal-rehearsal` (as the deployer), then
   `./bmu aws rehearsal-vpc --env personal-rehearsal destroy` (refused while the BMU is still deployed).

It costs about $3 a day while it exists, mostly the NAT gateway, which bills even while the BMU is paused. The role's
name and its policies' don't start with `bmu-`: the policy lets the deployer change `bmu-<env>-*` roles. Applying the rehearsal
is the administrator's alone; the deployer can't change its own role.

## CI's sign-in to ECR Public

The Dockerfiles' base images come from Amazon ECR Public. Anonymous pulls there are limited per address, and GitHub's
shared runners can run out ("429 Too Many Requests: Data limit exceeded"), which fails the `bmut` job before any test
runs. Signed-in pulls have a much higher limit, so the `bmut` job signs in first when the repository has the Actions
variable `ECR_PUBLIC_ROLE_ARN`:

- **The role** (`deploy/terraform/ci`): `bmu-ci-ecr-public-pull`, which GitHub Actions assumes through OIDC (no stored
  key). Only workflows of this repository can assume it: the organization uses GitHub's immutable OIDC subjects, so
  the trust names the repository by its IDs (`repo:ets-berkeley-edu@283538/cspace-bulk-media-uploader@1391463041:*`;
  `gh api repos/OWNER/REPO/actions/oidc/customization/sub` prints a repository's), and
  it can do nothing but get an ECR Public pull token (`ecr-public:GetAuthorizationToken`,
  `sts:GetServiceBearerToken`). Sessions last an hour at most. It costs nothing.
- **Creating it**, once per account, with the environment's sign-in (`personal-dev`'s account for now; move it with
  the environments): `./bmu aws ci-role`. It uses the account's GitHub OIDC provider if it already has one, and
  otherwise creates it. State: `s3://bmu-tfstate-<account>-<region>/bmu/ci/ci.tfstate`.
- **The variable.** The command prints `gh variable set ECR_PUBLIC_ROLE_ARN ...`; run it. It's a variable, not a
  secret, but it isn't committed: it holds the account number, and the repository is public.
- **Without it** (before set-up, in a fork, or on a fork's pull request, which gets no OIDC token) the job pulls
  without signing in, as before. A failed sign-in does the same: the job goes on, and the sign-in step shows why.
- **Serena** can use the same role: add its subject prefix to `repositories` in `deploy/terraform/ci/main.tf`.

## Checking the Terraform code

CI (the `terraform` job in `.github/workflows/ci.yml`) runs the first three on every pull request and every push
to `main`, with the Terraform version pinned there. None of them needs an AWS sign-in.

- **`terraform fmt`.** From the repository: `terraform fmt -check -recursive deploy/terraform` lists files that
  aren't formatted; without `-check` it fixes them.
- **`terraform validate`.** It checks every resource and argument against the provider.
- **`terraform test`.** In `deploy/terraform/app`. It plans against a simulated AWS provider and checks names,
  the paused state, the allowlist, data protection, each museum's key and secret, and that bad input is refused
  (`tests/app.tftest.hcl`). In `deploy/terraform/ci`, the same for CI's ECR Public role (`tests/ci.tftest.hcl`).

To run `validate` and `test` on your computer, use a separate, empty Terraform folder (`TF_DATA_DIR`). A folder
that `./bmu aws` has already initialized points at the environment's state in S3, and `init -backend=false` would
still try to read it (and fail with a 403 when you aren't signed in):

```bash
(cd deploy/terraform/registry && export TF_DATA_DIR="$(mktemp -d)" &&
  terraform init -backend=false -lockfile=readonly && terraform validate)
(cd deploy/terraform/app && export TF_DATA_DIR="$(mktemp -d)" &&
  terraform init -backend=false -lockfile=readonly && terraform validate && terraform test)
(cd deploy/terraform/ci && export TF_DATA_DIR="$(mktemp -d)" &&
  terraform init -backend=false -lockfile=readonly && terraform validate && terraform test)
(cd deploy/terraform/rehearsal && export TF_DATA_DIR="$(mktemp -d)" &&
  terraform init -backend=false -lockfile=readonly && terraform validate && terraform test)
```
- **App checks.** `backend/tests/test_deploy.py` checks that the Terraform code matches the app: tables,
  settings, Demo tools off, key policies, and the production build in the image.
- **`./bmu aws plan`.** Against the real account: what a deploy would change.

## Not in this first round (design: Prototype plan)

- **No SQS.** The worker polls DynamoDB, as it does locally.
- **No thumbnail Lambda.** The web app makes TIFF thumbnails, as in the prototype, so its role can read staged
  files.
- **No custom domain behind CloudFront.** A `cloudfront` environment's address stays `*.cloudfront.net`; the BMU's
  own name comes with `FRONT_DOOR=alb`.
- **HTTPS to the load balancer is optional.** The hop from CloudFront to the internal load balancer is plain HTTP
  inside AWS's network until the environment has a domain for it. To turn HTTPS on: choose a name (such as
  `bmu-dev-origin.<a domain you control>`), request a DNS-validated ACM certificate for it in the environment's
  region, add a CNAME from that name to the load balancer's DNS name (the `alb_dns_name` output:
  `terraform -chdir=deploy/terraform/app output -raw alb_dns_name` after `./bmu aws init`), set `ORIGIN_DOMAIN` and `ORIGIN_CERTIFICATE_ARN` in the
  settings, and deploy. The load balancer then listens on 443 only and CloudFront checks the certificate. The hop
  from the load balancer to the web app stays HTTP inside the VPC.
- **Object Lock only in production.** The roles can't delete the audit files, and their versions are kept for a
  year, but without `AUDIT_OBJECT_LOCK` an administrator still can: it is for production only, since it would stop
  `./bmu aws destroy` from emptying a test environment's bucket. Without `AUDIT_TRAIL`, no record is kept of who
  wrote to the audit table or files.
- **No compression with `alb`.** CloudFront compressed answers; the load balancer doesn't, and the app doesn't
  either, so the built app's files arrive uncompressed (larger, not slower to matter on campus).
- **60-second requests** (`cloudfront`). CloudFront waits at most 60 seconds for an answer (more needs a quota increase). A
  request that waits longer on CollectionSpace, such as a sign-in while the QA server is slow, shows an error,
  though the app finishes it.
- **A deploy stops a running job.** On a deploy or pause the worker gets SIGTERM: a running job ends after the
  step in progress (a step still running after 90 seconds, such as a long upload, is cut off), as "worker stopped",
  with its saved sign-in deleted at once. Reschedule it to finish; the rerun checks what an unconfirmed step saved.
  Deploy between runs when you can.

## Checking a deployment, read-only

`scripts/smoke_check.py` checks a deployed BMU, production included, without changing anything. It sends only GET
requests, keeps no cookies and signs in to nothing, so it writes nothing to the BMU's tables or bucket and never
reaches CollectionSpace. It needs only Python's standard library:

```bash
python3 scripts/smoke_check.py --museum pahma                                   # production
python3 scripts/smoke_check.py https://bmu-qa.cspace.berkeley.edu --dist frontend/dist
```

It checks `/api/health` and `/api/env` (label, real CollectionSpace, museums), that the app's page and a reload of
an inner page are served with their script and style files, that signed-in endpoints answer 401 and unknown API
paths 404, that the app is a production build (no Demo tools: their pane's chunk isn't in the bundle), the security
headers, that `http://` sends you to `https://` (reported as information where port 80 doesn't answer, as on
`ucb-qa` and `ucb-prod`) and that the certificate has 30 days or more left. `--bundle` or `--dist` (a frontend build)
also checks that the served bundle is the expected build; `--allow-demo` accepts a Demo build. It exits 1 if any check
fails. `tests/test_smoke_check.py` runs it against the web app.

In a browser, `./bmu test-readonly https://bmu.cspace.berkeley.edu` runs `bmut/readonly`: the sign-in page with the
deployment's label and museums, every page sending you to sign in first, the tab's title and no console errors. They
never sign in either, and Chrome's network log must show only GETs (bmut/README.md, Read-only checks after a deploy).
After a production deploy, run both.

**What is not read-only.** Signing in to the BMU stores a session (with the password, encrypted), every signed-in
request updates it, and viewing a draft or the queue re-runs its checks against CollectionSpace and saves any result
that changed. None of this writes to CollectionSpace, but it writes to the BMU's tables: in production, check only
what this script and the read-only commands below can see. Never submit or run a job there to test it.

Also read-only, with AWS credentials: `./bmu aws status --env ucb-prod` and `./bmu aws logs --env ucb-prod web` (or
`worker`). Against CollectionSpace, as your own account: `scripts/check_cspace.py` **without** `--create` (with it,
it creates records), and `scripts/check_cspace_roles.py`. `./bmu aws plan` is not on the list: Terraform locks the
state while it plans.

## If something goes wrong

- **"Not signed in to AWS", "No valid credential sources found" or "refresh cached SSO token failed".** The
  sign-in (8 hours) has expired. Run the `aws sso login` command that `./bmu aws` names (for a profile that takes a
  role from another, such as `bmu-qa-deploy`, it names that other profile's `--sso-session`; `aws sso login --profile
  bmu-qa-deploy` fails) and repeat the command; the failed command changed nothing. "Could not connect to the endpoint URL" for `oidc.….amazonaws.com`
  is the same renewal failing on the network (for example while changing networks or VPN): sign in again.
- **"No AWS profile '…' on this computer".** The environment's `AWS_PROFILE`, or the profile it takes its role from,
  isn't in `~/.aws/config`, so no sign-in can work. For an environment you deploy, add the profile (for `ucb-qa`:
  "Sign-in", above). `ucb-prod`'s `bmu-prod-deploy` is Operations' alone: without it, check production with the
  read-only checks above, or read the ECS services and the log groups `/bmu/prod/web` and `/bmu/prod/worker` with a
  profile that can.
- **"Docker isn't running".** Start Docker Desktop and run `./bmu aws deploy` again.
- **The first creation fails.** Terraform stops at the resource that failed, says why, and keeps what it
  already created.
  - Running `./bmu aws deploy` again continues from there.
  - Brand-new accounts sometimes fail once while AWS creates the ECS or load-balancer service roles; the
    second try works.
  - CloudFront can also refuse new distributions until AWS has verified a new account. AWS Support resolves
    that.
- **403 "open only to listed addresses"** (`cloudfront`), or **the connection times out** (`alb`). Your address
  changed: run `./bmu aws allow-my-ip`; or, in stage 2, connect from campus or the VPN.
- **"The certificate for <name> is PENDING_VALIDATION".** The deploy printed the validation record and stopped
  before the app. Operations (or you, in a rehearsal) adds the record; run the deploy again once
  `aws acm describe-certificate` says ISSUED. `FAILED` or `VALIDATION_TIMED_OUT` (72 hours): destroy and deploy
  again for a new request.
- **"'<env>' was deployed with FRONT_DOOR=…, but its settings now say …".** Put the setting back. To change the front
  door, destroy with the old setting, then deploy with the new one.
- **"deployed only from a clean checkout" or "isn't on origin/main"** (`REQUIRE_CLEAN=true`). Commit, move or delete
  what `git status` shows, check out `main` and pull, then run the command again.
- **"'<env>' was deployed with <museum> on <server>, but its settings now say …".** A museum's server changed in
  the settings files after the environment was deployed (see "Once deployed, a museum's server never changes"
  above). Nothing was changed. Put the setting back, or follow that section to move to another server.
- **"<museum> is no longer in the settings, but it has <n> unfinished job(s)".** A museum was taken out of
  `CSPACE_TENANTS` while it still has jobs that aren't Completed. Nothing was changed. Put it back; to remove it,
  first finish or delete its jobs.
- **"Set CSPACE_TENANTS, or TENANT and CSPACE_URL, not both".** A `.local.conf` still sets `TENANT` or `CSPACE_URL`
  while the settings file lists `CSPACE_TENANTS`. Move them into a `CSPACE_TENANTS` line in the `.local.conf`.
- **"This account already has a BMU environment named '<name>'".** The first use of an environment on this
  computer found Terraform state for that name in the account. If you deployed it, from another computer, another
  clone or before a `destroy`, answer yes. Otherwise answer no and set `BMU_ENV_NAME` in your `.local.conf`.
- **`destroy` stops at the VPC** (the BMU's own VPC). CloudFront removes its VPC origin's network interfaces in the background, and
  the VPC can't be deleted until they're gone. Run `./bmu aws destroy` again a few minutes later; Terraform
  continues where it stopped.
- **"Error acquiring the state lock".** An earlier run was interrupted. Check that no other deploy is running,
  then run `./bmu aws init` (it points Terraform at this environment's state) and
  `AWS_PROFILE=<profile> terraform -chdir=deploy/terraform/app force-unlock <the lock ID in the message>`.
- **An intern sees "The BMU can't check this against CollectionSpace now"**, for example "Couldn't load the
  languages list". The read-only account can't be used; the rest of the message says why. Staff are not affected.
  - "its secret can't be read": usually the secret was never set. This is normal after a first deploy, and after
    `destroy` and a new deploy. `./bmu aws status` then says "NOT SET" for that museum: run `./bmu aws reader-secret <museum>`, then reload
    the draft. If `status` says it is set, the web app's log says why it can't use it (the name of the error, never the
    secret): `./bmu aws logs web` and look for "the reader account's secret can't be used".
    `ResourceNotFoundException` means no value; `AccessDeniedException` means the web role isn't allowed to read
    it (a fault in `deploy/terraform/app/iam.tf`); `KeyError` or `JSONDecodeError` means the value isn't the
    user name and password `reader-secret` writes (for example, set in the console): run `./bmu aws reader-secret <museum>`.
  - "its secret has no user name or password yet": run `./bmu aws reader-secret <museum>`.
  - "CollectionSpace refused its sign-in": the password was changed in CollectionSpace or the account lost its
    role; set the secret again or ask the CollectionSpace administrator.
- **With the simulated CollectionSpace, records and finished jobs don't match.** The simulator lost its records when
  it restarted (a pause, a deploy). Expected: start new jobs. `./bmu aws logs fakecspace` shows when it started.
- **`AccessDenied` with the deployer role.** The deployer policy lacks a permission: note the action and resource
  (`deploy/iam/README.md`, When a deploy fails with `AccessDenied`). The failed step changed nothing after it;
  `./bmu aws deploy` continues once the role has it.
- **The app doesn't come up.** Run `./bmu aws logs web` or `./bmu aws logs worker`, and `./bmu aws status`.
