"""Clarification-page reply interpretation inside the shared orchestrator."""
import time

from app.agents.base import AgentIntent, AgentResult, AgentStatus, BaseAgent
from app.agents.response_pipeline import response_pipeline
from app.services import ai
from app.services.input_guard import mask_directives


class ClarificationReplyAgent(BaseAgent):
    name = 'ClarificationReplyAgent'
    role = 'Interprets client replies against open clarification questions and agreed scope'

    def should_run(self, ctx, state):
        return ctx.intent == AgentIntent.PROCESS_REPLY

    def execute(self, db, ctx, state):
        start = time.monotonic()
        with ai.track_ai_telemetry() as telemetry:
            decisions, meta = response_pipeline.decide(
                ctx.open_questions(), mask_directives(ctx.user_input),
                context=ctx.to_prompt_context(), use_ai=ctx.use_ai,
            )
        state.response_decisions = decisions
        state.response_decision_meta = meta
        events = telemetry.get('fallback_events', [])
        state.fallback_count += len(events)
        return AgentResult(
            agent_name=self.name, role=self.role, feature_key='client_response_matching',
            status=AgentStatus.FALLBACK if meta['fallback_used'] else AgentStatus.COMPLETED,
            model_used=next(iter(telemetry.get('stage_models', {}).values()), meta.get('model', '')),
            fallback_used=bool(events) or meta['fallback_used'],
            fallback_reason=meta.get('fallback_reason', ''),
            llm_calls=int(meta['engine'] == 'ai' or meta['fallback_used']),
            duration_ms=int((time.monotonic() - start) * 1000),
            summary=f"Validated {len(decisions)} clarification decisions.",
            data={'decision_count': len(decisions)},
        )
