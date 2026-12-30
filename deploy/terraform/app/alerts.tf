# The alarms (var.alert_email; design: Deploys, Alarms; BQ13 B): the smallest useful set, emailed to one address
# through one SNS topic. Without alert_email there is no topic, key or alarm, so an environment whose deployer doesn't
# have the policy's Alarms and AlertTopic statements yet can still be deployed.
#
#   web-down        no healthy web task for 5 minutes (the load balancer's count)
#   worker-down     the worker hasn't run for 10 minutes, so no job starts (ECS's figures; no Container Insights)
#   run-failed      a job's run ended as Failed (the worker's log); a run that only needs attention, because some of its
#                   documents failed, is for museum staff to fix and sends nothing
#   cspace-refused  CollectionSpace refused an account: a museum's read-only account (the web app's log), or the
#                   submitter's own during a run (the worker's). Kept apart from run-failed, because the fix is a
#                   password, not the BMU or CollectionSpace (BQ13; Serena's #202)
#
# No alarm emails when it clears (no ok_actions). The two "down" alarms go into alarm, silently, while the environment is
# paused, so each resume would email that an outage nobody was told about is over: ./bmu aws status says whether the
# services run. For the other two, which only count log lines, clearing means nothing, and another failure while one is
# still in alarm (about 5 minutes) sends no second email: look at Finished jobs and the log. While the environment is
# paused, no alarm sends anything. The emails name no person, job or file.

locals {
  alarms           = var.alert_email != ""
  metric_namespace = "BMU/${var.env_name}"

  # The log lines the last two alarms count. The app's logs are plain text, so each pattern is a phrase in quotes that
  # the code writes for this (backend/bmu/worker.py, log_ending; backend/bmu/reader.py, refused); backend/tests/test_alarms.py
  # checks that it still does.
  log_alarms = {
    run-failed = {
      metric      = "RunsFailed"
      description = "A BMU job's run stopped and the job is Failed, for a reason other than CollectionSpace refusing its account. The log line gives the museum, job, run and code (backend/bmu/failures.yaml explains the codes): ./bmu aws logs worker."
      patterns    = { worker = "\"bmu.worker run failed:\"" }
    }
    cspace-refused = {
      metric      = "CollectionSpaceRefused"
      description = "CollectionSpace refused an account the BMU signed in with. In the web app's log: a museum's read-only account, most often because its password changed (./bmu aws reader-secret <museum>). In the worker's log: the submitter's own, whose job must be submitted again by someone who can sign in."
      patterns = {
        web    = "\"CollectionSpace refused the reader account\""
        worker = "\"bmu.worker run refused:\""
      }
    }
  }
  log_filters = merge([for alarm, a in local.log_alarms : {
    for service, pattern in a.patterns : "${alarm}-${service}" => { service = service, pattern = pattern, metric = a.metric }
  }]...)
  log_groups = { web = aws_cloudwatch_log_group.web.name, worker = aws_cloudwatch_log_group.worker.name }
}

# A key of its own: the BMU's other keys admit only its own roles (kms.tf), and AWS's own key for SNS can't be used by
# CloudWatch alarms. As with those keys, the account manages it but can't use it.
data "aws_iam_policy_document" "alerts_key" {
  count = local.alarms ? 1 : 0

  statement {
    sid       = "AccountManagesTheKeyButCannotUseIt"
    actions   = local.key_admin_actions
    resources = ["*"]

    principals {
      type        = "AWS"
      identifiers = [local.account_root]
    }
  }

  statement {
    sid       = "TheAlarmsPublishToTheTopic"
    actions   = ["kms:Decrypt", "kms:GenerateDataKey*"]
    resources = ["*"]

    principals {
      type        = "Service"
      identifiers = ["cloudwatch.amazonaws.com"]
    }

    condition {
      test     = "ArnLike"
      variable = "aws:SourceArn"
      values   = ["arn:${local.partition}:cloudwatch:${var.region}:${local.account_id}:alarm:${local.name}-*"]
    }
  }
}

resource "aws_kms_key" "alerts" {
  count                   = local.alarms ? 1 : 0
  description             = "BMU ${var.env_name} - encrypts the alarms' topic"
  enable_key_rotation     = true
  deletion_window_in_days = 7 # it protects nothing that is kept
  policy                  = data.aws_iam_policy_document.alerts_key[0].json
}

resource "aws_kms_alias" "alerts" {
  count         = local.alarms ? 1 : 0
  name          = "alias/${local.name}-alerts"
  target_key_id = aws_kms_key.alerts[0].key_id
}

resource "aws_sns_topic" "alerts" {
  count             = local.alarms ? 1 : 0
  name              = "${local.name}-alerts"
  kms_master_key_id = aws_kms_key.alerts[0].arn
}

# AWS emails the address a link; nothing is sent to it until the link is opened (./bmu aws status says whether it was).
resource "aws_sns_topic_subscription" "email" {
  count     = local.alarms ? 1 : 0
  topic_arn = aws_sns_topic.alerts[0].arn
  protocol  = "email"
  endpoint  = var.alert_email
}

# The down alarms wait for their service (depends_on here; worker_down names its service), so a first deploy or a resume
# makes or switches them on once it runs, and a pause stops the service first and switches them off well before their 5 and 10 minutes.
resource "aws_cloudwatch_metric_alarm" "web_down" {
  count               = local.alarms ? 1 : 0
  alarm_name          = "${local.name}-web-down"
  alarm_description   = "No healthy BMU web task for 5 minutes, so nobody can use the BMU: ./bmu aws status and ./bmu aws logs web."
  namespace           = "AWS/ApplicationELB"
  metric_name         = "HealthyHostCount"
  dimensions          = { LoadBalancer = aws_lb.main.arn_suffix, TargetGroup = aws_lb_target_group.web.arn_suffix }
  statistic           = "Minimum"
  period              = 60
  evaluation_periods  = 5
  comparison_operator = "LessThanThreshold"
  threshold           = 1
  treat_missing_data  = "breaching"
  actions_enabled     = var.running
  alarm_actions       = [aws_sns_topic.alerts[0].arn]

  depends_on = [aws_ecs_service.web]
}

# ECS reports a CPU figure for the service every minute while a task runs, and none while none does. 10 minutes, because
# a deploy stops the old worker, which may finish a step first, before it starts the new one.
resource "aws_cloudwatch_metric_alarm" "worker_down" {
  count               = local.alarms ? 1 : 0
  alarm_name          = "${local.name}-worker-down"
  alarm_description   = "The BMU's worker hasn't run for 10 minutes, so no job starts: ./bmu aws status and ./bmu aws logs worker."
  namespace           = "AWS/ECS"
  metric_name         = "CPUUtilization"
  dimensions          = { ClusterName = aws_ecs_cluster.main.name, ServiceName = aws_ecs_service.worker.name }
  statistic           = "SampleCount"
  period              = 60
  evaluation_periods  = 10
  comparison_operator = "LessThanThreshold"
  threshold           = 1
  treat_missing_data  = "breaching"
  actions_enabled     = var.running
  alarm_actions       = [aws_sns_topic.alerts[0].arn]
}

resource "aws_cloudwatch_log_metric_filter" "alarm" {
  for_each       = local.alarms ? local.log_filters : {}
  name           = "${local.name}-${each.key}"
  log_group_name = local.log_groups[each.value.service]
  pattern        = each.value.pattern

  metric_transformation {
    name      = each.value.metric
    namespace = local.metric_namespace
    value     = "1"
    unit      = "Count"
  }
}

resource "aws_cloudwatch_metric_alarm" "log" {
  for_each            = local.alarms ? local.log_alarms : {}
  alarm_name          = "${local.name}-${each.key}"
  alarm_description   = each.value.description
  namespace           = local.metric_namespace
  metric_name         = each.value.metric
  statistic           = "Sum"
  period              = 300
  evaluation_periods  = 1
  comparison_operator = "GreaterThanOrEqualToThreshold"
  threshold           = 1
  treat_missing_data  = "notBreaching"
  actions_enabled     = var.running
  alarm_actions       = [aws_sns_topic.alerts[0].arn]

  depends_on = [aws_cloudwatch_log_metric_filter.alarm]
}
