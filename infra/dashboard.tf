# One page that shows how the service is doing. The last output says where it is.

locals {
  ours = "resource.type=\"cloud_run_revision\" AND resource.labels.service_name=\"${local.name}\""
  charts = [
    { title = "Questions an hour", lines = [
      { name = "asked", filter = local.metric["questions"] },
      { name = "ended with an error", filter = local.metric["questions_failed"] },
    ] },
    { title = "Seconds until the answer is there", lines = [
      { name = "half are faster", filter = local.metric["seconds"], reducer = "REDUCE_PERCENTILE_50" },
      { name = "95 of 100 are faster", filter = local.metric["seconds"], reducer = "REDUCE_PERCENTILE_95" },
    ] },
    { title = "Claude refused or didn't answer, by status", lines = [
      { filter = local.metric["llm_failed"], by = "metric.label.status" },
    ] },
    { title = "Turned away, by limit", lines = [
      { filter = local.metric["turned_away"], by = "metric.label.scope" },
    ] },
    { title = "Did the answer help? What visitors said", lines = [
      { filter = local.metric["visitor_said"], by = "metric.label.helpful" },
    ] },
    { title = "All requests, by kind of reply", lines = [
      { filter = "metric.type=\"run.googleapis.com/request_count\" AND ${local.ours}", by = "metric.label.response_code_class" },
    ] },
    { title = "Containers awake", lines = [
      { filter = "metric.type=\"run.googleapis.com/container/instance_count\" AND ${local.ours}", by = "metric.label.state", aligner = "ALIGN_MAX" },
    ] },
  ]
}

resource "google_monitoring_dashboard" "service" {
  dashboard_json = jsonencode({
    displayName = "Governed News RAG"
    gridLayout = {
      columns = "2"
      widgets = [for chart in local.charts : {
        title = chart.title
        xyChart = {
          dataSets = [for line in chart.lines : merge(
            {
              plotType = "LINE"
              timeSeriesQuery = {
                timeSeriesFilter = {
                  filter = line.filter
                  aggregation = merge(
                    {
                      alignmentPeriod    = "3600s"
                      perSeriesAligner   = try(line.aligner, "ALIGN_DELTA")
                      crossSeriesReducer = try(line.reducer, "REDUCE_SUM")
                    },
                    can(line.by) ? { groupByFields = [line.by] } : {},
                  )
                }
              }
            },
            can(line.name) ? { legendTemplate = line.name } : {},
          )]
        }
      }]
    }
  })
  depends_on = [google_project_service.needed]
}
