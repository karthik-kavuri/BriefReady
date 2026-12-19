import type { JSONContent } from "@tiptap/react";

export type Category = "confirmed" | "unclear" | "missing" | "excluded";

export interface Requirement {
  id: string;
  title: string;
  field: string;
  value: string;
  category: Category;
  quote: string;
  quote_start: number;
  quote_end: number;
  explanation: string;
  origin: string;
  confidence: number;
  source_id: string | null;
  source_kind: "request" | "response";
  status: string;
}

export interface Question {
  id: string;
  requirement_id?: string | null;
  code: string;
  text: string;
  field: string;
  priority: number;
  status: "open" | "answered";
  answer: string;
  answer_quote: string;
  answer_response_id: string | null;
  can_edit_answer?: boolean;
  answer_author?: string;
  budget_answer?: { status: "applied" | "review" | "unconfirmed" | "kept"; amount: string; quote: string; question_id: string } | null;
  answered_at: string | null;
  dismissed: boolean;
  shared?: boolean;
  shared_with?: string[] | null;
}

export interface AnswerSuggestion {
  question_id: string;
  why: string;
  alternatives: string[];
  tradeoffs: string[];
  revision?: string;
  reviewed?: boolean;
  options?: EvidenceSuggestion[];
}

export interface EvidenceSuggestion {
  id: string;
  revision: string;
  surface: string;
  target_id: string;
  title?: string;
  draft: string;
  why: string;
  tradeoff?: string;
  classification: "supported" | "technical" | "confirmation" | "scope_expansion";
  action: "answer" | "question" | "scope" | "task" | "brief" | "conflict" | "reversal" | "note";
  status: string;
  edited_text?: string;
  entity_id?: string;
  requires_approval: boolean;
  evidence: { evidence_id: string; quote: string; label: string; entity_id: string; kind: string }[];
  task?: { title: string; description: string; phase_id: string; deliverable_id: string;
    source_ids: string[]; dependencies: string[]; acceptance_criteria: string[]; steps: string[] } | null;
  resolution?: string;
}

export interface PricingFeature {
  id: string;
  name: string;
  description: string;
  reason: string;
  price_paise: number;
  price_inr: number;
  essential: boolean;
  priority: number;
  included: boolean;
  archived: boolean;
  origin: string;
}

export interface Deliverable {
  id: string;
  text: string;
  origin: "confirmed" | "proposed";
  done: boolean;
}

export interface ClientResponse {
  id: string;
  seq: number;
  text: string;
  summary: string;
  analysis?: {
    answered?: {
      question_id: string;
      code: string;
      text: string;
      answer: string;
    }[];
    new_questions?: string[];
    scope_intents?: { item: string; field: string; intent: string; quote: string; phase: string; condition: string }[];
  };
  created_at: string;
}

export interface ScopeChange {
  id: string;
  feature_name: string;
  change_type: "add" | "remove" | "modify";
  previous_scope: string;
  proposed_scope: string;
  description: string;
  quote: string;
  price_impact_paise: number;
  price_impact_label: string;
  decision: "pending" | "yes" | "no" | "later";
  applied: boolean;
  applied_cost_delta: number;
  response_id: string | null;
  created_at: string;
  decided_at: string | null;
}

export interface Conflict {
  id: string;
  field: string;
  previous_value: string;
  new_value: string;
  previous_quote: string;
  new_quote: string;
  status: "open" | "resolved" | "dismissed";
  resolution: string;
  resolved_value: string;
  response_id: string | null;
  created_at: string;
}

export interface GeneratedBriefDocument {
  title: string;
  summary: string;
  sections: { key: string; heading: string; paragraphs: string[]; bullets: string[];
    requirement_ids: string[]; evidence_refs: string[];
    status: "confirmed" | "excluded" | "conditional" | "pending" | "estimate" }[];
  unresolved_decisions: string[];
  validation_warnings: string[];
}

export interface BriefSections {
  generated_document?: GeneratedBriefDocument;
  suggested_document?: BriefSections & { rich_document?: JSONContent };
  rich_document?: JSONContent;
  title?: string;
  client?: string;
  overview?: string;
  objectives?: string[];
  confirmed_requirements?: { title: string; value: string; evidence: string }[];
  features?: { title: string; evidence: string }[];
  deliverables?: { text: string; origin: string; done?: boolean }[];
  responsibilities?: { title: string; value: string }[];
  hosting?: string;
  content_ownership?: string;
  constraints?: { title: string; value: string }[];
  technical_requirements?: { title: string; value: string }[];
  commercial_terms?: string;
  budget?: string;
  budget_conflict?: { previous: string; proposed: string } | null;
  deadline?: string;
  acceptance_criteria?: string;
  definition_of_done?: string;
  outstanding_decisions?: string[];
  open_requirements?: (Pick<Requirement, "title" | "field" | "value" | "category" | "explanation"> &
    Partial<Pick<Requirement, "origin" | "quote">>)[];
  client_questions?: string[];
  out_of_scope?: string[];
  proposed_scope?: { feature: string; type: string; price_impact: string; detail?: string }[];
  estimate?: { total: string; essential: string; optional: string };
  [key: string]: unknown;
}

export interface BriefVersion {
  id: string;
  version_no: number;
  status: "draft" | "approved";
  stale: boolean;
  approval_note: string;
  approved_at: string | null;
  edited_fields: string[];
  created_at: string;
  updated_at: string;
  sections: BriefSections;
}

export interface ProjectStats {
  confirmed_count: number;
  unclear_count: number;
  missing_count: number;
  unresolved_count: number;
  answered_count: number;
  conflicts_open: number;
  scope_pending: number;
  response_count: number;
  estimated_total_paise: number | null;
  approved_versions: number;
  progress: number;
}

export interface ProjectSummary {
  currency: string;
  currency_digits: number;
  rate_per_inr: string | null;
  latest_response?: ClientResponse | null;
  id: string;
  name: string;
  client_name: string;
  status: string;
  created_at: string;
  updated_at: string;
  budget_paise: number | null;
  stats: ProjectStats;
  collaboration: { active_members: number; pending_answers: number; pending_scope: number;
    pending_briefs: number; pending_reversals: number; latest_activity?: string | null };
}

export interface Totals {
  essential_paise: number;
  optional_paise: number;
  total_paise: number;
  all_features_paise: number;
  budget_paise: number | null;
  remaining_paise: number | null;
  over_budget_paise: number | null;
}

export interface PlanItem { id: string; title: string }
export interface PlanPhase extends PlanItem { archived?: boolean }
export interface PlanDeliverable extends PlanItem {
  source_ids: string[];
  description?: string;
  acceptance_criteria?: string[];
  accepted?: boolean;
}
export interface PlanTask extends PlanItem {
  source_ids: string[];
  phase_id: string;
  deliverable_id: string;
  description: string;
  priority: "low" | "medium" | "high";
  dependencies: string[];
  steps: { id: string; title: string; done: boolean; description?: string }[];
  done: boolean;
  manual: boolean;
  archived: boolean;
  state?: "ready" | "in_progress" | "blocked" | "proposed";
  manual_created?: boolean;
  inferred?: boolean;
  blocking_ids?: string[];
  acceptance_criteria?: string[];
  overrides?: string[];
  review_reason?: string;
  proposed_update?: Partial<PlanTask> | null;
  provenance?: { requirement_id: string; quote?: string; evidence_id?: string; question_ids?: string[]; scope_ids?: string[] }[];
  created_at?: string;
  updated_at?: string;
  generation_revision?: string;
}
export interface Plan {
  phases: PlanPhase[];
  deliverables: PlanDeliverable[];
  tasks: PlanTask[];
}
export interface ProjectOperation { id?: string; kind: string; status: string; message: string; error: string }
export interface PlanHistoryItem { id: string; version: number; origin: string; summary: string; evidence_revision: string; created_at: string }
export interface Project extends ProjectSummary {
  brief_shared?: boolean;
  suggestion_revision?: string;
  plan: Plan & { version: number; revision: string; affected_ids: string[]; source_labels: Record<string, string>;
    stale?: boolean; generation_at?: string; generation_mode?: string; auto_enabled?: boolean; pending_decisions?: { id: string; title: string }[];
    progress?: { total: number; completed: number; percent: number } };
  operation: ProjectOperation | null;
  analysis_operation?: ProjectOperation | null;
  plan_operation?: ProjectOperation | null;
  request: {
    text: string;
    seq: number;
    created_at: string | null;
    versions: number;
  };
  review_warning: boolean;
  sources: { id: string; text: string; kind: string; seq: number }[];
  requirements: Requirement[];
  questions: Question[];
  pricing: PricingFeature[];
  totals: Totals;
  deliverables: Deliverable[];
  responses: ClientResponse[];
  scope_changes: ScopeChange[];
  conflicts: Conflict[];
  versions: BriefVersion[];
  brief: BriefVersion | null;
  has_requirement_rows: boolean;
}

export interface OptimizeResult {
  revision: string;
  feasible: boolean;
  selected: string[];
  deferred: string[];
  essential_total_paise: number;
  selected_optional_total_paise: number;
  optimized_total_paise: number;
  remaining_paise: number;
  savings_paise: number;
  capacity_paise: number;
  reason: string;
  notes: string[];
  dependency_adjustments: string[];
  current_total_paise: number;
}
