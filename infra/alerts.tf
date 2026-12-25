# What is watched, and what makes Google write an e-mail. docs/RUNBOOK.md says what to do then.

resource "google_monitoring_notification_channel" "email" {
  display_name = "Whoever looks after the demo"
  type         = "email"
  labels       = { email_address = var.alert_email }
  depends_on   = [google_project_service.needed]
}

locals {
  runbook = "https://github.com/${var.github_repository}/blob/main/docs/RUNBOOK.md"

  # ---------- Is it there? ----------
  sites = merge(
    { demo = { name = "The demo", url = "${data.google_cloud_run_v2_service.demo.uri}/health" } },
    var.other_site == "" ? {} : { other = { name = "The other site", url = var.other_site } },
  )

  # ---------- What is counted in the service's log ----------
  # Google's own numbers for the service count every picture and every visit of the check above.
  # With so few visitors that would hide a day on which nobody got an answer.
  log      = "resource.type=\"cloud_run_revision\" AND resource.labels.service_name=\"${local.name}\""
  question = "httpRequest.requestMethod=\"POST\" AND httpRequest.requestUrl=~\"/(query|stream)$\""
  counted = {
    questions = {
      what   = "Questions that were asked"
      filter = local.question
    }
    # An answer that breaks off has begun as a success, so only the app's own line tells.
    questions_failed = {
      what   = "Questions that ended with an error of ours"
      filter = "((${local.question} AND httpRequest.status>=500) OR jsonPayload.event=\"agui_stream_run_failed\")"
    }
    answers_lost = {
      what   = "Questions without an answer because Claude gave none"
      filter = "jsonPayload.event=\"generate_cited_answer_provider_unavailable\""
    }
    llm_failed = {
      what   = "Requests that Claude refused or didn't answer. The status is 0 if nothing came back"
      filter = "jsonPayload.event=\"llm_failed\""
      label  = "status"
    }
    turned_away = {
      what   = "Requests over a limit, and which limit it was"
      filter = "jsonPayload.event=\"turned_away\""
      label  = "scope"
    }
    visitor_said = {
      what   = "Visitors who said whether an answer helped them"
      filter = "jsonPayload.event=\"visitor_said\""
      label  = "helpful"
    }
  }
  metric = {
    for key, made in merge(google_logging_metric.count, { seconds = google_logging_metric.seconds }) :
    key => "metric.type=\"logging.googleapis.com/user/${made.name}\" AND resource.type=\"cloud_run_revision\""
  }

  # ---------- When it is worth an e-mail ----------
  # `when` lists what is added up over the last `minutes`. With `all`, everything in it must be true.
  # Never less than ten, because a line in the log can take that long until it is counted.
  alerts = {
    errors = {
      title = "Questions end with an error"
      text  = "In the last half hour at least three questions, and more than one in five, ended with an error of ours."
      all   = true
      when = [
        { what = "More than one in five", filter = local.metric["questions_failed"], of = local.metric["questions"], above = 0.2, minutes = 30 },
        { what = "At least three", filter = local.metric["questions_failed"], above = 2, minutes = 30 },
      ]
    }
    slow = {
      title = "Answers are slow"
      text  = "In the last half hour, half of all answers took longer than 30 seconds."
      when = [
        { what = "Half take longer than 30 seconds", filter = local.metric["seconds"], reducer = "REDUCE_PERCENTILE_50", above = 30, minutes = 30 },
      ]
    }
    claude = {
      title = "Claude doesn't answer"
      text  = "Visitors read that the fault is ours. The first condition won't go away by itself: a key, credit or a setting. The second may."
      when = [
        # 400 a spend limit or a bad request, 401 the key, 402 the credit, 403 the rights, 404 the model
        { what = "Claude refuses us", filter = "${local.metric["llm_failed"]} AND metric.labels.status=monitoring.regex.full_match(\"40[0-4]\")", above = 0, minutes = 10 },
        { what = "Three answers lost in half an hour", filter = local.metric["answers_lost"], above = 2, minutes = 30 },
      ]
    }
    limit = {
      title = "The day's limit is reached"
      text  = "A container has spent its dollar, or answered its thousand questions. It sends visitors away until midnight UTC."
      when = [
        { what = "Turned away for today", filter = "${local.metric["turned_away"]} AND metric.labels.scope=monitoring.regex.full_match(\"api_daily_(spend|cap)\")", above = 0, minutes = 10 },
      ]
    }
  }
}

resource "google_monitoring_uptime_check_config" "site" {
  for_each     = local.sites
  display_name = each.value.name
  period       = "60s"
  timeout      = "10s"
  monitored_resource {
    type   = "uptime_url"
    labels = { project_id = var.project, host = regex("^https://([^/]+)", each.value.url)[0] }
  }
  http_check {
    path         = try(regex("^https://[^/]+(/.*)$", each.value.url)[0], "/")
    port         = 443
    use_ssl      = true
    validate_ssl = true
  }
  lifecycle {
    create_before_destroy = true # an alert holds on to the old check until it has the new one
  }
  depends_on = [google_project_service.needed]
}

resource "google_monitoring_alert_policy" "down" {
  for_each              = local.sites
  display_name          = "${each.value.name} is down"
  combiner              = "OR"
  severity              = "CRITICAL"
  notification_channels = [google_monitoring_notification_channel.email.name]
  conditions {
    display_name = "Two places in the world can't open it, for three minutes"
    condition_threshold {
      filter          = "metric.type=\"monitoring.googleapis.com/uptime_check/check_passed\" AND resource.type=\"uptime_url\" AND metric.labels.check_id=\"${google_monitoring_uptime_check_config.site[each.key].uptime_check_id}\""
      comparison      = "COMPARISON_GT"
      threshold_value = 1
      duration        = "180s"
      aggregations {
        # each place's latest result, then how many of them are bad
        alignment_period     = "1200s"
        per_series_aligner   = "ALIGN_NEXT_OLDER"
        cross_series_reducer = "REDUCE_COUNT_FALSE"
        group_by_fields      = ["resource.label.*"]
      }
    }
  }
  documentation {
    content = "${each.value.url} doesn't answer, or answers with an error."
    links {
      display_name = "What to do"
      url          = "${local.runbook}#what-each-e-mail-means"
    }
  }
}

resource "google_logging_metric" "count" {
  for_each         = local.counted
  name             = "${local.name}/${each.key}"
  description      = each.value.what
  filter           = "${local.log} AND ${each.value.filter}"
  label_extractors = { for label in compact([try(each.value.label, "")]) : label => "EXTRACT(jsonPayload.${label})" }
  metric_descriptor {
    metric_kind = "DELTA"
    value_type  = "INT64"
    dynamic "labels" {
      for_each = compact([try(each.value.label, "")])
      content {
        key = labels.value
      }
    }
  }
  depends_on = [google_project_service.needed]
}

resource "google_logging_metric" "seconds" {
  name            = "${local.name}/seconds"
  description     = "How long a visitor waited for a complete answer"
  filter          = "${local.log} AND ${local.question} AND httpRequest.status=200"
  value_extractor = "EXTRACT(httpRequest.latency)"
  metric_descriptor {
    metric_kind = "DELTA"
    value_type  = "DISTRIBUTION"
    unit        = "s"
  }
  bucket_options {
    explicit_buckets {
      bounds = [1, 2, 3, 4, 5, 6, 8, 10, 12, 15, 20, 25, 30, 40, 50, 60, 90, 120]
    }
  }
  depends_on = [google_project_service.needed]
}

resource "google_monitoring_alert_policy" "service" {
  for_each              = local.alerts
  display_name          = each.value.title
  combiner              = try(each.value.all, false) ? "AND" : "OR"
  severity              = "ERROR"
  notification_channels = [google_monitoring_notification_channel.email.name]
  dynamic "conditions" {
    for_each = each.value.when
    content {
      display_name = conditions.value.what
      condition_threshold {
        filter             = conditions.value.filter
        denominator_filter = try(conditions.value.of, null)
        comparison         = "COMPARISON_GT"
        threshold_value    = conditions.value.above
        duration           = "0s"
        aggregations {
          alignment_period     = "${conditions.value.minutes * 60}s"
          per_series_aligner   = "ALIGN_DELTA"
          cross_series_reducer = try(conditions.value.reducer, "REDUCE_SUM")
        }
        dynamic "denominator_aggregations" {
          for_each = can(conditions.value.of) ? [1] : []
          content {
            alignment_period     = "${conditions.value.minutes * 60}s"
            per_series_aligner   = "ALIGN_DELTA"
            cross_series_reducer = "REDUCE_SUM"
          }
        }
      }
    }
  }
  alert_strategy {
    auto_close = "1800s" # these counters fall silent when all is well, and silence never ends an alert
  }
  documentation {
    content = each.value.text
    links {
      display_name = "What to do"
      url          = "${local.runbook}#what-each-e-mail-means"
    }
  }
}

# What Google costs. Claude is paid at Anthropic and doesn't appear here.
resource "google_billing_budget" "month" {
  count           = var.monthly_budget > 0 ? 1 : 0
  billing_account = var.billing_account
  display_name    = "Everything on this account, in a month"
  amount {
    specified_amount {
      units = tostring(var.monthly_budget)
    }
  }
  budget_filter {
    # Credit from a trial would hide the real price until the day it is gone.
    credit_types_treatment = "EXCLUDE_ALL_CREDITS"
  }
  threshold_rules {
    threshold_percent = 1
    spend_basis       = "FORECASTED_SPEND"
  }
  threshold_rules {
    threshold_percent = 1
  }
  all_updates_rule {
    monitoring_notification_channels = [google_monitoring_notification_channel.email.id]
  }
  depends_on = [google_project_service.needed]
}
