'''오류 응답 형식: {"error": {"code": ..., "message": ...}} (tech_spec 8-3)

- AppError: 서비스가 직접 낸 오류 (code·message를 그대로 응답)
- 요청 형식 검사(Pydantic) 실패: 422 VALIDATION_ERROR + 잘못된 필드 이름 목록(fields)
  - FastAPI 기본 형식({"detail": [...]})은 입력 값을 그대로 돌려주고 화면이 읽지 못하므로 바꿈. 입력 값은 응답하지 않음
- 본문 해석 실패: 400 INVALID_BODY
  - JSON 문법 오류(FastAPI는 검사 오류 json_invalid로 냄)와 문자 인코딩 오류(FastAPI는 400으로 냄) 모두
- 그 밖의 HTTP 오류(없는 경로 404, 허용하지 않는 메서드 405 등)는 FastAPI 기본 형식 유지
  - 화면(api.js)의 개발용 "준비 중" 판별이 error 필드가 없는 404·405를 씀
'''

from fastapi import FastAPI, Request
from fastapi.exception_handlers import http_exception_handler
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException


class AppError(Exception):
    '''사용자에게 보여 줄 메시지와 내부 추적용 코드를 함께 가진 오류'''

    def __init__(self, status_code: int, code: str, message: str):
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message


def error_body(code: str, message: str, **extra) -> dict:
    return {'error': {'code': code, 'message': message, **extra}}


def invalid_fields(exc: RequestValidationError) -> list[str]:
    '''검사 오류 위치(loc)에서 필드 이름만 순서대로 (중복 제외)

    - loc 예: ('body', 'question'), ('query', 'limit'), ('body', 'items', 0, 'name') → question, limit, items.0.name
    '''
    fields = []
    for err in exc.errors():
        loc = [str(p) for p in err.get('loc', ()) if p not in ('body', 'query', 'path', 'header', 'cookie')]
        name = '.'.join(loc)
        if name and name not in fields:
            fields.append(name)
    return fields


def invalid_body() -> JSONResponse:
    return JSONResponse(status_code=400, content=error_body('INVALID_BODY', '요청 형식이 올바르지 않아요'))


def register_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(AppError)
    async def _handle(_: Request, exc: AppError) -> JSONResponse:
        return JSONResponse(status_code=exc.status_code, content=error_body(exc.code, exc.message))

    @app.exception_handler(RequestValidationError)
    async def _handle_validation(_: Request, exc: RequestValidationError) -> JSONResponse:
        if any(err.get('type') == 'json_invalid' for err in exc.errors()):
            return invalid_body()
        return JSONResponse(status_code=422, content=error_body('VALIDATION_ERROR', '입력 값을 확인해 주세요',
                                                                fields=invalid_fields(exc)))

    @app.exception_handler(StarletteHTTPException)
    async def _handle_http(request: Request, exc: StarletteHTTPException) -> JSONResponse:
        if exc.status_code == 400:
            return invalid_body()
        return await http_exception_handler(request, exc)
