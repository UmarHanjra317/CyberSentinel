
# syntax=docker/dockerfile:1

FROM python:3.12

ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1
ENV PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

COPY requirements-docker.txt .

# Cache downloaded packages between Docker builds
RUN --mount=type=cache,target=/root/.cache/pip \
    python -m pip install \
    --retries 10 \
    --timeout 120 \
    --prefer-binary \
    -r requirements-docker.txt

COPY . .

EXPOSE 8000

CMD ["uvicorn", "api.main:app", "--host", "0.0.0.0", "--port", "8000"]
