from fastapi import Request
from fastapi.responses import JSONResponse


async def http_error(request: Request, exc: Exception) -> JSONResponse:
    status = getattr(exc, "status_code", 500)
    detail = getattr(exc, "detail", "Internal server error")
    return JSONResponse(status_code=status, content={"error": {"code": status, "message": detail, "path": str(request.url.path)}})
