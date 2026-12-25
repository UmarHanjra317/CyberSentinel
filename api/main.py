
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from datetime import datetime, timezone
import time

from prometheus_client import Counter, Histogram, make_asgi_app

from api.routes import router

app = FastAPI(
    title="CyberSentinel API",
    description=(
        "Real-Time Cybersecurity Threat Intelligence "
        "and Distributed Processing Platform"
    ),
    version="1.0.0"
)

# Allow the Streamlit dashboard to communicate with the API.
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"]
)

app.include_router(router)

# Prometheus API metrics
API_REQUESTS = Counter(
    "cybersentinel_api_requests_total",
    "Total API HTTP requests",
    ["method", "endpoint", "status"]
)

API_REQUEST_DURATION = Histogram(
    "cybersentinel_api_request_duration_seconds",
    "API HTTP request duration in seconds",
    ["method", "endpoint"]
)

@app.middleware("http")
async def collect_api_metrics(request, call_next):
    if request.url.path == "/metrics":
        return await call_next(request)

    start_time = time.perf_counter()

    response = await call_next(request)

    duration = time.perf_counter() - start_time

    route = request.scope.get("route")
    endpoint = getattr(route, "path", request.url.path)

    API_REQUESTS.labels(
        method=request.method,
        endpoint=endpoint,
        status=str(response.status_code)
    ).inc()

    API_REQUEST_DURATION.labels(
        method=request.method,
        endpoint=endpoint
    ).observe(duration)

    return response

# Prometheus scrape endpoint
app.mount("/metrics", make_asgi_app())


@app.get("/")
def root():
    return {
        "project": "CyberSentinel",
        "message": "CyberSentinel API is running!",
        "version": "1.0.0",
        "documentation": "/docs"
    }


@app.get("/health")
def health():
    return {
        "status": "healthy",
        "service": "CyberSentinel API",
        "timestamp": datetime.now(timezone.utc).isoformat()
    }
