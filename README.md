# 글뚝딱 백엔드

## 실행 방법
```bash
python -m venv venv
source venv/bin/activate        # Windows: venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env            # Windows: copy .env.example .env
uvicorn app.main:app --reload --port 8000
```

- API 문서(Swagger): http://localhost:8000/docs
- 지금은 `LLM_PROVIDER=mock`이라 API 키 없이 고정된 형식의 응답이 나갑니다.
- 실제 AI 연동 (무료): `.env`에서 `LLM_PROVIDER=gemini`, `LLM_API_KEY=Gemini키`로 바꾸면 됩니다. 키는 https://aistudio.google.com/apikey 에서 발급
- OpenAI를 쓸 경우: `LLM_PROVIDER=openai`, `LLM_API_KEY=OpenAI키`

## API
| 메서드 | 경로 | 설명 |
|---|---|---|
| GET | /api/v1/options | 선택지 목록 |
| POST | /api/v1/generate | 메일 생성 (어조 변경도 같은 API) |
| GET | /api/v1/health | 서버 상태 확인 |

선택지 코드값
- 수신 대상: professor, ta, manager, colleague
- 작성 목적: attendance, grade, report, schedule, decline, etc
- 어조: formal, friendly, concise

시연용 오류: 요청에 `"demo_error": true`(502), `"timeout"`(504), `"server"`(500)를 넣으면 해당 오류 응답이 나갑니다.

## 테스트
```bash
python -m pytest -q
```
