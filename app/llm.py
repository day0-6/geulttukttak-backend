"""AI API 연결 (LLM_PROVIDER=mock 이면 키 없이 목업 응답)"""
import json
import os
import re

import httpx

from .prompt import SYSTEM_PROMPT, build_user_prompt


class AIServiceError(Exception):
    """AI API 호출 실패 (502)"""


class AITimeoutError(Exception):
    """AI API 응답 시간 초과 (504)"""


class NeedMoreInfo(Exception):
    """메모만으로는 글을 쓸 수 없을 때 (400, 보완 안내)"""


PROVIDER = os.getenv("LLM_PROVIDER", "mock").lower()
API_KEY = os.getenv("LLM_API_KEY", "")
TIMEOUT = float(os.getenv("LLM_TIMEOUT", "30"))

# openai: 유료 / gemini: 무료 등급 사용 가능 (둘 다 같은 형식으로 호출)
URLS = {
    "openai": "https://api.openai.com/v1/chat/completions",
    "gemini": "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions",
}
DEFAULT_MODELS = {"openai": "gpt-4o-mini", "gemini": "gemini-flash-lite-latest"}  # lite가 응답이 빠름
MODEL = os.getenv("LLM_MODEL") or DEFAULT_MODELS.get(PROVIDER, "")


def provider_info() -> dict:
    return {"provider": PROVIDER, "model": MODEL if PROVIDER != "mock" else None}


async def generate(recipient: str, purpose: str, tone: str, content: str) -> dict:
    """title, greeting, main, closing 반환"""
    if PROVIDER == "mock":
        return _mock(recipient, purpose, tone, content)
    if not API_KEY:
        raise AIServiceError("LLM_API_KEY가 설정되지 않았습니다.")

    user_prompt = build_user_prompt(recipient, purpose, tone, content)
    try:
        async with httpx.AsyncClient(timeout=TIMEOUT) as client:
            if PROVIDER not in URLS:
                raise AIServiceError(f"알 수 없는 LLM_PROVIDER: {PROVIDER}")
            raw = await _call(client, user_prompt)
    except httpx.TimeoutException as e:
        raise AITimeoutError() from e
    except httpx.HTTPStatusError as e:
        raise AIServiceError(f"AI API 오류 {e.response.status_code}: {e.response.text[:300]}") from e
    except httpx.HTTPError as e:
        raise AIServiceError(f"AI API 연결 실패: {e}") from e

    return _parse(raw)


# AI 호출
async def _call(client: httpx.AsyncClient, user_prompt: str) -> str:
    body = {
        "model": MODEL,
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": user_prompt},
        ],
    }
    if PROVIDER == "openai":
        body["temperature"] = 0.7
        body["response_format"] = {"type": "json_object"}
    else:
        body["reasoning_effort"] = "low"  # 생각 시간 줄여서 시간 초과 방지
    r = await client.post(URLS[PROVIDER], headers={"Authorization": f"Bearer {API_KEY}"}, json=body)
    r.raise_for_status()
    return r.json()["choices"][0]["message"]["content"]


def _parse(raw: str) -> dict:
    """AI 응답에서 JSON만 꺼냄"""
    m = re.search(r"\{.*\}", raw, re.DOTALL)
    if not m:
        raise AIServiceError("AI 응답 형식이 올바르지 않습니다.")
    try:
        data = json.loads(m.group(0))
    except json.JSONDecodeError as e:
        raise AIServiceError("AI 응답 JSON 파싱 실패") from e
    if isinstance(data.get("need_more_info"), str) and data["need_more_info"].strip():
        raise NeedMoreInfo(data["need_more_info"].strip())
    keys = ("title", "greeting", "main", "closing")
    if not all(isinstance(data.get(k), str) for k in keys):
        raise AIServiceError("AI 응답에 필요한 항목이 없습니다.")
    return {k: data[k].strip() for k in keys}


# 목업 (API 키 없이 프론트 연동할 때 사용)
_HONORIFIC = {"professor": "교수님", "ta": "조교님", "manager": "[직함]님", "colleague": "[이름]님"}
_SELF_INTRO = {
    "professor": "[과목명] 수업을 수강 중인 [학과] [학번] [이름]입니다.",
    "ta": "[과목명] 수업을 수강 중인 [학과] [학번] [이름]입니다.",
    "manager": "[부서명] [이름]입니다.",
    "colleague": "[부서명] [이름]입니다.",
}
_REQUEST = {
    "attendance": "출석 인정 관련하여 문의드리고자",
    "grade": "성적 관련하여 문의드리고자",
    "report": "업무 진행 상황을 보고드리고자",
    "schedule": "일정 조율을 부탁드리고자",
    "decline": "요청해 주신 건에 대해 말씀드리고자",
    "etc": "문의드릴 사항이 있어",
}
_TITLE = {
    "attendance": "출석 인정 관련 문의드립니다 ([이름])",
    "grade": "성적 관련 문의드립니다 ([이름])",
    "report": "업무 진행 상황 보고드립니다",
    "schedule": "일정 조율 요청드립니다",
    "decline": "요청 건 관련 회신드립니다",
    "etc": "문의드립니다 ([이름])",
}


def _mock(recipient: str, purpose: str, tone: str, content: str) -> dict:
    h = _HONORIFIC[recipient]
    memo = " ".join(content.split())
    why = _REQUEST[purpose]

    if tone == "formal":
        greeting = f"안녕하십니까, {h}. {_SELF_INTRO[recipient]}"
        main = (
            f"다름이 아니오라 {why} 연락드립니다.\n\n"
            f"{memo}\n\n"
            "위 내용과 관련하여 검토해 주실 수 있을지 여쭙고자 합니다. "
            "필요한 서류나 절차가 있다면 말씀해 주시면 즉시 준비하겠습니다."
        )
        closing = "바쁘신 와중에 귀한 시간 내어 읽어 주셔서 진심으로 감사드립니다.\n[이름] 올림"
    elif tone == "friendly":
        greeting = f"안녕하세요, {h}! {_SELF_INTRO[recipient]}"
        main = (
            f"{why} 연락드렸어요.\n\n"
            f"{memo}\n\n"
            "혹시 가능하실지 확인해 주시면 정말 감사하겠습니다. 필요한 게 있으면 편하게 말씀해 주세요!"
        )
        closing = "읽어 주셔서 감사합니다. 좋은 하루 보내세요!\n[이름] 드림"
    else:  # concise
        greeting = f"{h}, {_SELF_INTRO[recipient]}"
        main = f"{why} 연락드립니다.\n\n{memo}\n\n확인 부탁드립니다."
        closing = "감사합니다.\n[이름] 드림"

    title = _TITLE[purpose]
    return {"title": title, "greeting": greeting, "main": main, "closing": closing}
