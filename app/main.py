"""FastAPI 应用入口。FastAPI application entrypoint."""

from __future__ import annotations

import json
from collections.abc import AsyncIterator, Iterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, Query, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from fastapi.staticfiles import StaticFiles

from app.api_models import (
    AgentRunPageResponse,
    AgentRunResponse,
    ApprovalTaskResponse,
    CalendarApprovalResponse,
    CalendarDecisionResultResponse,
    CalendarEventResponse,
    CalendarFreeSlotResponse,
    HealthResponse,
    MailAccountStatusResponse,
    MailConnectionTestResponse,
    MailSyncResultResponse,
    MemoryPageResponse,
    MemoryRecordResponse,
    MessagePageResponse,
    StartRunResponse,
    SummaryResponse,
)
from app.api_schemas import (
    ApprovalRequest,
    CalendarDecisionRequest,
    CalendarProposalRequest,
    MailAccountActivateRequest,
    MailAccountBindRequest,
    MemoryCreateRequest,
    MemoryUpdateRequest,
    StartRunRequest,
)
from app.chinese_datetime import local_timezone
from app.deepseek_model import DeepSeekModel, ModelProviderError
from app.mock_model import MockModel
from app.providers import CalendarProviderError, MailProviderError
from app.security import redact_sensitive
from app.service import MailWorkflowService, RunConflictError
from app.settings import Settings
from app.telemetry import configure_tracing


def _service(request: Request) -> MailWorkflowService:
    """从应用生命周期状态中取得共享工作流服务。"""

    return request.app.state.workflow_service


def _configured_model(settings: Settings) -> MockModel:
    """根据本机配置选择 Mock 或 DeepSeek，不向前端暴露 API Key。"""

    provider = settings.model_provider.strip().lower()
    if provider == "mock":
        return MockModel()
    if provider != "deepseek":
        raise ValueError("MEMFLOW_MODEL_PROVIDER 只支持 mock 或 deepseek")
    if settings.deepseek_api_key is None:
        raise ValueError("启用 DeepSeek 时必须设置 MEMFLOW_DEEPSEEK_API_KEY")
    return DeepSeekModel(
        api_key=settings.deepseek_api_key.get_secret_value(),
        model=settings.deepseek_model,
        base_url=settings.deepseek_base_url,
        timeout_seconds=settings.deepseek_timeout_seconds,
    )


def create_app(
    db_path: str | Path | None = None,
    *,
    model: MockModel | None = None,
) -> FastAPI:
    """创建可用于本地运行和测试的 FastAPI 应用。"""

    settings = Settings()

    @asynccontextmanager
    async def lifespan(application: FastAPI) -> AsyncIterator[None]:
        # 追踪默认关闭；关闭时不初始 exporter、不开网络连接
        configure_tracing(
            enabled=settings.otel_enabled,
            endpoint=settings.otel_endpoint,
            service_name=settings.otel_service_name,
            sample_ratio=settings.otel_sample_ratio,
        )
        application.state.workflow_service = MailWorkflowService(
            db_path or settings.db_path,
            credential_key_path=(
                Path(db_path).with_name("credential.key")
                if db_path is not None
                else settings.credential_key_path
            ),
            model=model or _configured_model(settings),
            memory_min_score=settings.memory_min_score,
        )
        yield
        application.state.workflow_service.close()

    application = FastAPI(
        title="MemFlow Mail API",
        version="0.6.0",
        description="阶段4本地邮件智能体 API；支持日程建议、HITL 日历操作和产品前端。",
        lifespan=lifespan,
    )
    application.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list(),
        allow_credentials=False,
        # PATCH 与 DELETE 也在使用（记忆修改/删除、邮箱解绑），
        # 只放行 GET/POST 会让直接跨域调用在预检阶段失败。
        allow_methods=settings.cors_method_list(),
        allow_headers=["Content-Type"],
    )

    @application.get(
        "/api/health",
        tags=["system"],
        response_model=HealthResponse,
        response_model_exclude_unset=True,
    )
    def health(request: Request) -> dict[str, str]:
        account = _service(request).account_status()
        service = _service(request)
        return {
            "status": "ok",
            "stage": "4",
            "provider": str(account["provider"]),
            "model": getattr(service.model, "provider_name", "mock"),
            "timezone": local_timezone().key,
        }

    @application.get(
        "/api/summary",
        tags=["system"],
        response_model=SummaryResponse,
        response_model_exclude_unset=True,
    )
    def get_summary(request: Request) -> dict[str, int]:
        return _service(request).summary()

    @application.get(
        "/api/mail/account",
        tags=["mail"],
        response_model=MailAccountStatusResponse,
        response_model_exclude_unset=True,
    )
    def get_mail_account(request: Request) -> dict[str, Any]:
        return _service(request).account_status()

    @application.post(
        "/api/mail/account",
        status_code=201,
        tags=["mail"],
        response_model=MailAccountStatusResponse,
        response_model_exclude_unset=True,
    )
    def bind_mail_account(payload: MailAccountBindRequest, request: Request) -> dict[str, Any]:
        try:
            return _service(request).bind_email_account(payload.provider, payload.email_address, payload.authorization_code.get_secret_value())
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        except MailProviderError as exc:
            raise HTTPException(status_code=502, detail=redact_sensitive(str(exc))) from exc

    @application.post(
        "/api/mail/account/activate",
        tags=["mail"],
        response_model=MailAccountStatusResponse,
        response_model_exclude_unset=True,
    )
    def activate_mail_account(payload: MailAccountActivateRequest, request: Request) -> dict[str, Any]:
        try:
            return _service(request).activate_saved_mail_account(payload.account_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @application.delete("/api/mail/account", status_code=204, tags=["mail"])
    def unbind_mail_account(request: Request) -> Response:
        _service(request).unbind_mail_account()
        return Response(status_code=204)

    @application.post(
        "/api/mail/account/test",
        tags=["mail"],
        response_model=MailConnectionTestResponse,
        response_model_exclude_unset=True,
    )
    def test_mail_account(request: Request) -> dict[str, Any]:
        try:
            return _service(request).test_mail_connection()
        except ValueError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        except MailProviderError as exc:
            raise HTTPException(status_code=502, detail=redact_sensitive(str(exc))) from exc

    @application.post(
        "/api/mail/sync",
        tags=["mail"],
        response_model=MailSyncResultResponse,
        response_model_exclude_unset=True,
    )
    def sync_mail(request: Request) -> dict[str, Any]:
        try:
            return _service(request).sync_messages()
        except ValueError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        except MailProviderError as exc:
            raise HTTPException(status_code=502, detail=redact_sensitive(str(exc))) from exc

    @application.get(
        "/api/messages",
        tags=["mail"],
        response_model=MessagePageResponse,
        response_model_exclude_unset=True,
    )
    def list_messages(
        request: Request,
        query: str = "",
        offset: int = Query(default=0, ge=0),
        limit: int = Query(default=20, ge=1, le=100),
    ) -> dict[str, Any]:
        return _service(request).list_messages(
            query=query, offset=offset, limit=limit
        )

    @application.post(
        "/api/runs",
        status_code=201,
        tags=["workflow"],
        response_model=StartRunResponse,
        response_model_exclude_unset=True,
    )
    def start_run(payload: StartRunRequest, request: Request, response: Response) -> dict[str, Any]:
        service = _service(request)
        try:
            result, reused = service.start_with_result(
                payload.email_id,
                thread_id=payload.thread_id,
                reprocess=payload.reprocess,
            )
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except RunConflictError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        except ModelProviderError as exc:
            raise HTTPException(status_code=502, detail=redact_sensitive(str(exc))) from exc
        if reused:
            response.status_code = 200
        return {**service.repository.get_run(result["thread_id"]), "reused": reused}

    @application.post("/api/runs/stream", tags=["workflow"])
    def start_run_stream(payload: StartRunRequest, request: Request) -> StreamingResponse:
        """以 SSE 流式返回一次运行过程。

        与 `POST /api/runs` 语义一致，额外在每个节点完成时推送进度，
        并在草稿生成阶段推送文本增量，前端可增量渲染。

        事件序列：`started` → 若干 `node` / `draft_delta` → `draft_done`
        → 可能 `interrupt` → `done`；异常时推送 `error` 并结束。
        """

        service = _service(request)

        def event_stream() -> Iterator[str]:
            def emit(obj: dict[str, Any]) -> str:
                return "data: " + json.dumps(obj, ensure_ascii=False) + chr(10) + chr(10)


            try:
                for event in service.start_stream(
                    payload.email_id,
                    thread_id=payload.thread_id,
                    reprocess=payload.reprocess,
                ):
                    yield emit(event)
            except KeyError as exc:
                yield emit({"type": "error", "status": 404, "detail": str(exc)})
            except RunConflictError as exc:
                yield emit({"type": "error", "status": 409, "detail": str(exc)})
            except ValueError as exc:
                yield emit({"type": "error", "status": 422, "detail": str(exc)})
            except ModelProviderError as exc:
                yield emit(
                    {"type": "error", "status": 502, "detail": redact_sensitive(str(exc))}
                )
            except Exception as exc:  # 流已开始，只能通过事件报错
                yield emit(
                    {
                        "type": "error",
                        "status": 500,
                        "detail": redact_sensitive(f"{type(exc).__name__}: {exc}"),
                    }
                )

        return StreamingResponse(
            event_stream(),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
        )


    @application.get(
        "/api/runs",
        tags=["workflow"],
        response_model=AgentRunPageResponse,
        response_model_exclude_unset=True,
    )
    def list_runs(
        request: Request,
        offset: int = Query(default=0, ge=0),
        limit: int = Query(default=20, ge=1, le=100),
    ) -> dict[str, Any]:
        return _service(request).list_runs(offset=offset, limit=limit)

    @application.get(
        "/api/runs/{thread_id}",
        tags=["workflow"],
        response_model=AgentRunResponse,
        response_model_exclude_unset=True,
    )
    def get_run(thread_id: str, request: Request) -> dict[str, Any]:
        try:
            return _service(request).repository.get_run(thread_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @application.get(
        "/api/approvals", tags=["approval"], response_model=list[ApprovalTaskResponse], response_model_exclude_unset=True
    )
    def list_approvals(request: Request) -> list[dict[str, Any]]:
        return _service(request).list_pending_approvals()

    @application.post(
        "/api/approvals/{thread_id}/decision",
        tags=["approval"],
        response_model=AgentRunResponse,
        response_model_exclude_unset=True,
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
        except MailProviderError as exc:
            raise HTTPException(status_code=502, detail=redact_sensitive(str(exc))) from exc
        return service.repository.get_run(thread_id)

    @application.get(
        "/api/memories",
        tags=["memory"],
        response_model=MemoryPageResponse,
        response_model_exclude_unset=True,
    )
    def list_memories(
        request: Request,
        offset: int = Query(default=0, ge=0),
        limit: int = Query(default=50, ge=1, le=200),
    ) -> dict[str, Any]:
        return _service(request).list_memories(offset=offset, limit=limit)

    @application.post(
        "/api/memories",
        status_code=201,
        tags=["memory"],
        response_model=MemoryRecordResponse,
        response_model_exclude_unset=True,
    )
    def create_memory(
        payload: MemoryCreateRequest, request: Request
    ) -> dict[str, Any]:
        return _service(request).create_memory(**payload.model_dump())

    @application.patch(
        "/api/memories/{memory_id}", tags=["memory"], response_model=MemoryRecordResponse, response_model_exclude_unset=True
    )
    def update_memory(
        memory_id: str,
        payload: MemoryUpdateRequest,
        request: Request,
    ) -> dict[str, Any]:
        try:
            return _service(request).update_memory(
                memory_id,
                content=payload.content,
                status=payload.status,
                importance=payload.importance,
            )
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc

    @application.delete(
        "/api/memories/{memory_id}", status_code=204, tags=["memory"]
    )
    def delete_memory(memory_id: str, request: Request) -> Response:
        try:
            _service(request).delete_memory(memory_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        return Response(status_code=204)

    @application.get(
        "/api/calendar/events",
        tags=["calendar"],
        response_model=list[CalendarEventResponse],
        response_model_exclude_unset=True,
    )
    def list_calendar_events(request: Request) -> list[dict[str, Any]]:
        return _service(request).list_calendar_events()

    @application.get(
        "/api/calendar/free-slots",
        tags=["calendar"],
        response_model=list[CalendarFreeSlotResponse],
        response_model_exclude_unset=True,
    )
    def find_calendar_free_slots(
        start: str, end: str, duration_minutes: int, request: Request
    ) -> list[dict[str, str]]:
        try:
            return _service(request).find_calendar_free_slots(
                start, end, duration_minutes
            )
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    @application.get(
        "/api/calendar/approvals",
        tags=["calendar"],
        response_model=list[CalendarApprovalResponse],
        response_model_exclude_unset=True,
    )
    def list_calendar_approvals(request: Request) -> list[dict[str, Any]]:
        return _service(request).list_calendar_approvals()

    @application.post(
        "/api/calendar/proposals",
        status_code=201,
        tags=["calendar"],
        response_model=CalendarApprovalResponse,
        response_model_exclude_unset=True,
    )
    def propose_calendar_action(
        payload: CalendarProposalRequest, request: Request
    ) -> dict[str, Any]:
        try:
            return _service(request).propose_calendar_action(
                action=payload.action,
                event_id=payload.event_id,
                event=payload.event.model_dump(mode="json") if payload.event else None,
            )
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @application.post(
        "/api/calendar/approvals/{task_id}/decision",
        tags=["calendar"],
        response_model=CalendarDecisionResultResponse,
        response_model_exclude_unset=True,
    )
    def decide_calendar_action(
        task_id: str,
        payload: CalendarDecisionRequest,
        request: Request,
    ) -> dict[str, Any]:
        try:
            return _service(request).decide_calendar_action(
                task_id,
                decision=payload.decision,
                event=payload.event.model_dump(mode="json") if payload.event else None,
                feedback=payload.feedback,
            )
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        except CalendarProviderError as exc:
            raise HTTPException(status_code=502, detail=redact_sensitive(str(exc))) from exc

    frontend_dist = Path(__file__).parents[1] / "frontend" / "dist"
    if frontend_dist.is_dir():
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
