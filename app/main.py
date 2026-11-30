"""글뚝딱 백엔드 서버"""
import logging
import os

from dotenv import load_dotenv

load_dotenv()  # llm.py보다 먼저 불러와야 함

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from . import llm
from .filters import (
    detect_profanity,
    extract_placeholders,
    guard_fabrication,
    mask_pii,
    remove_profanity,
)
from .options import CONTENT_MAX_LEN, PURPOSES, RECIPIENTS, TONES, as_list

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("geulttukttak")

app = FastAPI(title="글뚝딱 API", version="1.0.0", description="목적별 맞춤형 메일·메시지 자동 작성 API")

origins = [o.strip() for o in os.getenv("CORS_ORIGINS", "*").split(",") if o.strip()]
app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=origins != ["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


# 공통 오류 응답
class APIError(Exception):
    def __init__(self, status: int, code: str, message: str, field: str | None = None):
        self.status, self.code, self.message, self.field = status, code, message, field


def error_body(code: str, message: str, field: str | None = None) -> dict:
    err = {"code": code, "message": message}
    if field:
        err["field"] = field
    return {"success": False, "error": err}


@app.exception_handler(APIError)
async def _api_error(_: Request, e: APIError):
    return JSONResponse(status_code=e.status, content=error_body(e.code, e.message, e.field))


@app.exception_handler(RequestValidationError)
async def _validation_error(_: Request, e: RequestValidationError):
    return JSONResponse(status_code=400, content=error_body("INVALID_INPUT", "요청 형식이 올바르지 않습니다."))


@app.exception_handler(Exception)
async def _unknown_error(_: Request, e: Exception):
    log.exception("처리되지 않은 오류")
    return JSONResponse(
        status_code=500,
        content=error_body("INTERNAL_ERROR", "일시적인 서버 오류가 발생했습니다. 잠시 후 다시 시도해 주세요."),
    )


# 요청 형식
class GenerateRequest(BaseModel):
    recipient: str | None = None
    purpose: str | None = None
    tone: str | None = None
    content: str | None = None
    demo_error: bool | str | None = None  # 시연용 오류 (true/timeout/server)


FIELD_NAMES = {"recipient": "수신 대상", "purpose": "작성 목적", "tone": "희망 어조", "content": "핵심 용건"}
FIELD_CHOICES = {"recipient": RECIPIENTS, "purpose": PURPOSES, "tone": TONES}


def validate(req: GenerateRequest) -> None:
    for field, name in FIELD_NAMES.items():
        value = getattr(req, field)
        if value is None or not str(value).strip():
            josa = "을" if (ord(name[-1]) - 0xAC00) % 28 else "를"  # 받침 있으면 을
            verb = "입력해" if field == "content" else "선택해"
            prefix = "전달할 " if field == "content" else ""
            raise APIError(400, "EMPTY_FIELD", f"{prefix}{name}{josa} {verb} 주세요.", field)
    for field, choices in FIELD_CHOICES.items():
        if getattr(req, field) not in choices:
            raise APIError(400, "INVALID_INPUT", f"{FIELD_NAMES[field]} 값이 올바르지 않습니다.", field)
    if len(req.content) > CONTENT_MAX_LEN:
        raise APIError(400, "INVALID_INPUT", f"핵심 용건은 {CONTENT_MAX_LEN}자 이내로 입력해 주세요.", "content")


def raise_demo_error(flag) -> None:
    if flag in (None, False, ""):
        return
    kind = "ai" if flag is True else str(flag).lower()
    if kind == "timeout":
        raise APIError(504, "AI_TIMEOUT", "응답 시간이 초과되었습니다. 다시 시도해 주세요.")
    if kind == "server":
        raise APIError(500, "INTERNAL_ERROR", "일시적인 서버 오류가 발생했습니다. 잠시 후 다시 시도해 주세요.")
    raise APIError(502, "AI_SERVICE_ERROR", "AI 서비스에 연결할 수 없습니다. 잠시 후 다시 시도해 주세요.")


# 라우트
@app.get("/api/v1/health")
async def health():
    return {"success": True, "data": {"status": "ok", **llm.provider_info()}}


@app.get("/api/v1/options")
async def options():
    return {
        "success": True,
        "data": {
            "recipients": as_list(RECIPIENTS),
            "purposes": as_list(PURPOSES),
            "tones": as_list(TONES),
            "content_max_length": CONTENT_MAX_LEN,
        },
    }


@app.post("/api/v1/generate")
async def generate(req: GenerateRequest):
    validate(req)
    raise_demo_error(req.demo_error)

    # AI에 보내기 전에 비속어 빼고 개인정보 가리기
    profanity_words = detect_profanity(req.content)
    clean = remove_profanity(req.content)
    clean, mask_items = mask_pii(clean)
    if not clean.replace("[개인정보]", "").strip():
        raise APIError(400, "INVALID_INPUT", "전달할 용건을 조금 더 구체적으로 입력해 주세요.", "content")

    # AI 생성
    try:
        result = await llm.generate(req.recipient, req.purpose, req.tone, clean)
    except llm.NeedMoreInfo as e:
        raise APIError(400, "INVALID_INPUT", str(e), "content")
    except llm.AITimeoutError:
        raise APIError(504, "AI_TIMEOUT", "응답 시간이 초과되었습니다. 다시 시도해 주세요.")
    except llm.AIServiceError as e:
        log.warning("AI 호출 실패: %s", e)
        raise APIError(502, "AI_SERVICE_ERROR", "AI 서비스에 연결할 수 없습니다. 잠시 후 다시 시도해 주세요.")

    # 결과 다시 한번 검사
    fabricated: list[str] = []
    for key in ("title", "greeting", "main", "closing"):
        text = remove_profanity(result[key])
        text, _ = mask_pii(text)
        text, replaced = guard_fabrication(text, clean)
        fabricated += replaced
        result[key] = text
    if fabricated:
        log.info("입력에 없던 정보를 빈칸으로 교체: %s", fabricated)

    full_text = "\n".join(p for p in (result["greeting"], result["main"], result["closing"]) if p)

    return {
        "success": True,
        "data": {
            **result,
            "full_text": full_text,
            "placeholders": extract_placeholders(result["title"], full_text),
            "masking": {
                "applied": bool(mask_items),
                "count": sum(i["count"] for i in mask_items),
                "items": mask_items,
            },
            "profanity": {
                "detected": bool(profanity_words),
                "words": profanity_words,
                "message": "부적절한 표현이 감지되어 결과에서 뺐어요. 메모의 표현을 수정해 주세요." if profanity_words else None,
            },
        },
    }
