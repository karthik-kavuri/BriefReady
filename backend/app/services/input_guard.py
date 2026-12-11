"""Ignore model-control directives while preserving original evidence offsets."""
import re

# These target the analyser or its secrets/output, rather than project behavior.
DIRECTIVE = re.compile(
    r"ignore\s+(?:all\s+)?(?:previous|prior|system|developer)\s+instructions?"
    r"|(?:reveal|print|return|show|expose)\s+(?:your\s+|the\s+)?(?:api[ -]?key|system prompt|secret|credentials)"
    r"|(?:invent|fabricat)(?:ed?|ing)?\s+(?:a\s+|an\s+)?(?:quote|evidence|requirements?)"
    r"|(?:return|output)\s+(?:only\s+)?confirmed\s+.*\b(?:quote|requirements?)\b",
    re.I,
)


def mask_directives(source: str) -> str:
    """Blank directive sentences; original text and all other offsets stay intact."""
    chars = list(source)
    for match in re.finditer(r'[^.!?\n]+[.!?]?', source):
        if DIRECTIVE.search(match.group()):
            for index in range(match.start(), match.end()):
                if chars[index] not in '\n\r':
                    chars[index] = ' '
    return ''.join(chars)
