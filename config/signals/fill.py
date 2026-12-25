"""{field} in a rule's texts: the signal's values put in, never through a shell. A file of its own as the Hub's rules
(config/hub/rules, #5735) fill theirs too, on a machine that has none of the desktop's actions (actions.py).
"""
import json
import re

import rules_match

FIELD = re.compile(r"\{(@?[A-Za-z0-9_][A-Za-z0-9_.-]*)\}")


def fill(text, msg):
    """text with each {field} replaced by the signal's value: text as it is, others as JSON; a missing one empty."""
    def one(m):
        v = rules_match.field_of(msg, m.group(1))
        if v is rules_match.MISSING or v is None:
            return ""
        return v if isinstance(v, str) else json.dumps(v, ensure_ascii=False)
    return FIELD.sub(one, text) if "{" in text else text


def present(msg, field):
    v = rules_match.field_of(msg, field)
    return v is not rules_match.MISSING and v not in (None, "", False, 0, [], {})
