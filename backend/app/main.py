from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .api import ai_routes, audit_routes, auth_routes, configuration_routes, dashboard_routes, routers_routes, users_routes
from .config import print_safe_environment_debug

app = FastAPI(title="Router Automation Backend")

print_safe_environment_debug()

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth_routes.router, prefix="/api")
app.include_router(users_routes.router, prefix="/api")
app.include_router(routers_routes.router, prefix="/api")
app.include_router(audit_routes.router, prefix="/api")
app.include_router(dashboard_routes.router, prefix="/api")
app.include_router(configuration_routes.router, prefix="/api")
app.include_router(ai_routes.router, prefix="/api")


@app.get("/api/health")
def health():
    return {"status": "ok"}
