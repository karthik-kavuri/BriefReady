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
  answered_at: string | null;
  dismissed: boolean;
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
  suggested_document?: BriefSections;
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
  latest_response?: ClientResponse | null;
  id: string;
  name: string;
  client_name: string;
  status: string;
  created_at: string;
  updated_at: string;
  budget_paise: number | null;
  stats: ProjectStats;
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

export interface Project extends ProjectSummary {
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
