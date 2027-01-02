from __future__ import annotations

import logging
from pathlib import Path
from collections.abc import Awaitable, Callable
from contextlib import asynccontextmanager

import psycopg2
from fastapi import FastAPI, Request, Response
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from api.routes_m1 import router as router_m1
from api.routes_m2 import router as router_m2
from api.routes_m3 import router as router_m3
from core import embed

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_: FastAPI):
    # Nạp sẵn model embedding 1 lần lúc khởi động để request đầu tiên phản hồi nhanh
    logger.info("Đang nạp sẵn mô hình embedding: %s", embed.MODEL_NAME)
    embed.embed_one("khởi động hệ thống")
    yield


app = FastAPI(
    title="Smart Question Bank AI API",
    description=(
        "REST API cho Module 1 (Quản lý & Kiểm tra trùng STS), "
        "Module 2 (Tìm kiếm liên quan STR) và Module 3 (Sinh đề thi tự động)."
    ),
    version="1.0.0",
    lifespan=lifespan,
)

def _phan_hoi_loi_ket_noi_db(exc: Exception) -> JSONResponse:
    logger.error("Lỗi kết nối PostgreSQL: %s", exc)
    return JSONResponse(
        status_code=503,
        content={
            "detail": "Không thể kết nối cơ sở dữ liệu PostgreSQL. Hãy kiểm tra Docker / dịch vụ DB."
        },
    )


@app.middleware("http")
async def bat_loi_he_thong_trong_cors(
    request: Request,
    call_next: Callable[[Request], Awaitable[Response]],
) -> Response:
    # Đăng ký trước CORSMiddleware để CORSMiddleware bọc ngoài cùng,
    # đảm bảo phản hồi lỗi 500/503 vẫn giữ header CORS thay vì trình duyệt báo "Failed to fetch".
    try:
        return await call_next(request)
    except (psycopg2.OperationalError, psycopg2.InterfaceError) as exc:
        return _phan_hoi_loi_ket_noi_db(exc)
    except Exception:
        logger.exception(
            "Lỗi hệ thống không lường trước tại %s %s",
            request.method,
            request.url.path,
        )
        return JSONResponse(
            status_code=500,
            content={
                "detail": "Lỗi hệ thống nội bộ. Vui lòng thử lại hoặc kiểm tra log máy chủ."
            },
        )


# Mở CORS để Frontend (mở trực tiếp file HTML hoặc qua localhost) gọi được API.
# Đặt sau middleware bắt lỗi để CORSMiddleware luôn là lớp ngoài cùng.
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["Content-Disposition"],
)


@app.exception_handler(psycopg2.OperationalError)
@app.exception_handler(psycopg2.InterfaceError)
async def xu_ly_loi_ket_noi_db(_: Request, exc: Exception) -> JSONResponse:
    return _phan_hoi_loi_ket_noi_db(exc)


@app.get("/api/health", tags=["Hệ thống"])
def health_check():
    """Kiểm tra trạng thái máy chủ API và mô hình embedding."""
    return {"status": "ok", "model": embed.MODEL_NAME}


app.include_router(router_m1)
app.include_router(router_m2)
app.include_router(router_m3)


# Phục vụ giao diện Web trực tiếp bằng FastAPI
FRONTEND_DIR = Path(__file__).resolve().parent.parent / "frontend"

app.mount(
    "/",
    StaticFiles(directory=str(FRONTEND_DIR), html=True),
    name="frontend",
)