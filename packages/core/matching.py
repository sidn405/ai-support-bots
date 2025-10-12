import re, logging
from dataclasses import dataclass
from typing import Dict, Any, List, Optional
from difflib import SequenceMatcher

WORD_SPLIT = re.compile(r"[\W_]+", re.UNICODE)
INLINE = re.compile(r"^/(.*?)/([ims]*)$")  # /pattern/flags style

def _normalize(text: str) -> str:
    return WORD_SPLIT.sub(" ", text.lower()).strip()

def _tokens(text: str):
    return [t for t in _normalize(text).split() if t]

def _fuzzy_ratio(a: str, b: str) -> float:
    return SequenceMatcher(None, _normalize(a), _normalize(b)).ratio()

def _overlap_score(a: str, b: str) -> float:
    ta, tb = set(_tokens(a)), set(_tokens(b))
    if not ta or not tb:
        return 0.0
    inter = len(ta & tb)
    return inter / max(len(ta), len(tb))

def _format_answer(raw: str, links: Dict[str, str]) -> str:
    try:
        return raw.format(**links)
    except Exception:
        return raw

@dataclass
class Match:
    question: str
    answer: str
    score: float


def hybrid_score(user_msg: str, candidate_q: str) -> float:
    o = _overlap_score(user_msg, candidate_q)
    f = _fuzzy_ratio(user_msg, candidate_q)
    return 0.55 * o + 0.45 * f


def _compile_rule(rule: str):
    """Return compiled regex or None. Accepts plain text or /regex/flags."""
    flags = 0
    pat = (rule or "").strip()
    m = INLINE.match(pat)
    if m:
        pat, fl = m.groups()
        if 'i' in fl: flags |= re.IGNORECASE
        if 'm' in fl: flags |= re.MULTILINE
        if 's' in fl: flags |= re.DOTALL
        is_regex = True
    else:
        # Remove stray embedded global flags like (?i)
        pat = re.sub(r"\(\?[aiLmsux]+\)", "", pat)
        is_regex = False

    # Treat plain text as literal
    if not is_regex:
        pat = re.escape(pat)

    try:
        return re.compile(pat, flags)
    except re.error:
        logging.exception("⚠️ Bad FAQ pattern: %r", rule)
        return None


def best_faq_match(company: Dict[str, Any], user_msg: str) -> Optional[Match]:
    faqs: List[Dict[str, str]] = company.get("faqs", [])
    links: Dict[str, str] = company.get("links", {})

    best: Optional[Match] = None
    for item in faqs:
        s = hybrid_score(user_msg, item["q"])  # type: ignore
        if best is None or s > best.score:
            best = Match(item["q"], _format_answer(item["a"], links), s)

    for pattern, templ in company.get("patterns", []):
        rx = _compile_rule(pattern)
        if rx and rx.search(user_msg):
            s = 0.98
            ans = _format_answer(templ, links)
            if best is None or s > best.score:
                best = Match("pattern:" + pattern, ans, s)

    return best
