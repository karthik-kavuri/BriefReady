from app.agents.clarification_contracts import validate_decisions


def test_unknown_ids_and_conflicting_duplicate_votes_are_rejected():
    vote = {'id': 'q1', 'decision': 'already_answered', 'answer': 'Phase 2', 'evidence_quote': 'Move chat to phase 2.'}
    questions = [{'id': 'q1'}]
    assert validate_decisions([vote, {**vote, 'decision': 'declined'}], questions, 'Move chat to phase 2.') == {}
    assert validate_decisions([{**vote, 'id': 'another-project'}], questions, 'Move chat to phase 2.') == {}


def test_deferred_answer_retains_exact_phase_evidence():
    text = 'Move chat to phase 2. Keep email support in phase one.'
    votes = [{'id': 'chat', 'decision': 'already_answered', 'answer': 'Chat is deferred to phase 2.',
              'evidence_quote': 'Move chat to phase 2.'}]
    result = validate_decisions(votes, [{'id': 'chat'}, {'id': 'email'}], text)
    assert result == {'chat': ('answered', 'Chat is deferred to phase 2.', 'Move chat to phase 2.')}
    assert validate_decisions([{**votes[0], 'evidence_quote': 'Chat is approved.'}], [{'id': 'chat'}], text) == {}
