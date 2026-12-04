from __future__ import annotations
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from api.routes_m1 import router as router_m1
from application import embed


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Nạp sẵn model embedding 1 lần lúc khởi động để request đầu tiên không bị trễ
    embed.embed_one("khởi động hệ thống")
    yield


app = FastAPI(
    title="UNETI Question Bank AI API",
    version="0.1.0",
    lifespan=lifespan,
)

# Mở CORS cho Frontend cục bộ kết nối
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/api/health", tags=["Hệ thống"])
def health_check():
    """Frontend gọi endpoint này để đổi trạng thái từ 'API chưa kết nối' sang 'Đã kết nối'."""
    return {"status": "ok", "model": embed.MODEL_NAME}


app.include_router(router_m1)