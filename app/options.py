"""선택지 코드값 (프론트랑 같은 값 써야 함)"""

RECIPIENTS = {
    "professor": "교수님",
    "ta": "조교",
    "manager": "상사",
    "colleague": "동료",
}

PURPOSES = {
    "attendance": "출석 문의",
    "grade": "성적 문의",
    "report": "업무 보고",
    "schedule": "일정 조율",
    "decline": "정중한 거절",
    "etc": "기타",
}

TONES = {
    "formal": "매우 정중함",
    "friendly": "부드럽고 친근함",
    "concise": "간결하고 명확함",
}

# AI에게 어조를 설명할 때 쓰는 문장
TONE_GUIDE = {
    "formal": "최대한 격식을 갖춘 정중한 존댓말(하십시오체 위주). 겸양 표현을 충분히 사용.",
    "friendly": "예의는 지키되 부드럽고 따뜻한 해요체 위주. 딱딱하지 않게.",
    "concise": "군더더기 없이 핵심만 짧고 명확하게. 존댓말은 유지하되 문장 수를 최소화.",
}

CONTENT_MAX_LEN = 1000


def as_list(d: dict) -> list[dict]:
    return [{"code": k, "label": v} for k, v in d.items()]
