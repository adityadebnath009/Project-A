from __future__ import annotations

from a2a.server.agent_execution import AgentExecutor, RequestContext
from a2a.server.events import EventQueue
from a2a.server.tasks import TaskUpdater
from a2a.types import Part, Task, TaskState, TaskStatus
from pydantic import ValidationError

from pr_intelligence.logging import get_logger, log_event
from pr_intelligence.schemas.review import AgentReviewResult, ReviewTaskInput


class SecurityExecutor(AgentExecutor):
    def __init__(self, graph):
        self._graph = graph
        self._logger = get_logger("security-agent")

    async def execute(
    self, context: RequestContext, event_queue: EventQueue
    ) -> None:
          


            if not context.task_id or not context.context_id:
                raise ValueError("A2A RequestContext missing task_id or context_id")

            if context.current_task is None:
                await event_queue.enqueue_event(
                    Task(
                        id=context.task_id,
                        context_id=context.context_id,
                        status=TaskStatus(state=TaskState.TASK_STATE_SUBMITTED),
                    )
                )

            updater = TaskUpdater(
                event_queue=event_queue,
                task_id=context.task_id,
                context_id=context.context_id,
            )
            await updater.start_work()

            raw_input = context.get_user_input()
            try:
                task_input = ReviewTaskInput.model_validate_json(raw_input)
            except ValidationError as exc:
                log_event(self._logger, "invalid_task_input", error=str(exc))
                await updater.failed(
                    message=updater.new_agent_message(
                        [Part(text=f"Invalid ReviewTaskInput: {exc}")]
                    )
                )
                return

            log_event(
                self._logger,
                "a2a_task_started",
                task_id=context.task_id,
                trace_id=task_input.trace_id,
                owner=task_input.owner,
                repo=task_input.repo,
                pr_number=task_input.pr_number,
            )

            try:
                output = await self._graph.ainvoke({"task_input": task_input})
                result: AgentReviewResult = output["final_result"]
            except Exception as exc:
                log_event(
                    self._logger,
                    "a2a_task_failed",
                    task_id=context.task_id,
                    trace_id=task_input.trace_id,
                    error=str(exc),
                )
                await updater.failed(
                    message=updater.new_agent_message(
                        [Part(text=f"Security review failed: {exc}")]
                    )
                )
                return

            await updater.add_artifact(
                parts=[Part(text=result.model_dump_json())],
                name="security-review-report",
            )
            await updater.complete()
            log_event(
                self._logger,
                "a2a_task_completed",
                task_id=context.task_id,
                trace_id=task_input.trace_id,
                findings_count=len(result.findings),
                dropped_unverified=result.dropped_unverified_count,
            )

    async def cancel(self, context: RequestContext, event_queue: EventQueue) -> None:
        if not context.task_id or not context.context_id:
            return
        updater = TaskUpdater(
            event_queue=event_queue,
            task_id=context.task_id,
            context_id=context.context_id,
        )
        await updater.cancel()