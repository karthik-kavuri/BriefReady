"""Central AI Orchestrator coordinating specialized agents, concurrency, persistence, and SSE."""
from __future__ import annotations

import json
import logging
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from typing import Callable

from sqlalchemy.orm import Session

from app.agents.base import (
    AgentContext,
    AgentEvent,
    AgentIntent,
    AgentResult,
    AgentStatus,
    BaseAgent,
    OrchestratorState,
    build_context,
    event_broker,
    utc_iso,
)
from app.agents.project_planner import ProjectPlannerAgent
from app.agents.collaboration_intelligence import CollaborationIntelligenceAgent
from app.agents.clarification_reply import ClarificationReplyAgent
from app.agents.specialists import (
    BriefGenerationAgent,
    BudgetIntelligenceAgent,
    ClarificationAgent,
    ConflictResolutionAgent,
    DeliverablesChecklistAgent,
    EvidenceVerificationAgent,
    QualityReviewAgent,
    RequirementExtractionAgent,
    ScopeManagementAgent,
)
from app.models import AgentRun, AgentStep, Project

log = logging.getLogger("briefready.orchestrator")


class AgentOrchestrator:
    """Plans, coordinates, validates, and streams multi-agent execution."""

    def __init__(self) -> None:
        self._registry: dict[str, BaseAgent] = {
            agent.name: agent
            for agent in (
                ClarificationReplyAgent(),
                ProjectPlannerAgent(),
                CollaborationIntelligenceAgent(),
                RequirementExtractionAgent(),
                EvidenceVerificationAgent(),
                ConflictResolutionAgent(),
                ScopeManagementAgent(),
                ClarificationAgent(),
                DeliverablesChecklistAgent(),
                BudgetIntelligenceAgent(),
                BriefGenerationAgent(),
                QualityReviewAgent(),
            )
        }

    def register(self, agent: BaseAgent) -> None:
        """Allow adding new specialized agents dynamically."""
        self._registry[agent.name] = agent

    def plan_stages(self, ctx: AgentContext) -> list[list[str]]:
        """Dynamically select specialized agents and concurrent stages based on intent."""
        if ctx.intent in {AgentIntent.ANALYZE_REQUEST, AgentIntent.REANALYZE_REQUEST}:
            return [
                ["RequirementExtractionAgent"],
                ["EvidenceVerificationAgent"],
                ["QualityReviewAgent"],
                ["ClarificationAgent", "BudgetIntelligenceAgent", "DeliverablesChecklistAgent"],
                ["BriefGenerationAgent"],
            ]
        if ctx.intent == AgentIntent.PROCESS_REPLY:
            return [
                ["ClarificationReplyAgent"],
                ["RequirementExtractionAgent"],
                ["EvidenceVerificationAgent"],
                ["QualityReviewAgent"],
                ["ConflictResolutionAgent", "ScopeManagementAgent", "ClarificationAgent"],
                ["BriefGenerationAgent"],
            ]
        if ctx.intent == AgentIntent.COLLABORATION:
            return [["CollaborationIntelligenceAgent"]]
        if ctx.intent == AgentIntent.PLAN_PROJECT:
            return [["ProjectPlannerAgent"]]
        if ctx.intent == AgentIntent.OPTIMIZE_BUDGET:
            return [["BudgetIntelligenceAgent"], ["QualityReviewAgent"]]
        if ctx.intent in {AgentIntent.REFRESH_BRIEF, AgentIntent.COMPARE_VERSIONS}:
            return [["BriefGenerationAgent"], ["QualityReviewAgent"]]
        if ctx.intent == AgentIntent.REVIEW_SHARE:
            return [["QualityReviewAgent"]]
        return [["QualityReviewAgent"]]

    def run(
        self,
        db: Session,
        project: Project,
        session_id: str,
        intent: AgentIntent,
        user_input: str = "",
        *,
        origin: str = "paste",
        use_ai: bool = True,
        job_id: str | None = None,
        metadata: dict | None = None,
        progress_cb: Callable[[str, str], None] | None = None,
    ) -> tuple[AgentRun, OrchestratorState]:
        t0 = time.monotonic()
        ctx = build_context(
            db, project, session_id, intent, user_input,
            origin=origin, use_ai=use_ai, metadata=metadata,
        )
        stages = self.plan_stages(ctx)
        selected = [name for stage in stages for name in stage]
        run_id = uuid.uuid4().hex
        state = OrchestratorState(run_id=run_id, selected_agents=selected)

        # Do not write the run row before the model calls. SQLite holds a writer
        # lock from the first flush until commit, and the orchestrator must not
        # keep that lock while waiting on an external provider.
        pending_steps: list[AgentStep] = []

        def persist_run(status: str, total_ms: int, error: str = "") -> AgentRun:
            guard = db.info.pop("semantic_write_guard", None)
            if guard:
                guard(db)
            row = AgentRun(
                id=run_id,
                project_id=project.id,
                session_id=session_id,
                job_id=job_id,
                intent=intent.value,
                status=status,
                selected_agents_json=json.dumps(selected),
                total_duration_ms=total_ms,
                llm_calls=state.llm_calls,
                fallback_count=state.fallback_count,
                error=error[:500],
            )
            db.add(row)
            for step in pending_steps:
                step.run_id = run_id
                db.add(step)
            db.flush()
            return row

        seq = 0

        def emit(event: AgentEvent) -> None:
            nonlocal seq
            seq += 1
            event.seq = seq
            event_broker.publish(event)

        emit(AgentEvent(
            run_id=run_id,
            project_id=project.id,
            seq=0,
            timestamp=utc_iso(),
            event_type="run_started",
            status="running",
            selected_agents=selected,
            summary=f"Orchestrator selected {len(selected)} specialized agent(s) for {intent.value.replace('_', ' ')}.",
        ))

        step_seq = 0
        try:
            for stage in stages:
                if step_seq >= state.max_steps:
                    break
                active_agents = [
                    self._registry[name] for name in stage
                    if name in self._registry and self._registry[name].should_run(ctx, state)
                ]
                if not active_agents:
                    continue

                for agent in active_agents:
                    if progress_cb:
                        progress_cb(agent.name, f"{agent.name}: {agent.role}")
                    emit(AgentEvent(
                        run_id=run_id,
                        project_id=project.id,
                        seq=0,
                        timestamp=utc_iso(),
                        event_type="agent_started",
                        agent_name=agent.name,
                        role=agent.role,
                        status="running",
                        summary=f"Running {agent.name}…",
                    ))

                if len(active_agents) == 1:
                    results = [active_agents[0].execute(db, ctx, state)]
                else:
                    # Independent agents in the same stage execute concurrently.
                    with ThreadPoolExecutor(max_workers=min(3, len(active_agents))) as pool:
                        from contextvars import copy_context
                        futures = [pool.submit(copy_context().run, agent.execute, db, ctx, state) for agent in active_agents]
                        results = [f.result() for f in futures]

                for res in results:
                    step_seq += 1
                    state.step_results[res.agent_name] = res
                    pending_steps.append(AgentStep(
                        seq=step_seq,
                        agent_name=res.agent_name,
                        role=res.role,
                        status=res.status.value,
                        model_used=res.model_used,
                        fallback_used=res.fallback_used,
                        fallback_reason=res.fallback_reason,
                        duration_ms=res.duration_ms,
                        summary=res.summary,
                        output_json=json.dumps({
                            "feature_key": res.feature_key,
                            "execution_mode": res.execution_mode,
                            "llm_calls": res.llm_calls,
                            "instruction_summary": res.instruction_summary,
                            "findings": res.findings,
                            "evidence": res.evidence,
                            "validation_passed": res.validation_passed,
                            "validation_notes": res.validation_notes,
                            "conflicts": res.conflicts,
                            "approvals_required": res.approvals_required,
                            "tool_calls": res.tool_calls,
                            "data": res.data,
                            "private_diagnostics": res.private_diagnostics,
                        }, ensure_ascii=False),
                    ))
                    emit(AgentEvent(
                        run_id=run_id,
                        project_id=project.id,
                        seq=0,
                        timestamp=utc_iso(),
                        event_type=(
                            "agent_failed" if res.status == AgentStatus.FAILED
                            else "agent_skipped" if res.status == AgentStatus.SKIPPED
                            else "agent_completed"
                        ),
                        agent_name=res.agent_name,
                        role=res.role,
                        feature_key=res.feature_key,
                        execution_mode=res.execution_mode,
                        instruction_summary=res.instruction_summary,
                        status=res.status.value,
                        model_used=res.model_used,
                        fallback_used=res.fallback_used,
                        fallback_reason=res.fallback_reason,
                        duration_ms=res.duration_ms,
                        summary=res.summary,
                        findings=res.findings,
                        evidence=res.evidence,
                        validation_notes=res.validation_notes,
                        conflicts=res.conflicts,
                        approvals_required=res.approvals_required,
                        tool_calls=res.tool_calls,
                    ))

            total_ms = int(round((time.monotonic() - t0) * 1000))
            agent_failed = any(
                result.status == AgentStatus.FAILED for result in state.step_results.values()
            )
            run_row = persist_run("failed" if agent_failed else "completed", total_ms)
            outcome = "Analysis failed after" if agent_failed else "Completed"
            run_row.summary = f"{outcome} {step_seq} agent step(s) in {total_ms}ms ({state.llm_calls} model call(s))."
            db.flush()

            emit(AgentEvent(
                run_id=run_id,
                project_id=project.id,
                seq=0,
                timestamp=utc_iso(),
                event_type="run_failed" if agent_failed else "run_completed",
                status="failed" if agent_failed else "completed",
                duration_ms=total_ms,
                selected_agents=selected,
                summary=run_row.summary,
            ))
            return run_row, state
        except Exception as exc:
            total_ms = int(round((time.monotonic() - t0) * 1000))
            run_row = persist_run("failed", total_ms, str(exc))
            run_row.summary = f"Orchestrator failed: {run_row.error}"
            db.flush()
            emit(AgentEvent(
                run_id=run_id,
                project_id=project.id,
                seq=0,
                timestamp=utc_iso(),
                event_type="run_failed",
                status="failed",
                duration_ms=total_ms,
                summary=run_row.summary,
            ))
            raise


orchestrator = AgentOrchestrator()
