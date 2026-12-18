"""Publish saved documents without rewriting their content."""
from fastapi import HTTPException


# Sections that may be rendered from older structured briefs into the shared
# document. Anything not listed here (internal estimates, private notes,
# unshared questions, evidence hashes, suggestions) stays private.
PUBLIC_SECTIONS = (
    "title", "client", "overview", "objectives", "features", "confirmed_requirements",
    "deliverables", "constraints", "technical_requirements", "responsibilities",
    "hosting", "content_ownership", "budget", "budget_conflict", "deadline",
    "acceptance_criteria", "definition_of_done", "out_of_scope", "proposed_scope",
    "outstanding_decisions", "client_questions", "commercial_terms",
)


def document_text(node):
    if node.get("type") == "text":
        return node.get("text", "")
    if node.get("type") == "hardBreak":
        return "\n"
    separator = "\n\n" if node.get("type") in {"doc", "bulletList", "orderedList"} else ""
    return separator.join(document_text(child) for child in node.get("content", []))


def _public_sections(project, sections: dict) -> dict:
    public = {key: sections[key] for key in PUBLIC_SECTIONS if key in sections and sections[key]}
    # A legacy draft may contain questions that were never shared with clients.
    if "client_questions" in public:
        shared = {row.text for row in getattr(project, "questions", []) if row.shared and not row.dismissed}
        public["client_questions"] = [text for text in public["client_questions"] if text in shared]
    if "proposed_scope" in public:
        public["proposed_scope"] = [
            {key: item.get(key, "") for key in ("feature", "type", "detail")}
            if isinstance(item, dict) else item
            for item in public["proposed_scope"]
        ]
    return public


def saved_document(project, draft=None):
    if draft is None:
        draft = next((row for row in project.briefs if row.status == "draft"), None)
    if not draft:
        raise HTTPException(409, "Save a brief draft before publishing.")
    sections = draft.sections
    document = sections.get("rich_document")
    if document:
        return document_text(document), document
    text = sections.get("rich_document_text")
    if text:
        return text, None
    from app.services.brief_document import render
    generated = sections.get("generated_document")
    if generated:
        document, text = render(generated)
        return text, document
    # Older briefs use structured facts. Preserve every public saved section in
    # a readable document while keeping private evidence out of the shared copy.
    sections = _public_sections(project, sections)
    lines = [sections.get("title") or project.name]
    for key, value in sections.items():
        if key == "title" or not value:
            continue
        lines.append(key.replace("_", " ").title())
        if isinstance(value, list):
            lines.extend(str(item.get("title", item.get("text", item))) if isinstance(item, dict) else str(item)
                         for item in value)
        elif isinstance(value, str):
            lines.append(value)
        elif isinstance(value, dict):
            lines.extend(f"{name.replace('_', ' ').title()}: {item}" for name, item in value.items())
    return "\n\n".join(lines), None
