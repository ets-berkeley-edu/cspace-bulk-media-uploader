# The deployer's permissions (for Operations)

The IAM policy the person running `./bmu aws` (Terraform included) needs in a UC Berkeley AWS account, for the
BMU's stage 2 (`../environments/ucb-qa.conf`): a QA deployment in an existing VPC (`../README.md`, "Deploying
into an existing VPC") that uses PAHMA's QA CollectionSpace. Its front door is an internet-facing load balancer on
the BMU's own name with an ACM certificate and a regional WAF; there is no CloudFront.

Nothing here is secret: no account numbers, network IDs, addresses or keys. Account IDs are wildcards (`*`).

**One policy per environment (PA2, decided 30 November 2026).** QA and production share the cspace account, so each
environment's roles reach only that environment's resources: QA's only `bmu-qa…`, production's only `bmu-prod…`.
The policies are made from templates in which `@ENV@` stands for the environment's `BMU_ENV_NAME` (`qa`, `prod`). Every
write is limited to resources named `bmu-<env>` or `bmu-<env>-…` (secrets `bmu-<env>/…`, log groups `/bmu/<env>/…` and
`aws-waf-logs-bmu-<env>`, settings `/bmu-<env>/settings/…`, Terraform state `bmu/<env>/…`), or tagged both
`project=bmu` and `environment=<env>` wherever AWS allows it. Terraform tags everything it creates with both (its
default tags, in `../terraform/app` and `../terraform/registry`). An environment's name has no hyphen, so no other
environment's names start `bmu-<env>-`; `aws.sh`, `split-policy.py` and every Terraform root refuse one that does.

| File | What |
| --- | --- |
| `bmu-deployer-policy.json` | The deployer's policy, a template for every environment: the only copy, reviewed with the Terraform it permits. About 13,100 characters without whitespace once filled in |
| `split-policy.py` | Fills in an environment's name and splits the policy into the customer managed policies to attach (below) |
| `bmu-settings-policy.json` | The policy of a second, small role per environment, such as `rtl-BmuQaSettings`: reading and writing that environment's settings in SSM, nothing else (below); also a template |
| `bmu-simulator-dns-policy.json` | **Not for Operations.** Route 53 and Cloud Map for the simulated CollectionSpace's private DNS name, given only to the rehearsal's role (below) |

## The ask

For each environment, an IAM role with that environment's policy, attached as customer managed policies:

| Environment | `BMU_ENV_NAME` | Deployer role | Its parts | Settings role | App roles' boundary |
| --- | --- | --- | --- | --- | --- |
| `ucb-qa` | `qa` | `rtl-BmuQaDeployer` | `split-policy.py --env qa` | `rtl-BmuQaSettings` | `rtl-BmuQaRoleBoundary` |
| `ucb-prod` | `prod` | `rtl-BmuProdDeployer`: Operations only, for break-glass (PA2); the pipeline deploys production (PA5) | `split-policy.py --env prod` | `rtl-BmuProdSettings` | `rtl-BmuProdRoleBoundary` |

Create each environment's boundary policy before its role's new parts are used: the deployer may create and change the
environment's app roles only with it (below, The app roles' permissions boundary).

`rtl-BmuQaDeployer` has the same trust as `rtl-SerenaStage2Deployer` (assumed from the deployer's IAM Identity Center
session; 1-hour sessions), and production's the same. It is a separate policy, modelled on Serena's stage 2 deployer
policy, which doesn't change. Each environment's pipeline build role gets the same parts (below, Not covered).

**The parts.** A role's inline policies hold at most 10,240 characters and a customer managed policy at most 6,144
(whitespace not counted), so the policy goes in as three managed policies. They are made from
`bmu-deployer-policy.json` each time, never stored, for one environment:

```bash
python3 deploy/iam/split-policy.py --env qa
```

It writes `deploy/iam/out/bmu-qa-deployer-policy-part1.json` to `-part3.json` and `bmu-qa-settings-policy.json` (not
committed), the parts split between whole statements, each starting with the same region Deny, so that no part on its
own allows anything outside us-west-2. `--check` only checks that every committed environment's fits;
`backend/tests/test_deploy.py` checks the same in CI, and that QA's and production's never name each other's
resources, tags or state.

**Don't name the role `bmu-…`.** The policy lets the deployer create and change `bmu-<env>-*` roles (the web app's,
the worker's and the tasks' execution role), so a role with such a name could change its own permissions.

## The settings role (`rtl-BmuQaSettings`, `rtl-BmuProdSettings`)

Added 16 November 2026, for the deploy pipeline (`../README.md`, Settings in SSM Parameter Store, and "Stage 2: UC
Berkeley's account", step 6). `ucb-qa` keeps its settings in SSM under `/bmu-qa/settings/`, which the deployer and
the pipeline's build only read. Someone has to write them (`./bmu aws settings push` and `set`, and `RUNNING` for `pause` and
`resume`), and the person deploying isn't the account's administrator. So: a role **`rtl-BmuQaSettings`**, with the
same trust as `rtl-BmuQaDeployer`, and `bmu-settings-policy.json` filled in for `qa` (`out/bmu-qa-settings-policy.json`)
as its only policy (about 500 characters, one customer managed or inline policy). Production's, `rtl-BmuProdSettings`,
is the same for `prod`:

- `ssm:DescribeParameters` (names and metadata, never values; it has no resource to scope to);
- reading, writing, deleting and tagging parameters under `parameter/bmu-<env>/settings/*` in us-west-2, and nothing
  else in SSM or anywhere;
- an explicit Deny of writing `REAL_DATA_ACCOUNT`, the account an administrator confirmed for UC Berkeley data
  (`./bmu aws pipeline`): only an administrator sets it.

What a changed setting does still goes through the pipeline: the next run plans it, and a reviewer approves it.
Its profile is `SETTINGS_PROFILE` in `ucb-qa.local.conf`. Don't name it `bmu-…`, for the reason above.

## The app roles' permissions boundary (`rtl-BmuQaRoleBoundary`, `rtl-BmuProdRoleBoundary`)

Added 2 December 2026, with the split by environment (PA2). The deployer creates the app's three roles
(`bmu-<env>-web`, `-worker` and `-ecs-execution`) and writes their policies, so on its own the split couldn't stop
QA's deployer from writing a policy into a `bmu-qa-*` role that reaches production's tables, then running a task as
that role. A permissions boundary closes that: a managed policy that caps what a role can do, whatever its own policies
say. So, for each environment, a customer managed policy **`rtl-Bmu<Env>RoleBoundary`** (`rtl-BmuQaRoleBoundary`,
`rtl-BmuProdRoleBoundary`), made from `bmu-role-boundary-policy.json` (`out/bmu-<env>-role-boundary-policy.json`,
about 1,500 characters), and nothing attached to it: Terraform sets it as the three roles' boundary
(`../terraform/app/iam.tf`, `ROLE_BOUNDARY=true` in the environment's committed settings file).

- It allows only what the app's roles are given (`../terraform/app/iam.tf`, the key policies in `kms.tf`, and
  `AmazonECSTaskExecutionRolePolicy`), on the environment's own tables, buckets, keys (by tag), secrets, image
  repositories and log groups. No IAM or STS action. `backend/tests/test_deploy.py` checks both.
- The deployer may `CreateRole`, `PutRolePolicy`, `AttachRolePolicy` and `PutRolePermissionsBoundary` on
  `bmu-<env>-*` roles only when the role's boundary is that policy (`RolesOnlyWithTheBoundary`,
  `RolesAttachOnlyEcsExecution`), and may never delete a boundary or create or change any managed policy. So neither
  the deployer nor Terraform's state can loosen it: only Operations changes it.
- `ucb-qa`'s roles were made without it: its next deploy after Operations creates `rtl-BmuQaRoleBoundary` and
  attaches the new parts sets it on them (`PutRolePermissionsBoundary`), changing nothing else. Until both are done,
  don't deploy `ucb-qa` from a commit with `ROLE_BOUNDARY=true`: the old policy can't set a boundary, and the new one
  can't change the roles without it.

## How it was made

From Serena's stage 2 deployer policy (`ets-berkeley-edu/cspace-media-server`, `deploy/iam/serena-deployer-policy.json`):

- `serena` replaced by `bmu`; the Terraform state bucket is `bmu-tfstate-*`.
- **Kept, as Serena's:** the internet-facing load balancer and its web ACL (`LoadBalancerWebAcl`), the ACM
  certificate (`CertificateCreateTagged`, `CertificateTagged`), the regional WAF without IP sets (`Waf`), its logs
  (`WafLogDelivery`, and `aws-waf-logs-bmu-*` in `Logs`), and the `acm:` and `wafv2:` reads. The load balancer
  statements don't limit the scheme, so they allow an internet-facing one.
- **Removed**, because the BMU doesn't use them: CloudFront (the BMU has none in this account, so `cloudfront:*` is
  no longer exempt from the region Deny either), WAF IP sets, alarms (CloudWatch and SNS;
  added back in December 2026, below), writing SSM parameters, and the ETL token secrets' resource policies, with the
  reads for CloudFront and SNS.
- **Added**, because the BMU's architecture differs: the staging bucket takes uploads straight from the browser
  (`s3:PutBucketCORS`) and logs its access to a second `bmu-*` bucket (`s3:PutBucketLogging`).
- **Added November 2026, reading the environment's settings** (`SettingsRead`, and `ssm:DescribeParameters` in
  `ReadMetadata`): an environment with `SETTINGS=ssm` keeps its settings in SSM Parameter Store under
  `/bmu-<name>/settings/`, so that the deploy pipeline's build and a deploy from a laptop read the same values
  (`../README.md`, Settings in SSM Parameter Store). The deployer only reads them (`ssm:GetParameters`); the
  account's administrator writes them with `./bmu aws settings push` and `set`. Adding it changed parts 1 and 3; part 2 is
  unchanged.
- **Added December 2026, the audit trail** (`AuditTrailList`, `AuditTrail`): with `AUDIT_TRAIL=true`, Terraform makes
  the trail `bmu-<env>-audit` (`../terraform/app/trail.tf`). `cloudtrail:DescribeTrails` takes no resource, so it has
  a statement of its own on `*`; the writes are limited to that one trail. Its bucket is a `bmu-<env>-*` bucket, which
  `Buckets` already covers. Adding them changed parts 2 and 3; part 1 is unchanged.
- **Added December 2026, reading the pipeline's build logs** (`PipelineLogsRead`, as Serena's): the deployer may read
  (`logs:FilterLogEvents` and `logs:GetLogEvents` only) the log group of its UC Berkeley environment's deploy pipeline,
  `/pipeline/bmu-ucb-<env>` (`../terraform/pipeline/build.tf`), where the plan a reviewer approves is, so that the
  person deploying can read it from the command line (`pipeline-log`, `deploy-run`). It names that one group, not
  `/pipeline/*`, since other workloads share the account, and can't write to it or delete it: it is outside `/bmu/<env>/`,
  so the deployer can't remove the record of what it deployed. A personal environment's pipeline (`personal-rehearsal`)
  isn't covered: there the administrator reads it. Adding it changed parts 2 and 3; part 1 is unchanged.
- **Added December 2026, the alarms** (`Alarms`, `AlertTopic`): with `ALERT_EMAIL` set, Terraform makes four CloudWatch
  alarms and one SNS topic (`../terraform/app/alerts.tf`). The writes are limited to alarms named `bmu-<env>-*` and to
  the topic `bmu-<env>-alerts` and its subscriptions. The deployer can set an alarm's state, to test that the email
  arrives, but can't publish to the topic (`sns:Publish`). The log metric filters were already allowed (`Logs`), and the
  topic's key is covered by `KeyCreate`, `Key` and `KeyAlias`. Adding them changed parts 2 and 3; part 1 is unchanged.

- **Split by environment, 30 November 2026 (PA2):** the policy became a template, filled in for each environment, so
  that QA's roles can't change production's resources, settings, Terraform state, secrets or keys, nor production's
  QA's. Every `bmu-*` became `bmu-<env>` and `bmu-<env>-*` (and `bmu-<env>/*`, `/bmu/<env>/*`), and every tag condition
  requires `environment=<env>` beside `project=bmu`. The Terraform state bucket is shared by every environment in the
  account: each policy reads and writes only its own state (`bmu/<env>/*`) and only reads the bucket's settings, which
  an administrator sets (`../README.md`, Terraform state). So the deployer no longer has `s3:CreateBucket` or
  `s3:PutBucket*` on it, and `s3:GetBucket*` became the three reads it uses. QA's settings policy is unchanged.

Like Serena's stage 2 policy, it can't create or change a VPC, subnets, routes or gateways. In the existing VPC it
can create security groups and their rules, and the S3 and DynamoDB gateway endpoints (only when
`CREATE_GATEWAY_ENDPOINTS=true`), all tagged `project=bmu`.

## Where it can't be narrower

- ACM certificates have generated IDs: they are created and changed only with the `project=bmu` and
  `environment=<env>` tags. Web ACLs are limited by name (`bmu-<env>`); AWS's managed rule groups are named in `Waf` because a web ACL refers to them. WAF log
  delivery and CloudWatch Logs resource policies have no resource to scope to.
- Security groups, their rules and gateway endpoints have generated IDs; they are limited by both tags, and can be
  created in any VPC (the VPC is Operations', so it can't carry the BMU's tag).
- ECS task definitions and KMS key creation have no name-based resource to scope to (keys are limited by tag
  afterwards; their aliases by name).
- **What one environment's policy allows on another's (PA2).** None of these changes another environment's running
  service or data, and all are listed here so Operations can see them: registering task definitions and creating a
  cluster (no name to scope to); `logs:PutResourcePolicy` and the WAF log delivery calls (no resource); creating a KMS
  key (limited by tag as it's created); creating a security group in any VPC and a gateway endpoint on any route table
  (the VPC is Operations'); listing the state bucket's keys (names only); and the read-only calls below.
- Read-only `Describe`, `Get` and `List` calls are allowed account-wide: Terraform reads many attributes of each
  resource, the exact list changes with provider versions, and they return only metadata.
- `ssm:DescribeParameters` has no resource to scope to; it lists parameters' names and metadata, not their values,
  which `ssm:GetParameters` reads only under `parameter/bmu-<env>/settings/*`.
- `iam:PassRole` is limited to `bmu-<env>-*` roles and to ECS tasks, and those roles can do no more than their
  environment's permissions boundary allows (above); the only managed policy that can be attached is
  `AmazonECSTaskExecutionRolePolicy`.
- The deployer can read and write its environment's own secrets (`bmu-<env>/*`): `./bmu aws` sets them without showing or storing
  them. The KMS key policies keep the deployer from using the BMU's keys to read saved passwords or staged files
  (`../README.md`, Key policies).

## Not covered

- **DNS.** There is no Route 53 or Cloud Map in this policy. Route 53 appears only in the region Deny's exemptions
  (it is a global service), which allow nothing on their own. Operations adds the certificate's validation record
  once, and the BMU's name pointing at the load balancer, repointed after each destroy (BQ32).
- **The simulated CollectionSpace.** Its private DNS name (Cloud Map) needs Route 53 permissions that can't be limited
  to its own zone (hosted zones have generated IDs), so they aren't in this policy: only the rehearsal's role gets
  them (`bmu-simulator-dns-policy.json`). The UC Berkeley environment uses PAHMA's QA CollectionSpace, never the
  simulator; a deploy with `SIMULATED_CSPACE=true` as this role fails with `AccessDenied` on Route 53.
- **`./bmu aws ci-role`** (CI's ECR Public role and the GitHub OIDC provider) isn't for this role.
- **The deploy pipeline** (GitHub OIDC and CodeBuild; `../README.md`, The deploy pipeline). Its roles are made by the
  account's administrator with `./bmu aws pipeline`, not by this role. Its build role gets its environment's parts
  exactly as Operations attaches them, so a deploy by the pipeline needs nothing this policy doesn't allow. After the
  policy changes, the administrator applies the environment's pipeline root again so that its build role gets the new
  parts.
- **The Terraform state bucket's settings** (private, versioned, tagged): an administrator sets them once per account,
  as `./bmu aws rehearsal-vpc` or `pipeline` does with `ADMIN_PROFILE`. A deployer only checks them, and stops with a
  message if they aren't set.
- The role can't list its own policies (its IAM reads are limited to `bmu-<env>-*` roles). That's expected.

## Also needed from Operations, outside the policy

- **Service-linked roles.** If guardrails stop the deployer creating them: `AWSServiceRoleForECS`,
  and `AWSServiceRoleForElasticLoadBalancing`. They most likely exist in the account already.
- **The VPC's IDs.** The VPC, two private subnets in different zones behind its NAT gateway, and two public subnets
  for the load balancer, for `VPC_ID`, `APP_SUBNET_IDS` and `LB_SUBNET_IDS` in the environment's `.local.conf` (never
  committed); and whether the VPC already has S3 and DynamoDB gateway endpoints on the private subnets' route tables
  (`CREATE_GATEWAY_ENDPOINTS`). vpc-devqa has an S3 one on them, and no DynamoDB one.
- **The name and its DNS.** The BMU's name (`bmu-qa.<domain>`, for `DOMAIN_NAME`), the certificate's validation
  record (printed by the first `./bmu aws deploy`), and the name's record pointing at the load balancer.

## Rehearsed in a personal account first

`../terraform/rehearsal` makes a role with only this policy, filled in for the rehearsal's environment, attached as the same parts (plus, inline,
`bmu-simulator-dns-policy.json` for the simulator), and `./bmu aws` deploys the
BMU as that role into a VPC like Operations' in a personal account, with the simulated CollectionSpace
(`../README.md`, Rehearsing the deploy in your own account; `docs/testing-checklist.md`, section 24). What it can't
show: guardrails of UC Berkeley's account (service control policies, a permissions boundary), and anything already in
that account, such as the service-linked roles.

## When a deploy fails with `AccessDenied`

Note the action and resource in `docs/testing-checklist.md` (the section for the deploy into an existing VPC). The fix
goes into `bmu-deployer-policy.json` in a pull request; regenerate each environment's parts and send Operations the
parts that changed, for every environment's role.

What the deploy creates is in [`../README.md`](../README.md) ("What it creates") and in `../terraform/`.
