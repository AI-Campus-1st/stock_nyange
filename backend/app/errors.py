'''오류 응답 형식: {"error": {"code": ..., "message": ...}} (tech_spec 8-3)'''

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse


class AppError(Exception):
    '''사용자에게 보여 줄 메시지와 내부 추적용 코드를 함께 가진 오류'''

    def __init__(self, status_code: int, code: str, message: str):
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message


def register_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(AppError)
    async def _handle(_: Request, exc: AppError) -> JSONResponse:
        return JSONResponse(status_code=exc.status_code, content={'error': {'code': exc.code, 'message': exc.message}})
