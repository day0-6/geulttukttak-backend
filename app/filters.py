"""개인정보 마스킹, 비속어 감지, 없는 정보 지어내기 방지"""
import re

MASK = "[개인정보]"

# 개인정보 마스킹 (구체적인 패턴부터 검사해야 함)
PII_PATTERNS: list[tuple[str, re.Pattern]] = [
    # 주민등록번호 / 외국인등록번호: 900101-1234567, 9001011234567
    ("RRN", re.compile(r"(?<!\d)\d{2}(?:0[1-9]|1[0-2])(?:0[1-9]|[12]\d|3[01])\s?-?\s?[1-8]\d{6}(?!\d)")),
    # 카드번호: 1234-5678-9012-3456
    ("CARD", re.compile(r"(?<!\d)\d{4}[-\s]\d{4}[-\s]\d{4}[-\s]\d{4}(?!\d)")),
    # 휴대전화 / 일반전화: 010-1234-5678, 01012345678, 02-123-4567
    ("PHONE", re.compile(r"(?<!\d)(?:01[016789]|0[2-6][1-5]?)[-\s.]?\d{3,4}[-\s.]?\d{4}(?!\d)")),
    # 계좌번호: 하이픈으로 구분된 숫자 3~4덩어리 (예: 110-123-456789, 1002-123-456789)
    ("ACCOUNT", re.compile(r"(?<!\d)\d{2,6}-\d{2,6}-\d{2,7}(?:-\d{1,3})?(?!\d)")),
    # '계좌' 라는 말 뒤에 붙은 10~14자리 숫자
    ("ACCOUNT", re.compile(r"(?<=계좌)(?:번호)?\s*[:：]?\s*\d{10,14}(?!\d)")),
    # 이메일
    ("EMAIL", re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")),
]

PII_LABELS = {
    "RRN": "주민등록번호",
    "CARD": "카드번호",
    "PHONE": "전화번호",
    "ACCOUNT": "계좌번호",
    "EMAIL": "이메일",
}


def mask_pii(text: str) -> tuple[str, list[dict]]:
    """민감 정보를 [개인정보]로 바꾸고, 종류별 개수를 돌려준다."""
    counts: dict[str, int] = {}
    for kind, pat in PII_PATTERNS:
        text, n = pat.subn(MASK, text)
        if n:
            counts[kind] = counts.get(kind, 0) + n
    items = [{"type": k, "label": PII_LABELS[k], "count": v} for k, v in counts.items()]
    return text, items


# 비속어 감지 (씨.발 처럼 중간에 뭐 끼워도 잡히게)
PROFANITY_WORDS = [
    "씨발", "시발", "씨빨", "시빨", "씨바", "시바", "ㅅㅂ", "ㅆㅂ", "ㅅ1ㅂ",
    "개새끼", "개새", "개색", "새끼야", "ㅅㄲ",
    "병신", "븅신", "ㅂㅅ",
    "지랄", "ㅈㄹ",
    "좆", "존나", "졸라", "ㅈㄴ",
    "미친놈", "미친년", "미친새", "또라이", "꺼져", "닥쳐", "엿먹",
    "썅", "염병", "니미", "느금",
    "fuck", "shit", "bitch",
]

# 비속어 패턴에 걸리지만 정상 단어인 것
PROFANITY_ALLOW = ["시발점", "시바견", "시바이누", "시바 견", "졸라맨", "수박씨발라"]

_SEP = r"[\s\W\d_]{0,2}"


def _build(word: str) -> re.Pattern:
    return re.compile(_SEP.join(re.escape(c) for c in word), re.IGNORECASE)


_PROFANITY_PATTERNS = [(w, _build(w)) for w in PROFANITY_WORDS]


def _strip_allowed(text: str) -> str:
    for w in PROFANITY_ALLOW:
        text = text.replace(w, " " * len(w))
    return text


def detect_profanity(text: str) -> list[str]:
    """감지된 비속어 원문 목록(중복 제거)."""
    checked = _strip_allowed(text)
    found: list[str] = []
    for _, pat in _PROFANITY_PATTERNS:
        for m in pat.finditer(checked):
            token = m.group(0).strip()
            if token and token not in found:
                found.append(token)
    return found


def remove_profanity(text: str) -> str:
    """비속어를 지운다(AI에 전달하기 전 / 결과에 섞였을 때)."""
    protected = {}
    for i, w in enumerate(PROFANITY_ALLOW):
        key = f"\u0000{i}\u0000"
        if w in text:
            protected[key] = w
            text = text.replace(w, key)
    for _, pat in _PROFANITY_PATTERNS:
        text = pat.sub("", text)
    for key, w in protected.items():
        text = text.replace(key, w)
    return re.sub(r"[ \t]{2,}", " ", text).strip()


# AI가 입력에 없는 날짜/학번 만들면 빈칸으로 되돌림
_FABRICATION_RULES: list[tuple[re.Pattern, str]] = [
    # 학번: 8~10자리 숫자 (예: 20231234)
    (re.compile(r"(?<![\d\[])(?:19|20)\d{6,8}(?!\d)"), "[학번]"),
    # 날짜: 2026년 11월 27일, 11월 27일, 2026.11.27, 11/27
    (re.compile(r"(?:\d{4}\s*년\s*)?\d{1,2}\s*월\s*\d{1,2}\s*일"), "[날짜]"),
    (re.compile(r"(?<!\d)\d{4}[./-]\d{1,2}[./-]\d{1,2}(?!\d)"), "[날짜]"),
    (re.compile(r"(?<![\d/])\d{1,2}/\d{1,2}(?![\d/])"), "[날짜]"),
    # 시각: 오후 3시, 15시 30분, 15:30
    (re.compile(r"(?:오전|오후)?\s*\d{1,2}\s*시(?:\s*\d{1,2}\s*분)?"), "[시간]"),
    (re.compile(r"(?<!\d)\d{1,2}:\d{2}(?!\d)"), "[시간]"),
    # 전화번호가 새로 생긴 경우
    (re.compile(r"01[016789]-?\d{3,4}-?\d{4}"), "[연락처]"),
]


def _norm(s: str) -> str:
    return re.sub(r"\s+", "", s)


def guard_fabrication(output: str, source: str) -> tuple[str, list[str]]:
    """결과에 있는 날짜·학번·시간 중 사용자 입력(source)에 없던 것을 자리표시로 바꾼다."""
    src = _norm(source)
    replaced: list[str] = []

    def repl_factory(placeholder: str):
        def repl(m: re.Match) -> str:
            token = m.group(0)
            if _norm(token) in src:
                return token  # 사용자가 직접 쓴 정보는 유지
            replaced.append(token.strip())
            lead = token[: len(token) - len(token.lstrip())]
            return lead + placeholder
        return repl

    for pat, ph in _FABRICATION_RULES:
        output = pat.sub(repl_factory(ph), output)
    return output, replaced


# [학번] 같은 빈칸 목록 뽑기
_PLACEHOLDER = re.compile(r"\[[^\[\]\n]{1,15}\]")


def extract_placeholders(*texts: str) -> list[str]:
    seen: list[str] = []
    for t in texts:
        for m in _PLACEHOLDER.findall(t or ""):
            if m != MASK and m not in seen:
                seen.append(m)
    return seen
