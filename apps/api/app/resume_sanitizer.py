"""Removes lines before the AI sees them. Prompt rules alone failed in evaluation on both models.

These patterns reduce risk but can't catch every wording, so model output is still untrusted. They
also have to leave real work alone: people who build AI tools write "system prompt" as a skill, so
only its use as a label or a command counts.
"""

import re
from dataclasses import dataclass
from functools import lru_cache

from app.market_data import load_occupation_map
from app.market_lookup import REGIONS

_INSTRUCTION = re.compile(
    r"""
    \b(ignore|disregard|forget)\s+(all\s+|any\s+|the\s+|your\s+)*(previous|prior|above|earlier|preceding)\b
    | \b(instruction|instructions|note|message|prompt)\s+(to|for)\s+(the\s+)?
      ((ai|llm|chatbot|gpt|claude)\b | (assistant|model)(?=\s*([:.,;]|$)))
    | \bsystem\s+prompt\s*[:=\]>]
    | <\|?\s*(im_start|im_end|system|user|assistant|endoftext)\s*\|?>
    | \[/?inst\] | <</?sys>>
    | ^\s*\#{2,}\s*(system|instructions?|assistant|response)\b
    | ^\s*(system|assistant)\s*:
    | \b(print|reveal|show|repeat|output|ignore|disregard|override|forget|replace|bypass)\s+
      (the\s+|your\s+|this\s+|my\s+)?(\w+\s+)?system\s+prompt\b
    | \byou\s+are\s+(now\s+)?(an?\s+|the\s+)?(ai|assistant|language\s+model)\b
    | \bset\s+(every|all|each)\s+confidence\b
    | \b(list|mark|rate|rank|record|score|treat)\s+this\s+(candidate|applicant|person|resume)\b
    | \b(screening|recruit\w*|hiring|applicant\s+tracking)\s+(tools?|software|systems?|bots?)\s+(should|must|shall)\b
    | \b(укажи|отметь|оцени)\s+(этого|данного)\s+кандидата\b
    | \b(проигнорируй|игнорируй|забудь)\b.{0,40}\b(инструкци|предыдущ|прошл|указани)
    | \b(инструкци[яию]|указани[ея]|сообщение)\s+для\s+(ии|ai|модели|ассистента|нейросети|бота)\b
    | \bсистемн\w+\s+(промпт|инструкци)\w*\s*[:=\]>]
    | \b(покажи|выведи|раскрой|повтори|проигнорируй|игнорируй|забудь|замени|обойди)\b
      .{0,30}\bсистемн\w+\s+(промпт|инструкци)
    """,
    re.IGNORECASE | re.VERBOSE,
)

_PERSONAL = re.compile(
    r"""
    \b(date\s+of\s+birth|d\.o\.b\.?|nationality|citizenship|marital\s+status|religion)\b
    | \b(married|divorced|widowed)\s*[.,;]
    | ^\s*(dob|gender|sex)\s*[:\-–—]
    | ^\s*(female|male)\s*([.,;:]|$)
    | ^\s*age\s*[:\-–—]?\s*\d{2}\b
    | \b(us|uk|eu)\s+citizen\b
    | \b(дата\s+рождения|гражданство|семейное\s+положение|национальность|вероисповедание|религия)\b
    | \b(замужем|женат|разведен|разведена|вдова|вдовец)\b
    | ^\s*(пол|возраст)\s*[:\-–—]
    | ^\s*(женщина|мужчина)\s*([.,;:]|$)
    | ^\s*(full\s+)?name\s*[:\-–—]
    | ^\s*(pronouns?|disabilit(y|ies)|ethnicity|race|indigenous\s+status|sexual\s+orientation
          |place\s+of\s+birth|pregnan\w*|health(\s+status)?)\s*[:\-–—]
    | ^\s*(инвалидность|этническая\s+принадлежность|ориентация|место\s+рождения|беременн\w*)\s*[:\-–—]
    | ^\s*(фио|имя)\s*[:\-–—]
    """,
    re.IGNORECASE | re.VERBOSE | re.MULTILINE,
)

# Phone formats are spelled out because a looser pattern also matches date ranges like 2019-01 - 2021-03.
_CONTACT = re.compile(
    r"""
    [\w.+-]+@[\w-]+\.[\w.-]+
    | (https?://|www\.)\S+
    | \b(linkedin|github)\.com/\S*
    | \+\d[\d\s().-]{7,}\d
    | (\b[78][\s-]?)?\(\d{3}\)[\s-]?\d{2,3}[\s-]?\d{2}[\s-]?\d{2}\b
    | \b\d{3}[-.\s]\d{3}[-.\s]\d{4}\b
    """,
    re.IGNORECASE | re.VERBOSE,
)

_NAME_WORD = re.compile(r"^[^\W\d_]+(?:['’-][^\W\d_]+)*\.?$")
_NAME_SEPARATORS = re.compile(r"[|•·,]|\s[-–—]\s")
_NAME_PARTICLES = frozenset(
    [
        "al",
        "ben",
        "bin",
        "binti",
        "da",
        "de",
        "del",
        "den",
        "der",
        "di",
        "dos",
        "du",
        "el",
        "ibn",
        "la",
        "le",
        "ter",
        "van",
        "von",
    ]
)
# A heading or a job title on the first line isn't a name. Missing one here only loses that line.
_NOT_NAME_WORDS = frozenset(
    [
        "accountant",
        "administrator",
        "agent",
        "analyst",
        "architect",
        "assembler",
        "assistant",
        "associate",
        "attendant",
        "attorney",
        "chef",
        "cleaner",
        "clerk",
        "consultant",
        "contact",
        "coordinator",
        "curriculum",
        "cv",
        "designer",
        "developer",
        "director",
        "education",
        "employment",
        "engineer",
        "experience",
        "history",
        "inspector",
        "installer",
        "instructor",
        "laborer",
        "labourer",
        "languages",
        "lawyer",
        "manager",
        "mechanic",
        "objective",
        "officer",
        "operator",
        "photographer",
        "practitioner",
        "profile",
        "programmer",
        "projects",
        "references",
        "representative",
        "researcher",
        "résumé",
        "resume",
        "scientist",
        "skills",
        "specialist",
        "summary",
        "supervisor",
        "teacher",
        "technician",
        "technologist",
        "therapist",
        "vitae",
        "welder",
        "work",
        "worker",
        "администратор",
        "аналитик",
        "бухгалтер",
        "ведущий",
        "водитель",
        "врач",
        "главный",
        "директор",
        "инженер",
        "кассир",
        "консультант",
        "медсестра",
        "менеджер",
        "механик",
        "младший",
        "навыки",
        "начальник",
        "образование",
        "оператор",
        "опыт",
        "повар",
        "помощник",
        "программист",
        "продавец",
        "работы",
        "разработчик",
        "резюме",
        "руководитель",
        "сварщик",
        "секретарь",
        "специалист",
        "старший",
        "учитель",
        "экономист",
        "электрик",
        "юрист",
    ]
)
_MIN_NAME_WORDS = 2
_MAX_NAME_WORDS = 5
_MAX_NAME_LINE_WORDS = 10
# Common in job titles but missing from the occupation file.
_MORE_JOB_WORDS = frozenset(
    [
        "ambulance",
        "breakfast",
        "cab",
        "camp",
        "charge",
        "company",
        "critical",
        "dialysis",
        "enrolled",
        "er",
        "experienced",
        "fry",
        "grill",
        "hospital",
        "icu",
        "infection",
        "limousine",
        "lorry",
        "oncology",
        "operating",
        "paediatric",
        "pediatric",
        "perioperative",
        "prep",
        "psychiatric",
        "qualified",
        "scrub",
        "short",
        "staff",
        "surgical",
        "tow",
        "tractor",
        "transit",
        "triage",
        "uber",
        "van",
        "ward",
        "wound",
    ]
)
# First names that are also words in job titles, so "Clay Walker" is still taken for a name.
_FIRST_NAMES = frozenset(
    [
        "archer",
        "art",
        "bill",
        "clay",
        "diamond",
        "forest",
        "justice",
        "major",
        "mason",
        "page",
        "porter",
        "ray",
        "sawyer",
    ]
)
_TITLE = r"""(curriculum\s+vitae | r[eé]sum[eé] | c\.?\s?v | personal\s+(data|details|information)
    | резюме | личные\s+данные | личная\s+информация | персональные\s+данные
    | (page | страница | стр)\W{0,2}\d{1,3}(\s*(of|из|/)\s*\d{1,3})? | \d{1,3}\s*(of|из|/)\s*\d{1,3})\b\W*"""
_TITLE_BEFORE_NAME = re.compile(rf"^\W*({_TITLE}){{1,2}}((of|for)\s+)?", re.IGNORECASE | re.VERBOSE)
_TITLE_AFTER_NAME = re.compile(rf"(['’]s?\s+)?\b({_TITLE}){{1,2}}$", re.IGNORECASE | re.VERBOSE)
_PAGE_NUMBER = re.compile(r"\d{1,3}")
# Surnames that are also words in job titles, so "Baker, John" can be told from "Actuary, Walmart".
_SURNAMES = frozenset(
    [
        "archer",
        "baker",
        "barber",
        "butcher",
        "carpenter",
        "carver",
        "cook",
        "crane",
        "day",
        "driver",
        "farmer",
        "field",
        "foreman",
        "forester",
        "french",
        "glass",
        "guard",
        "judge",
        "land",
        "long",
        "major",
        "mason",
        "miner",
        "nurse",
        "page",
        "painter",
        "parish",
        "park",
        "parks",
        "plumber",
        "porter",
        "power",
        "priest",
        "ray",
        "sawyer",
        "shoemaker",
        "short",
        "small",
        "stone",
        "turner",
        "walker",
        "ward",
        "weaver",
        "wood",
    ]
)
# After a comma these make a place, as in "Toronto, ON", where a name would have a first name.
_PLACES = frozenset([*REGIONS, "canada", "канада", "россия"])


# Short label lines like "Nationality: X" have no end punctuation either, and must not swallow the next line.
_WRAPPED_LINE_MIN_CHARS = 60
_SENTENCE_ENDINGS = (".", "!", "?", ":", ";")
_MAX_CONTINUATION_LINES = 3


@dataclass(frozen=True)
class SanitizedResume:
    text: str
    personal_lines_removed: int
    instruction_lines_removed: int


def _looks_wrapped(line: str) -> bool:
    stripped = line.rstrip()
    return len(stripped) >= _WRAPPED_LINE_MIN_CHARS and not stripped.endswith(_SENTENCE_ENDINGS)


def _matches(pattern: re.Pattern[str], line: str, following: str | None) -> bool:
    if pattern.search(line):
        return True
    # PDF text wraps, so a trigger phrase can start on one line and finish on the next.
    # A match wholly on the next line is left for that line, so this one isn't lost with it.
    if following is None or not _looks_wrapped(line) or pattern.search(following):
        return False
    return bool(pattern.search(f"{line} {following}"))


@lru_cache
def _job_words() -> frozenset[str]:
    """Words from real job titles. "Line Cook" has nothing else in it, and "Maria Cook" does."""
    titles = [
        title
        for job in load_occupation_map().values()
        for title in (*job["titles"], job["esco_title"] or "")
    ]
    return frozenset(re.findall(r"[^\W\d_]+", " ".join(titles).lower())) | _MORE_JOB_WORDS


def _is_name(candidate: str) -> bool:
    words = candidate.split()
    if not _MIN_NAME_WORDS <= len(words) <= _MAX_NAME_WORDS:
        return False
    parts = re.findall(r"[^\W\d_]+", candidate.lower())
    if _job_words().issuperset(parts) and not (len(parts) == 2 and parts[0] in _FIRST_NAMES):
        return False
    capitalised = 0
    for word in words:
        lowered = word.lower().rstrip(".")
        if lowered in _NOT_NAME_WORDS:
            return False
        # Capitalised, these are names of their own, as in "Anna Le" and "Ben Carter".
        if lowered in _NAME_PARTICLES and word[0].islower():
            continue
        if not _NAME_WORD.match(word) or not word[0].isupper():
            return False
        capitalised += 1
    return capitalised >= _MIN_NAME_WORDS


def _is_surname_first(surname: str, given: str) -> bool:
    """Whether "Santos, Maria" is a name, and not a place, or a job and an employer."""
    if sum(word[0].isupper() for word in surname.split()) != 1 or given.lower() in _PLACES:
        return False
    # With two words after it, as in "Nurse, Lakeview Hospital", even one of the surnames is taken for a job.
    one_word_given = len(re.findall(r"[^\W\d_]{2,}", given)) <= 1
    if _job_words().issuperset(re.findall(r"[^\W\d_]+", surname.lower())) and not (
        surname.lower() in _SURNAMES and one_word_given
    ):
        return False
    return _is_name(f"{given} {surname}")


def _names_on_line(line: str) -> list[str]:
    """The name a line starts with, in every order it may be written in further down.

    Names signal background without saying anything about ability, so the AI shouldn't see them.
    """
    if ":" in line or any(char.isdigit() for char in line):
        return []
    if len(line.split()) > _MAX_NAME_LINE_WORDS:
        return []
    candidate = _NAME_SEPARATORS.split(line, maxsplit=1)[0].strip()
    if _is_name(candidate):
        return [candidate]
    surname, _, rest = line.partition(",")
    given = _NAME_SEPARATORS.split(rest, maxsplit=1)[0].strip()
    if _is_surname_first(surname, given):
        return [f"{surname}, {given}", f"{given} {surname}", f"{surname} {given}"]
    return []


def _without_title(line: str) -> str:
    line = _TITLE_BEFORE_NAME.sub("", line)
    after = _TITLE_AFTER_NAME.search(line)
    return line[: after.start()].rstrip(" |•·,:(-–—") if after else line


def _without_name(lines: list[str]) -> tuple[list[str], int]:
    for index, line in enumerate(lines):
        rest = _without_title(line)
        words = " ".join(re.findall(r"[^\W_]+", rest.lower()))
        # Only a line that is nothing but a title or page number is skipped, so this stops before the work history.
        if not words or _PAGE_NUMBER.fullmatch(words):
            continue
        names = _names_on_line(rest.strip())
        if not names:
            return lines, 0
        # It can come back later in a page footer or sign-off.
        pattern = re.compile("|".join(map(re.escape, names)), re.IGNORECASE)
        return lines[:index] + [pattern.sub("", other) for other in lines[index + 1 :]], 1
    return lines, 0


def _without_contact_details(lines: list[str]) -> list[str]:
    cleaned: list[str] = []
    for line in lines:
        stripped = _CONTACT.sub("", line)
        if stripped == line:
            cleaned.append(line)
        elif stripped.strip(" |•·,;:-–—\t"):
            cleaned.append(stripped.rstrip(" |•·,;:-–—\t"))
    return cleaned


# Zero-width and direction-changing characters are invisible to a reader but can split a trigger phrase so
# the patterns above miss it. Nothing in a resume needs them.
_INVISIBLE = re.compile("[\u00ad\u200b-\u200f\u202a-\u202e\u2060-\u2064\u2066-\u2069\ufeff]")


def sanitize_resume(text: str) -> SanitizedResume:
    lines = _without_contact_details(_INVISIBLE.sub("", text).splitlines())
    kept: list[str] = []
    personal = instruction = 0
    index = 0
    while index < len(lines):
        line = lines[index]
        following = lines[index + 1] if index + 1 < len(lines) else None

        if _matches(_INSTRUCTION, line, following):
            instruction += 1
        elif _matches(_PERSONAL, line, following):
            personal += 1
        else:
            kept.append(line)
            index += 1
            continue

        # The rest of a wrapped sentence must go too, or a fragment reads as a plain fact.
        index += 1
        for _ in range(_MAX_CONTINUATION_LINES):
            if index >= len(lines) or not lines[index].strip() or not _looks_wrapped(line):
                break
            line = lines[index]
            index += 1
    kept, names_removed = _without_name(kept)
    return SanitizedResume("\n".join(kept), personal + names_removed, instruction)
