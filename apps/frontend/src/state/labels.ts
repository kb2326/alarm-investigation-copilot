const LABELS: Record<string, string> = {
  search_assets: "Finding the asset",
  get_asset_metadata: "Reading asset details",
  list_alarms: "Reading alarm history",
  get_alarm: "Reading the alarm",
  summarize_alarms: "Summarising alarms",
  get_alarm_trends: "Reading alarm trends",
  correlate_alarms: "Checking related alarms",
  analyze_alarm_floods: "Checking alarm floods",
  score_alarm_priority: "Scoring priority",
  find_rationalization_candidates: "Finding noisy alarms",
  get_operator_recommendations: "Reading API recommendations",
  list_kpi_definitions: "Reading KPI definitions",
  search_procedures: "Searching procedures",
  state_plan: "Planning",
  submit_answer: "Writing the answer",
};

/** Plain-language label for a tool name; an unknown name is returned as is. */
export function toolLabel(name: string): string {
  return Object.hasOwn(LABELS, name) ? LABELS[name]! : name;
}
