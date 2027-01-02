FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1
ENV PIP_NO_CACHE_DIR=1
ENV HF_HOME=/root/.cache/huggingface

WORKDIR /app

# Các thư viện hệ thống cần thiết cho PyTorch
RUN apt-get update && apt-get install -y --no-install-recommends \
    ca-certificates \
    libgomp1 \
    && rm -rf /var/lib/apt/lists/*

# Sao chép danh sách thư viện
COPY requirements.txt .

# Cài PyTorch phiên bản CPU, tránh kéo các gói CUDA không cần thiết
RUN python -m pip install --upgrade pip && \
    python -m pip install --no-cache-dir \
        --index-url https://download.pytorch.org/whl/cpu \
        --extra-index-url https://pypi.org/simple \
        torch && \
    python -m pip install --no-cache-dir -r requirements.txt

# Sao chép mã nguồn ứng dụng
COPY api ./api
COPY core ./core
COPY frontend ./frontend

EXPOSE 8000

CMD ["uvicorn", "api.main:app", "--host", "0.0.0.0", "--port", "8000"]