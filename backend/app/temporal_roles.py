"""Conservative temporal checks for explicit present-tense status claims."""

import re
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Literal

from app.text import tokens

PRESENT = re.compile(
    r"^(?P<subject>[\w][\w .’'-]{0,99}?)\s+"
    r"(?:is\s+(?:currently\s+)?|(?:currently\s+)?serves as\s+|holds the office of\s+)"
    r"(?:the\s+|an?\s+)?(?P<role>[^.!?;,:]{2,140})[.!?]?$",
    re.I,
)
OFFICE = re.compile(
    r"\b(?:president|prime minister|minister|governor|mayor|chancellor|chair(?:person|man|woman)?|"
    r"chief executive(?: officer)?|ceo|director|secretary(?:-general)?|monarch|king|queen|"
    r"emperor|speaker|premier|pope|senator|representative|ambassador|coach|captain)\b",
    re.I,
)
MONTH = (
    r"January|February|March|April|May|June|July|August|September|October|November|December"
    r"|Jan|Feb|Mar|Apr|Jun|Jul|Aug|Sep|Sept|Oct|Nov|Dec"
)
DATE = (
    rf"(?:{MONTH})\s+\d{{1,2}},?\s+\d{{4}}|\d{{1,2}}\s+(?:{MONTH})\s+\d{{4}}"
    r"|\d{4}-\d{2}-\d{2}|\d{4}"
)
END_DATE = re.compile(
    rf"\b(?:ended(?:\s+on|\s+in)?|until|through|to|retired(?:\s+on|\s+in)?)\s+(?P<date>{DATE})\b",
    re.I,
)
START_DATE = re.compile(rf"\s+since\s+(?P<date>{DATE})\b", re.I)
PAST_CUE = re.compile(r"\b(?:was|formerly|former|served as|retired|succeeded by|term ended|until)\b", re.I)
ORDINAL = r"\d+(?:st|nd|rd|th)"
CURRENT_CUE = rf"(?:is\s+(?:the\s+)?(?:{ORDINAL}\s+and\s+)?(?:current|incumbent)|(?:currently\s+)?serves as|holds the office of)"
NAME = r"[A-Z][\w.’'-]*(?:\s+[A-Z][\w.’'-]*){1,5}"
INCUMBENT_RANK_CUE = re.compile(
    rf"\b(?:current|incumbent|since|sworn in|took office|assumed office|is (?:the )?{ORDINAL})\b", re.I
)
TemporalMismatch = Literal["past_tenure", "different_incumbent", "ambiguous_past_tenure"]


@dataclass(frozen=True)
class PresentRole:
    subject: str
    role: str
    office_title: str | None


def present_role(claim: str) -> PresentRole | None:
    match = PRESENT.fullmatch(claim.strip())
    if not match:
        return None
    subject, role = match["subject"].strip(), match["role"].strip()
    if len(subject.split()) > 8 or re.match(
        r"^(?:not|possibly|probably|no longer|former|retired|past|previous)\s", role, re.I
    ):
        return None
    office = OFFICE.search(role)
    # Keep the complete title (including its jurisdiction), without a current/as-of qualifier.
    title = re.sub(
        r"^(?:\d+(?:st|nd|rd|th)\s+(?:and\s+)?)?(?:current\s+|incumbent\s+)?", "", role, flags=re.I
    )
    title = re.split(r"\s+(?:since|as of|from)\s+", title, maxsplit=1, flags=re.I)[0].strip()
    return PresentRole(subject, role, title if office else None)


def _past(value: str, *, allow_today: bool = False) -> bool:
    today = datetime.now(timezone.utc).date()
    if len(value) == 4:
        return int(value) <= today.year if allow_today else int(value) < today.year
    value = value.replace(",", "").replace("Sept ", "Sep ")
    for fmt in ("%B %d %Y", "%b %d %Y", "%d %B %Y", "%d %b %Y", "%Y-%m-%d"):
        try:
            date = datetime.strptime(value, fmt).date()
            return date <= today if allow_today else date < today
        except ValueError:
            continue
    return False


def _office_pattern(claim: PresentRole, title: str) -> str:
    role = claim.office_title or claim.role
    office = OFFICE.search(role)
    if office and title.casefold() == role.casefold():
        # An exact office page can abbreviate its own title. Reject a different jurisdiction.
        return rf"(?:{re.escape(role)}|{re.escape(office[0])}(?!\s+of\b))(?![\w-])"
    return rf"{re.escape(role)}(?![\w-])"


def _incumbent_patterns(claim: PresentRole, title: str, person: str) -> tuple[str, str, str]:
    role = _office_pattern(claim, title)
    return (
        rf"{person}\s+{CURRENT_CUE}\s+(?:the\s+)?{role}",
        rf"{person}\s+has served as\s+(?:the\s+)?{role}(?={START_DATE.pattern})",
        rf"(?:the\s+)?(?:current|incumbent)\s+{role}\s+is\s+{person}",
    )


def _current_statement(snippet: str, match: re.Match[str]) -> bool:
    start = START_DATE.match(snippet, match.end())
    return not END_DATE.search(snippet) and (start is None or _past(start["date"], allow_today=True))


def explicit_incumbent(claim: PresentRole, snippet: str, title: str) -> bool:
    person = rf"(?<!\w){re.escape(claim.subject)}(?!\w)"
    if title.casefold() == claim.subject.casefold():
        person = rf"(?:{person}|\b(?:he|she|they)\b)"
    return any(
        (match := re.search(pattern, snippet, re.I)) is not None and _current_statement(snippet, match)
        for pattern in _incumbent_patterns(claim, title, person)
    )


def weak_office_reference(claim: PresentRole, snippet: str, title: str) -> bool:
    if not claim.office_title or explicit_incumbent(claim, snippet, title):
        return False
    office = OFFICE.search(claim.office_title)
    return bool(
        (office and re.search(rf"\b{ORDINAL}\s+{re.escape(office[0])}\b", snippet, re.I))
        or re.match(r"^(?:family|cabinet|early life) of\s", title, re.I)
    )


def incumbent_passage(claim: PresentRole | None, snippet: str, title: str) -> bool:
    """Rank office-page incumbent cues ahead of definitions, without changing evidence scores."""
    if not claim or not claim.office_title or title.casefold() != claim.office_title.casefold():
        return False
    if any(
        re.search(pattern, snippet, re.I) for pattern in _incumbent_patterns(claim, title, rf"(?-i:{NAME})")
    ):
        return True
    recent_years = {str(datetime.now(timezone.utc).year - offset) for offset in range(5)}
    return bool(INCUMBENT_RANK_CUE.search(snippet)) and (
        bool(re.search(rf"\b{NAME}\b", snippet)) or bool(tokens(snippet) & recent_years)
    )


def temporal_mismatch(claim: PresentRole, snippet: str, title: str) -> TemporalMismatch | None:
    subject = re.escape(claim.subject)
    subject_pattern = rf"(?<!\w){subject}(?!\w)"
    role = claim.office_title or claim.role
    office = OFFICE.search(role)
    role_prefix = rf"{re.escape(role)}(?!\w)"
    # Bind the cue to the claimed subject and role, or to a passage from the subject's own article.
    subject_article = title.strip().casefold() == claim.subject.casefold()
    office_article = bool(claim.office_title and title.strip().casefold() == claim.office_title.casefold())

    def matches_role(text: str) -> bool:
        return bool(re.search(rf"(?<!\w){role_prefix}", text, re.I)) or bool(
            office_article and office and re.search(rf"\b{re.escape(office[0])}\b", text, re.I)
        )

    if explicit_incumbent(claim, snippet, title):
        return None

    if office:
        for pattern in _incumbent_patterns(claim, title, r"(?P<name>(?-i:" + NAME + "))"):
            incumbent = re.match(pattern, snippet.strip(), re.I)
            if incumbent and _current_statement(snippet, incumbent):
                left, right = claim.subject.casefold().split(), incumbent["name"].casefold().split()
                if (
                    len(left) >= 2
                    and left[-1] != right[-1]
                    and not (set(left) <= set(right) or set(right) <= set(left))
                ):
                    return "different_incumbent"

    mention = re.search(subject_pattern, snippet, re.I)
    if mention:
        # Ignore historical cues in text before the named subject or in subsequent sentences.
        clause = re.split(r"(?<=[.!?])\s+", snippet[mention.end() :].lstrip(), maxsplit=1)[0]
    elif subject_article and re.match(
        r"^\s*(?:(?:their|his|her|the) term|(?:he|she|they) (?:was|served))\b", snippet, re.I
    ):
        clause = snippet
    else:
        return None

    end_dates = [m["date"] for m in END_DATE.finditer(clause)]
    if end_dates and not all(_past(end) for end in end_dates):
        return None
    if not PAST_CUE.search(clause):
        return None
    tenure_prefix = re.match(
        r"^(?:(?:he|she|they) )?(?:is (?:a )?retired politician who )?"
        r"(?:was|served as|formerly served as|is (?:a |the )?former)\s+"
        r"(?:the\s+|an?\s+)?(?:\d+(?:st|nd|rd|th)\s+)?",
        clause,
        re.I,
    )
    tenure_role = clause[tenure_prefix.end() :] if tenure_prefix else ""
    if tenure_role and re.match(role_prefix, tenure_role, re.I):
        if end_dates and re.search(r"\b(?:served|term ended|until|retired|from)\b", clause, re.I):
            return "past_tenure"
        return "ambiguous_past_tenure"
    if matches_role(clause) and re.match(r"^was succeeded by\b", clause, re.I):
        return "ambiguous_past_tenure"
    if office and re.match(
        rf"^(?:(?:he|she|they) )?(?:was|served as|is (?:a |the )?former)\s+"
        rf"(?:the\s+|an?\s+)?(?:\d+(?:st|nd|rd|th)\s+)?{re.escape(office[0])}"
        r"(?=\s+(?:from|until|for|since|in)\b|[.,;]|$)",
        clause,
        re.I,
    ):
        return "ambiguous_past_tenure"
    if (
        office
        and re.match(r"^(?:['’]s\s+|(?:their|his|her|the)\s+)?term ended\b", clause, re.I)
        and end_dates
    ):
        return "ambiguous_past_tenure"
    if re.match(r"^(?:is (?:a )?)?retired politician\b", clause, re.I) and office:
        return "ambiguous_past_tenure"
    return None
