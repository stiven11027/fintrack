from contextlib import asynccontextmanager
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from .cache import allow_request
from .db import Base, engine
from .routers import accounts, ai, auth, calendar, dashboard, debts, imports, notifications, planning, receipts, reports, sync, transactions, users

@asynccontextmanager
async def lifespan(_: FastAPI):
    Base.metadata.create_all(bind=engine)
    yield

app = FastAPI(title="FinTrack API", version="0.1.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://127.0.0.1:8080", "http://localhost:8080"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.middleware("http")
async def request_rate_limit(request: Request, call_next):
    if request.url.path in {"/health", "/docs", "/openapi.json", "/redoc"}:
        return await call_next(request)
    client = request.client.host if request.client else "unknown"
    limit = 10 if request.url.path.endswith("/auth/login") else 300
    if not allow_request(f"fintrack:rate:{client}:{request.url.path.split('/')[3] if len(request.url.path.split('/')) > 3 else 'root'}", limit):
        return JSONResponse(status_code=429, content={"detail": "Demasiadas solicitudes; intenta de nuevo más tarde."})
    return await call_next(request)
app.include_router(auth.router, prefix="/api/v1")
app.include_router(users.router, prefix="/api/v1")
app.include_router(accounts.router, prefix="/api/v1")
app.include_router(dashboard.router, prefix="/api/v1")
app.include_router(transactions.router, prefix="/api/v1")
app.include_router(planning.router, prefix="/api/v1")
app.include_router(debts.router, prefix="/api/v1")
app.include_router(calendar.router, prefix="/api/v1")
app.include_router(reports.router, prefix="/api/v1")
app.include_router(ai.router, prefix="/api/v1")
app.include_router(imports.router, prefix="/api/v1")
app.include_router(receipts.router, prefix="/api/v1")
app.include_router(notifications.router, prefix="/api/v1")
app.include_router(sync.router, prefix="/api/v1")

@app.get("/health", tags=["system"])
def health() -> dict[str, str]:
    return {"status": "ok", "service": "fintrack-api"}
