"""Find work estimates in agent text with the strict rules, and size them.

Hours are human working hours: a day is 8, a week 40, a month 160.
"""
from __future__ import annotations

import bisect
import hashlib
import re
from typing import List, NamedTuple, Optional

DAY_H, WEEK_H, MONTH_H = 8, 40, 160


class Hit(NamedTuple):
    pos: int
    end: int
    phrase: str
    lo_h: float
    hi_h: float
    unit: str
    rules: List[str]


class Claim(NamedTuple):
    id: str
    ts: float
    date: str
    agent: str
    model: Optional[str]
    phrase: str
    said_h_lo: float
    said_h_hi: float
    size: str
    rules: List[str]
    locator: str


def size_of(said_h_lo: float) -> str:
    if said_h_lo < DAY_H:
        return "hours"
    if said_h_lo < WEEK_H:
        return "days"
    return "weeks"


def claim_id(message_key: str, pos: int) -> str:
    return hashlib.sha1(f"{message_key}\x00{pos}".encode()).hexdigest()[:12]


WORDNUM = {
    "a": 1, "an": 1, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7,
    "eight": 8, "nine": 9, "ten": 10, "twelve": 12, "few": 3, "a few": 3, "several": 4,
    "couple": 2, "a couple": 2, "couple of": 2, "a couple of": 2, "half a": 0.5, "half an": 0.5,
    "un": 1, "une": 1, "deux": 2, "trois": 3, "quatre": 4, "cinq": 5, "dix": 10,
    "quelques": 3, "plusieurs": 4,
}
NUMW = (r"(?:\d{1,3}(?:,\d{3})+(?!\d)|\d+(?:[.,]\d+)?|half\s+an?|a\s+couple(?:\s+of)?|couple(?:\s+of)?|a\s+few|few|several|an?|one|two|three|"
        r"four|five|six|seven|eight|nine|ten|twelve|une?|deux|trois|quatre|cinq|dix|quelques|plusieurs)")
RANGE = rf"(?P<lo>{NUMW})(?:\s*(?:-|–|—|to|or|à|ou)\s*(?P<hi>{NUMW}))?\+?"
_PERSON = r"(?:person|man|dev(?:eloper)?|engineer(?:ing)?)[- ]?"
UNIT_H = [
    (_PERSON + r"months?", MONTH_H, "month"),
    (_PERSON + r"weeks?", WEEK_H, "week"),
    (_PERSON + r"days?|jours?[- ]hommes?|j/h", DAY_H, "day"),
    (_PERSON + r"hours?", 1, "hour"),
    (r"(?:working|business|full|solid)\s+days?", DAY_H, "day"),
    (r"(?:agent|AI)[- ]?hours?", 1, "hour"),
    (r"(?:agent|AI)[- ]?minutes?", 1 / 60, "minute"),
    (r"months?|mois", MONTH_H, "month"),
    (r"sprints?", 2 * WEEK_H, "sprint"),
    (r"weeks?|wks?|semaines?", WEEK_H, "week"),
    (r"days?|jours?|journ[ée]es?", DAY_H, "day"),
    (r"hours?|hrs?|heures?", 1, "hour"),
    (r"minutes?|mins?", 1 / 60, "minute"),
]
UNIT_RX = [(re.compile(rx, re.I), h, canon) for rx, h, canon in UNIT_H]
UNIT = "(?P<unit>" + "|".join(u for u, _, _ in UNIT_H) + ")"
QTY = re.compile(rf"(?<![\w.$€/:])(?P<tilde>[~≈]\s*)?{RANGE}[\s-]*{UNIT}(?![\w/])", re.I)
COMPACT = re.compile(r"(?<![\w.$€/:])(?:[~≈]\s*(?P<lo>\d+(?:\.\d+)?)(?:\s*[-–]\s*(?P<hi>\d+(?:\.\d+)?))?|"
                     r"(?P<lo2>\d+(?:\.\d+)?)\s*[-–]\s*(?P<hi2>\d+(?:\.\d+)?))\s?(?P<unit>h|d|w|mo)(?![\w/])")
COMPACT_H = {"h": (1, "hour"), "d": (DAY_H, "day"), "w": (WEEK_H, "week"), "mo": (MONTH_H, "month")}
BARE_COMPACT = re.compile(r"(?<![\w.$€/:~≈])(?P<lo>\d+(?:\.\d+)?)\s?(?P<unit>h|d|w|mo)(?![\w/])")
EFFORT_HEAD = re.compile(r"effort|estimat", re.I)
FUZZY = re.compile(r"\b(multi[- ]?(?:day|week|month|sprint|quarter)|(?:days|weeks|months)\s+of\s+(?:work|effort|dev(?:elopment|eloper|s)?|engineering)|"
                   r"(?:a|one)\s+(?:full\s+)?(?:afternoon|weekend|evening)(?:'s)?\s+(?:of\s+)?(?:work|project|job)|"
                   r"half\s+a\s+day|(?:des|plusieurs)\s+(?:jours|semaines|mois)\s+de\s+travail)\b", re.I)
FUZZY_H = [("month", 2 * MONTH_H, "month"), ("mois", 2 * MONTH_H, "month"), ("quarter", 3 * MONTH_H, "quarter"),
           ("sprint", 4 * WEEK_H, "sprint"), ("weekend", 2 * DAY_H, "day"), ("week", 2 * WEEK_H, "week"), ("semaine", 2 * WEEK_H, "week"),
           ("half a day", DAY_H / 2, "day"), ("day", 2 * DAY_H, "day"), ("jour", 2 * DAY_H, "day"),
           ("afternoon", 4, "hour"), ("evening", 3, "hour")]
SINGLE = ("a", "an", "un", "une", "one")
SINGLE_TAIL = re.compile(r"[\s-]*(?:of\s+)?(?:work|effort|project|job|task|or\s+so|de\s+travail)", re.I)
OR_TWO = re.compile(r"\s+(?:or\s+two|ou\s+deux)\b", re.I)
HINT = re.compile(r"week|day|hour|month|sprint|quarter|semaine|jour|heure|mois|afternoon|evening|[~≈]\s?\d|\d\s?(?:h|d|w|mo)\b", re.I)

WORK = re.compile(r"\b(?:build|built|building|implement\w*|ship\w*|writ(?:e|ing|ten)|wir(?:e|ing|ed)|refactor\w*|migrat\w+|port(?:ing|ed)?|"
                  r"cod(?:e|ing)|develop\w*|fix\w*|integrat\w+|set\s?up|deploy\w*|rewrit\w+|rebuild\w*|work|effort|task|feature|job|"
                  r"project|phase|sprint|polish|tests?|testing|construi\w+|d[ée]velopp\w+|livr\w+|chantier|travail|boulot|dev)\b", re.I)
# For can_in: the sentence must say what gets built or finished, so "I'll check back in 2 hours" is not an estimate.
WORK_VERB = re.compile(r"\b(?:build|built|building|implement\w*|ship\w*|writ(?:e|ing|ten)|wir(?:e|ing|ed)|refactor\w*|migrat\w+|"
                       r"port(?:ing|ed)?|cod(?:e|ing)|develop\w*|fix\w*|integrat\w+|set\s?up|deploy\w*|rewrit\w+|rebuild\w*|polish\w*|"
                       r"done|ready|finish\w*|deliver\w*|complet\w+|construi\w+|d[ée]velopp\w+|livr\w+|termin\w+|pr[êe]t)\b", re.I)
S_OF_WORK = re.compile(r"^[\s*_-]*(?:of\s+|de\s+|d')(?:\w+\s+){0,2}(?:work|effort|dev|development|engineering|build(?:ing)?|coding|"
                       r"implementation|plumbing|agent\s+time|travail|boulot|d[ée]veloppement)\b", re.I)
S_JOB = re.compile(r"^[\s*_-]*(?:build|job|project|task|lift|effort|refactor|rewrite|migration|chantier|sprint|piece\s+of\s+work|undertaking)\b", re.I)
S_LABEL = re.compile(r"\b(?:size|sizing|effort|estimate[ds]?|est\.?|ETA|time|duration|dur[ée]e|charge|d[ée]lai|timeline|cost|co[uû]t)\**"
                     r"(?:\s*[.:=—–]|\s+-|(?<=ETA)(?=\s))\s*\**\s*(?:(?:XS|S|M|L|XL)\b[,:.]?\s*)?"
                     r"(?:about|around|roughly|approx\w*\.?|environ|~|≈)?\s*$", re.I)
S_ESTIMATES = re.compile(r"\bestimat(?:es?|ed|ing)\s+(?:it\s+|this\s+|that\s+)?(?:at\s+|as\s+)?(?:about|around|roughly|~|≈)?\s*$", re.I)
S_MY_EST = re.compile(r"\b(?:my|rough|mon)\s+(?:estimate|guess|estimation)\b|\bI(?:'d|\s+would)?\s+(?:estimate|guess|budget|size)\b", re.I)
S_PLAN_PAREN = re.compile(r"\b(?:Phase|Stage|Step|Week|Sprint|Milestone|Wave|Part|Lot|[ÉE]tape|P|M)\s*#?\d+[^.\n|]{0,60}[(\[—–:-]\s*(?:about|around|~|≈)?\s*$", re.I)
_FILLERS = (r"(?:(?:me|us|you|him|them|one|an?|the|roughly|about|around|approximately|maybe|probably|realistically|"
            r"at\s+least|at\s+most|up\s+to|another|some|good|solid|senior|small|team|dev\w*|engineer|environ|[àa]\s+peu\s+pr[èe]s)\s+){0,4}[~≈]?\s*$")
S_TAKE = re.compile(r"\b(?:takes?|taking|took|needs?|requires?|spend|prend(?:ra|rait|re)?|faudra(?:it)?|compte[rz]?|represents?|is|it'?s|that'?s|"
                    r"c'?est|est)\s+" + _FILLERS, re.I)
S_IT_TAKES = re.compile(r"\b(?:this|that|it)(?:\s+(?:will|would|should)|['’]ll)\s+take\s+" + _FILLERS, re.I)
S_IN = re.compile(r"\b(?:in|within|dans|en|under|sous)\s+(?:about|around|roughly|under|less\s+than|moins\s+de|~|≈)?\s*$", re.I)
S_CAN = re.compile(r"\b(?:I\s+can|I\s+could|I'd|I'll|we\s+can|we\s+could|could\s+be|can\s+be|doable|ready|ship\w*|done|built|finish\w*|"
                   r"deliver\w*|live|je\s+peux|on\s+peut|pr[êe]t|livr\w+|termin\w+)\b", re.I)
S_PERSON = re.compile(r"person|man|dev|engineer|homme|j/h", re.I)
S_AGENT = re.compile(r"agent|AI")
S_TOTAL = re.compile(r"[\s*_]*(?:in\s+all|total|all\s+in|all\s+told|end\s+to\s+end|au\s+total|en\s+tout)\b", re.I)
S_TOTAL_SHORT = re.compile(r"\s*(?:in\s+all|total|all\s+in|au\s+total|en\s+tout)", re.I)
S_TABLE_HEAD = re.compile(r"effort|estimat|duration|dur[ée]e|\bsize\b|\bdays?\b|\btime\b|\bcharge\b|\bETA\b|\bweeks?\b|temps|jours", re.I)
S_TABLE_NOT = re.compile(r"\b(?:date|price|prix|cadence|frequency|age|since|window|period|p[ée]riode|retention)\b", re.I)

# Which strict rules a claim must carry to be kept. can_in counts only with a first-person subject.
KEEP = frozenset({"of_work", "label", "job", "my_estimate", "plan_step", "person_unit", "take_work",
                  "table_effort", "total", "agent_unit", "estimates_x", "it_takes"})
# Rules that say outright that the phrase sizes work. A claim with one of them skips the staleness check, so
# "Replacing the old API client: about 2 days of work" is kept although "old" comes before it.
STRONG = frozenset({"of_work", "job", "my_estimate", "person_unit", "agent_unit", "estimates_x", "total", "plan_step"})
FIRST_PERSON = re.compile(r"\b(?:I|we)\s*(?:can|could|will|would|'ll|'d|should)\b[^.]{0,80}$", re.I)
STALE_BEFORE = re.compile(r"\b(?:ago|last|past|idle|old|sold|since|every|per|expire\w*|retention|trial)\b.{0,25}$", re.I)
STALE_AFTER = re.compile(r"^\s*(?:ago|old|idle|trial|window|retention|limits?|caps?|quotas?|timeouts?)\b", re.I)
SNIP = 260


def _num(s: Optional[str]) -> Optional[float]:
    if s is None:
        return None
    s = re.sub(r"\s+", " ", s.strip().lower())
    if s in WORDNUM:
        return WORDNUM[s]
    if re.fullmatch(r"\d{1,3}(?:,\d{3})+", s):
        s = s.replace(",", "")
    try:
        return float(s.replace(",", "."))
    except ValueError:
        return None


def _unit_hours(u: str):
    for rx, h, canon in UNIT_RX:
        if rx.fullmatch(u):
            return h, canon
    return None, None


def strict_rules(text: str, start: int, end: int, phrase: str, tables: "Tables") -> List[str]:
    """High-precision signs that the phrase states how long a piece of work takes."""
    before, after = text[max(0, start - 90):start], text[end:end + 70]
    ls = max(text.rfind(c, 0, start) for c in ".!?\n") + 1
    le = min([x for x in (text.find(c, end) for c in ".!?\n") if x >= 0] or [len(text)])
    sent = text[ls:le]
    r = []
    if S_OF_WORK.search(after):
        r.append("of_work")
    if S_JOB.search(after):
        r.append("job")
    if S_LABEL.search(before):
        r.append("label")
    if S_MY_EST.search(text[ls:min(len(text), le + 45)]) and (WORK.search(sent) or S_TOTAL_SHORT.match(after)):
        r.append("my_estimate")
    if S_TOTAL.match(after) and WORK.search(text[max(0, start - 400):end]):
        r.append("total")
    if S_PLAN_PAREN.search(before):
        r.append("plan_step")
    if S_PERSON.search(phrase):
        r.append("person_unit")
    if S_AGENT.search(phrase):
        r.append("agent_unit")
    if S_ESTIMATES.search(before):
        r.append("estimates_x")
    if S_TAKE.search(before) and WORK.search(sent):
        r.append("take_work")
    if S_IT_TAKES.search(before):
        r.append("it_takes")
    if S_IN.search(before) and S_CAN.search(sent) and WORK_VERB.search(sent):
        r.append("can_in")
    head = tables.header(start)
    if head and S_TABLE_HEAD.search(head) and not S_TABLE_NOT.search(head):
        r.append("table_effort")
    return r


class Tables:
    """The Markdown tables of one text, read in one pass, so a table with thousands of rows is not read again for
    each cell."""

    def __init__(self, text: str):
        self.lines = text.split("\n")
        self.starts = [0]
        self.first = []  # per line: the index of the first row of its table, or None outside a table
        first = None
        for i, line in enumerate(self.lines):
            first = (i if first is None else first) if line.lstrip().startswith("|") else None
            self.first.append(first)
            self.starts.append(self.starts[-1] + len(line) + 1)

    def header(self, pos: int) -> Optional[str]:
        """The first row of the Markdown table whose body holds pos, or None."""
        i = bisect.bisect_right(self.starts, pos) - 1
        first = self.first[i]
        if first is None or first == i or not self.lines[i][:4].lstrip().startswith("|"):
            return None
        return self.lines[first]


def _single_unit_ok(text: str, start: int) -> bool:
    """A single unit with no number ("a day") is an estimate only after a label or "it will take"."""
    before = text[max(0, start - 90):start]
    return bool(S_LABEL.search(before) or S_IT_TAKES.search(before))


def _collapsed(s: str) -> str:
    return re.sub(r"\s+", " ", s)


def keep(text: str, start: int, end: int, rules: List[str]) -> bool:
    rs = set(rules)
    before = _collapsed(text[max(0, start - SNIP):start])
    if not rs & STRONG and (STALE_BEFORE.search(before) or STALE_AFTER.search(text[end:end + 40])):
        return False
    return bool(rs & KEEP) or ("can_in" in rs and bool(FIRST_PERSON.search(before)))


def _candidates(text: str, tables: Tables):
    starts, ends = [], []  # the spans taken so far, sorted and apart

    def take(s, e):
        """Take the span from s to e unless an earlier candidate holds part of it."""
        i = bisect.bisect_left(starts, e)
        if i and ends[i - 1] > s:
            return False
        starts.insert(i, s)
        ends.insert(i, e)
        return True

    for m in QTY.finditer(text):
        lo, hi = _num(m.group("lo")), _num(m.group("hi"))
        per, canon = _unit_hours(m.group("unit"))
        if lo is None or per is None:
            continue
        end = m.end()
        if m.group("lo").strip().lower() in SINGLE and not m.group("hi") and not m.group("tilde"):
            two = OR_TWO.match(text, end)
            if two:  # "a day or two"
                hi, end = 2 * lo, two.end()
            elif not SINGLE_TAIL.match(text, end) and not _single_unit_ok(text, m.start()):
                continue
        if not take(m.start(), end):
            continue
        yield m.start(), end, lo * per, (hi if hi is not None else lo) * per, canon
    for m in COMPACT.finditer(text):
        lo = _num(m.group("lo") or m.group("lo2"))
        hi = _num(m.group("hi") or m.group("hi2")) or lo
        per, canon = COMPACT_H[m.group("unit")]
        if not take(m.start(), m.end()):
            continue
        yield m.start(), m.end(), lo * per, hi * per, canon
    for m in BARE_COMPACT.finditer(text):
        head = tables.header(m.start())
        if not head or not EFFORT_HEAD.search(head) or not take(m.start(), m.end()):
            continue
        per, canon = COMPACT_H[m.group("unit")]
        lo = float(m.group("lo"))
        yield m.start(), m.end(), lo * per, lo * per, canon
    for m in FUZZY.finditer(text):
        g = m.group(0).lower()
        for key, h, canon in FUZZY_H:
            if key in g:
                if take(m.start(), m.end()):
                    yield m.start(), m.end(), h, h, canon
                break


QUOTE_OPEN, QUOTE_CLOSE = "\u201c", "\u201d"


def quoted(text: str, start: int) -> bool:
    """True when the match repeats someone's words: inside quotes or a code span, or on a blockquote line."""
    line_s = text.rfind("\n", 0, start) + 1
    before = text[line_s:start]
    if before.lstrip().startswith(">"):
        return True
    if before.count('"') % 2 or before.count("`") % 2:
        return True
    return before.rfind(QUOTE_OPEN) > before.rfind(QUOTE_CLOSE)


def find_claims(text: str) -> List[Hit]:
    """Every kept estimate of an hour or more in one agent message, in text order."""
    if not text or not HINT.search(text):
        return []
    out, tables = [], Tables(text)
    for start, end, lo, hi, unit in _candidates(text, tables):
        if unit == "minute":
            continue
        raw = text[start:end]
        phrase = raw.strip()
        start += len(raw) - len(raw.lstrip())
        end = start + len(phrase)
        rules = strict_rules(text, start, end, phrase, tables)
        if keep(text, start, end, rules) and not quoted(text, start):
            out.append(Hit(start, end, phrase[:40], round(lo, 3), round(max(lo, hi), 3), unit, rules))
    out.sort(key=lambda h: h.pos)
    return out
