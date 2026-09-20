"""FastAPI 应用入口。FastAPI application entrypoint."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from app.api_schemas import ApprovalRequest, StartRunRequest
from app.service import MailWorkflowService
from app.settings import Settings


def _service(request: Request) -> MailWorkflowService:
    """从应用生命周期状态中取得共享工作流服务。"""

    return request.app.state.workflow_service


def create_app(db_path: str | Path | None = None) -> FastAPI:
    """创建可用于本地运行和测试的 FastAPI 应用。"""

    settings = Settings()

    @asynccontextmanager
    async def lifespan(application: FastAPI) -> AsyncIterator[None]:
        application.state.workflow_service = MailWorkflowService(
            db_path or settings.db_path
        )
        yield
        application.state.workflow_service.close()

    application = FastAPI(
        title="MemFlow Mail API",
        version="0.3.0",
        description="阶段1本地邮件智能体 API；只处理模拟邮件。",
        lifespan=lifespan,
    )
    application.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list(),
        allow_credentials=False,
        allow_methods=["GET", "POST"],
        allow_headers=["Content-Type"],
    )

    @application.get("/api/health", tags=["system"])
    def health() -> dict[str, str]:
        return {"status": "ok", "stage": "1", "provider": "mock"}

    @application.get("/api/messages", tags=["mail"])
    def list_messages(request: Request) -> list[dict[str, Any]]:
        return _service(request).list_messages()

    @application.post("/api/runs", status_code=201, tags=["workflow"])
    def start_run(payload: StartRunRequest, request: Request) -> dict[str, Any]:
        service = _service(request)
        try:
            result = service.start(payload.email_id, thread_id=payload.thread_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        return service.repository.get_run(result["thread_id"])

    @application.get("/api/runs", tags=["workflow"])
    def list_runs(request: Request) -> list[dict[str, Any]]:
        return _service(request).repository.list_runs()

    @application.get("/api/runs/{thread_id}", tags=["workflow"])
    def get_run(thread_id: str, request: Request) -> dict[str, Any]:
        try:
            return _service(request).repository.get_run(thread_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @application.get("/api/approvals", tags=["approval"])
    def list_approvals(request: Request) -> list[dict[str, Any]]:
        return _service(request).repository.list_pending_approvals()

    @application.post(
        "/api/approvals/{thread_id}/decision", tags=["approval"]
    )
    def decide_approval(
        thread_id: str,
        payload: ApprovalRequest,
        request: Request,
    ) -> dict[str, Any]:
        service = _service(request)
        try:
            service.resume(thread_id, payload.model_dump())
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        return service.repository.get_run(thread_id)

    @application.get("/api/memories", tags=["memory"])
    def list_memories(request: Request) -> list[dict[str, Any]]:
        return _service(request).repository.list_memories(account_id="account-mock")

    frontend_dist = Path(__file__).parents[1] / "frontend" / "dist"
    if frontend_dist.is_dir():
        # 生产构建后由 FastAPI 同源提供 React 静态文件。
        application.mount(
            "/", StaticFiles(directory=frontend_dist, html=True), name="frontend"
        )
    else:

        @application.get("/", include_in_schema=False)
        def root() -> dict[str, str]:
            return {
                "message": "MemFlow Mail API is running",
                "docs": "/docs",
                "frontend": "Run npm run dev in frontend/",
            }

    return application


app = create_app()

