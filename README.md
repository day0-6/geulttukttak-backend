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

## 링크로 배포하기 (Render, 무료)
`render.yaml`에 백엔드와 프론트엔드 배포 설정이 같이 들어 있습니다.

1. https://dashboard.render.com 에 깃허브로 가입
2. **New → Blueprint** → 이 저장소(`geulttukttak-backend`) 선택
3. `LLM_API_KEY` 칸에 Gemini API 키 입력 → **Apply**
4. 배포가 끝나면 `geulttukttak-web` 서비스의 주소(`https://….onrender.com`)가 공유용 링크입니다

무료 서버는 15분 동안 접속이 없으면 잠들어서, 그 뒤 첫 요청은 1분 정도 걸릴 수 있습니다. 시연 직전에 한 번 열어 두세요.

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
