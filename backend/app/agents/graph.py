"""Feature dependency graph, execution modes (A/B/C), and validated result reuse."""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from enum import Enum
from typing import Any


class ExecutionMode(str, Enum):
    INDEPENDENT = "mode_a_independent"
    GROUPED = "mode_b_grouped"
    REUSE_CACHED = "mode_c_reuse"


@dataclass(frozen=True)
class FeatureNode:
    feature_key: str
    agent_name: str
    depends_on: tuple[str, ...]
    default_mode: ExecutionMode


FEATURE_GRAPH: dict[str, FeatureNode] = {
    "request_intake_validation": FeatureNode(
        "request_intake_validation",
        "RequestIntakePipeline",
        (),
        ExecutionMode.INDEPENDENT,
    ),
    "confirmed_requirements": FeatureNode("confirmed_requirements", "RequirementExtractionAgent", ("request_intake_validation",), ExecutionMode.GROUPED),
    "unclear_requirements": FeatureNode("unclear_requirements", "RequirementExtractionAgent", (), ExecutionMode.GROUPED),
    "excluded_requirements": FeatureNode("excluded_requirements", "RequirementExtractionAgent", (), ExecutionMode.GROUPED),
    "evidence_verification": FeatureNode(
        "evidence_verification",
        "EvidenceVerificationAgent",
        ("confirmed_requirements", "unclear_requirements", "excluded_requirements"),
        ExecutionMode.INDEPENDENT,
    ),
    "missing_decisions": FeatureNode(
        "missing_decisions",
        "ClarificationAgent",
        ("evidence_verification",),
        ExecutionMode.GROUPED,
    ),
    "clarification_questions": FeatureNode(
        "clarification_questions",
        "ClarificationAgent",
        ("evidence_verification", "missing_decisions", "approved_scope"),
        ExecutionMode.INDEPENDENT,
    ),
    "deliverables_checklist": FeatureNode(
        "deliverables_checklist",
        "DeliverablesChecklistAgent",
        ("evidence_verification", "approved_scope"),
        ExecutionMode.INDEPENDENT,
    ),
    "feature_cost_estimation": FeatureNode(
        "feature_cost_estimation",
        "BudgetIntelligenceAgent",
        ("evidence_verification", "approved_scope"),
        ExecutionMode.INDEPENDENT,
    ),
    "feature_priority_recommendation": FeatureNode(
        "feature_priority_recommendation",
        "BudgetIntelligenceAgent",
        ("feature_cost_estimation",),
        ExecutionMode.GROUPED,
    ),
    "budget_optimization": FeatureNode(
        "budget_optimization",
        "BudgetIntelligenceAgent",
        ("feature_cost_estimation",),
        ExecutionMode.INDEPENDENT,
    ),
    "client_response_matching": FeatureNode(
        "client_response_matching",
        "ClarificationAgent",
        ("evidence_verification",),
        ExecutionMode.GROUPED,
    ),
    "conflict_detection": FeatureNode(
        "conflict_detection",
        "ConflictResolutionAgent",
        ("evidence_verification",),
        ExecutionMode.INDEPENDENT,
    ),
    "scope_change_intelligence": FeatureNode(
        "scope_change_intelligence",
        "ScopeManagementAgent",
        ("evidence_verification", "client_response_matching"),
        ExecutionMode.INDEPENDENT,
    ),
    "project_brief_generation": FeatureNode(
        "project_brief_generation",
        "BriefGenerationAgent",
        ("evidence_verification", "clarification_questions", "deliverables_checklist", "feature_cost_estimation"),
        ExecutionMode.INDEPENDENT,
    ),
    "project_brief_regeneration": FeatureNode(
        "project_brief_regeneration",
        "BriefGenerationAgent",
        ("project_brief_generation",),
        ExecutionMode.REUSE_CACHED,
    ),
    "version_comparison": FeatureNode(
        "version_comparison",
        "BriefGenerationAgent",
        ("project_brief_generation",),
        ExecutionMode.GROUPED,
    ),
    "brief_consistency_review": FeatureNode(
        "brief_consistency_review",
        "QualityReviewAgent",
        ("project_brief_generation",),
        ExecutionMode.INDEPENDENT,
    ),
    "approved_scope": FeatureNode("approved_scope", "ScopeManagementAgent", ("scope_change_intelligence",), ExecutionMode.GROUPED),
    "planner_deliverables": FeatureNode("planner_deliverables", "ProjectPlannerAgent", ("evidence_verification", "approved_scope"), ExecutionMode.GROUPED),
    "project_planning": FeatureNode("project_planning", "ProjectPlannerAgent", ("planner_deliverables",), ExecutionMode.GROUPED),
    "plan_quality_review": FeatureNode("plan_quality_review", "ProjectPlannerAgent", ("project_planning",), ExecutionMode.GROUPED),
    "final_quality_review": FeatureNode(
        "final_quality_review",
        "QualityReviewAgent",
        ("evidence_verification",),
        ExecutionMode.INDEPENDENT,
    ),
}


def compute_input_hash(payload: dict[str, Any]) -> str:
    """Stable SHA-256 hash used for Mode C (validated result reuse) and stale detection."""
    return hashlib.sha256(json.dumps(payload, sort_keys=True, ensure_ascii=False, default=str).encode()).hexdigest()


def affected_downstream(changed_features: set[str]) -> set[str]:
    """Return all downstream features transitively affected by a change."""
    affected = set(changed_features)
    changed = True
    while changed:
        changed = False
        for key, node in FEATURE_GRAPH.items():
            if key not in affected and any(dep in affected for dep in node.depends_on):
                affected.add(key)
                changed = True
    return affected
