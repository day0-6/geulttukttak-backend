"""실행: python -m pytest -q   (LLM_PROVIDER=mock 상태에서)"""
import os

os.environ["LLM_PROVIDER"] = "mock"

from fastapi.testclient import TestClient  # noqa: E402

from app.filters import detect_profanity, guard_fabrication, mask_pii  # noqa: E402
from app.main import app  # noqa: E402

client = TestClient(app)
BASE = {"recipient": "professor", "purpose": "attendance", "tone": "formal",
        "content": "지난주 목요일 병원 진료 때문에 결석, 진단서 있음, 출석 인정 가능한지"}


def post(**over):
    return client.post("/api/v1/generate", json={**BASE, **over})


def test_options():
    d = client.get("/api/v1/options").json()["data"]
    assert [t["code"] for t in d["tones"]] == ["formal", "friendly", "concise"]


def test_generate_ok():
    r = post()
    assert r.status_code == 200
    d = r.json()["data"]
    for k in ("title", "greeting", "main", "closing", "full_text"):
        assert d[k]
    assert "[학번]" in d["placeholders"]
    assert d["masking"]["applied"] is False and d["profanity"]["detected"] is False


def test_tone_change_same_input():
    texts = {t: post(tone=t).json()["data"]["full_text"] for t in ("formal", "friendly", "concise")}
    assert len(set(texts.values())) == 3


def test_empty_field():
    r = post(content="   ")
    assert r.status_code == 400
    assert r.json()["error"] == {"code": "EMPTY_FIELD", "field": "content", "message": "전달할 핵심 용건을 입력해 주세요."}
    r = client.post("/api/v1/generate", json={"purpose": "grade", "tone": "formal", "content": "x"})
    assert r.json()["error"]["field"] == "recipient"


def test_invalid_code_and_length():
    assert post(tone="angry").json()["error"]["code"] == "INVALID_INPUT"
    assert post(content="가" * 1001).json()["error"]["code"] == "INVALID_INPUT"


def test_bad_json():
    r = client.post("/api/v1/generate", content="not json", headers={"Content-Type": "application/json"})
    assert r.status_code == 400 and r.json()["error"]["code"] == "INVALID_INPUT"


def test_masking():
    r = post(content="성적 이의신청합니다. 주민번호 990101-1234567, 연락처 010-1234-5678, 환불계좌 110-123-456789")
    d = r.json()["data"]
    assert d["masking"]["applied"] and d["masking"]["count"] == 3
    assert "1234567" not in d["full_text"] and "5678" not in d["full_text"]
    assert "[개인정보]" in d["full_text"]


def test_profanity():
    d = post(content="씨.발 과제 점수가 왜 이렇게 낮은지 궁금함").json()["data"]
    assert d["profanity"]["detected"]
    assert "발" not in d["full_text"].split("과제")[0][-5:]
    assert not detect_profanity("이번 연구의 시발점은 시바견 관찰이었습니다")


def test_demo_errors():
    assert post(demo_error=True).status_code == 502
    assert post(demo_error="timeout").json()["error"]["code"] == "AI_TIMEOUT"
    assert post(demo_error="server").status_code == 500


def test_fabrication_guard():
    src = "11월 20일 결석했음"
    out, rep = guard_fabrication("11월 20일과 11월 21일 오후 3시에 학번 20231234로", src)
    assert "11월 20일" in out and "[날짜]" in out and "[시간]" in out and "[학번]" in out
    assert len(rep) == 3


def test_mask_unit():
    t, items = mask_pii("메일 abc@school.ac.kr 카드 1234-5678-9012-3456")
    assert t.count("[개인정보]") == 2 and {i["type"] for i in items} == {"EMAIL", "CARD"}


def test_need_more_info():
    import pytest
    from app import llm
    with pytest.raises(llm.NeedMoreInfo) as e:
        llm._parse('{"need_more_info": "어떤 일정을 조율하려는지 메모에 적어 주세요."}')
    assert "일정" in str(e.value)
