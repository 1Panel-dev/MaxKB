from celery_once import AlreadyQueued, QueueOnce
from django.db import transaction
from django.db.models import QuerySet
from django.db.models.functions import Reverse, Substr
from langchain_core.messages import HumanMessage

from common.event.listener_manage import ListenerManagement
from common.utils.logger import maxkb_logger
from common.utils.page_utils import page, page_desc
from knowledge.models import Paragraph, Document, Status, TaskType, State
from knowledge.services.problem_service import save_problem
from models_provider.tools import get_llm_model_by_id, get_model_instance
from ops import celery_app


def get_llm_model(model_id, workspace_id, model_params_setting=None):
    # Recheck queued jobs against the current workspace grant and model form.
    model = get_llm_model_by_id(model_id, workspace_id)
    return get_model_instance(model, model_params_setting)


def _generation_state(queryset):
    return queryset.alias(generation_state=Substr(Reverse("status"), TaskType.GENERATE_PROBLEM.value, 1))


def generate_problem_by_paragraph(paragraph, llm_model, prompt, interrupted):
    target = _generation_state(QuerySet(Paragraph).filter(id=paragraph.id))
    running = target.filter(generation_state=State.STARTED.value)
    try:
        ListenerManagement.update_status(
            target.exclude(generation_state__in=[State.REVOKE.value, State.REVOKED.value]),
            TaskType.GENERATE_PROBLEM,
            State.STARTED,
        )
        res = llm_model.invoke(
            [HumanMessage(content=prompt.replace("{data}", paragraph.content).replace("{title}", paragraph.title))]
        )
        if interrupted():
            return
        has_question = False
        for problem in (res.content or "").splitlines():
            if save_problem(paragraph.knowledge_id, paragraph.document_id, paragraph.id, problem):
                has_question = True
        if not has_question:
            raise ValueError("Model response contained no valid questions")
        ListenerManagement.update_status(running, TaskType.GENERATE_PROBLEM, State.SUCCESS)
    except Exception:
        maxkb_logger.exception(f"Failed to generate questions for paragraph {paragraph.id}")
        ListenerManagement.update_status(running, TaskType.GENERATE_PROBLEM, State.FAILURE)


@transaction.atomic
def _finish_generation(documents, paragraphs, *, failed, pending_only=False):
    # 只在收尾时锁文档，模型调用期间允许取消。异常只结束本次选中的未完成分段。
    document = documents.select_for_update().values_list("id", "status").first()
    if document is None:
        return
    document_id, status = document
    # The request may still be committing PENDING when delivery fails. Inspect it only after locking.
    current = Status(status)[TaskType.GENERATE_PROBLEM]
    if pending_only and current != State.PENDING:
        return
    cancelled = current in (State.REVOKE, State.REVOKED)
    if failed and not cancelled:
        states = [State.PENDING.value]
        if not pending_only:
            states.extend([State.STARTED.value, State.IGNORED.value])
        unfinished = _generation_state(paragraphs).filter(generation_state__in=states)
        ListenerManagement.update_status(unfinished, TaskType.GENERATE_PROBLEM, State.FAILURE)
    aggregate = ListenerManagement.get_aggregation_document_status(document_id)
    if not cancelled:
        aggregate()
    ListenerManagement.post_update_document_status(document_id, TaskType.GENERATE_PROBLEM, task_failed=failed)
    if cancelled:
        # post_update_document_status 将分段的取消请求改为已取消后再汇总。
        aggregate()


def _run_generation(documents, paragraphs, workspace_id, model_id, model_params_setting, prompt, paginate):
    def interrupted(*, lock=False):
        source = documents.select_for_update() if lock else documents
        status = source.values_list("status", flat=True).first()
        return status is None or Status(status)[TaskType.GENERATE_PROBLEM] in (State.REVOKE, State.REVOKED)

    failed = False
    try:
        with transaction.atomic():
            if interrupted(lock=True):
                return
            ListenerManagement.update_status(documents, TaskType.GENERATE_PROBLEM, State.STARTED)
        llm_model = get_llm_model(model_id, workspace_id, model_params_setting)

        def generate_batch(batch):
            for paragraph in batch:
                if interrupted():
                    return
                generate_problem_by_paragraph(paragraph, llm_model, prompt, interrupted)
                ListenerManagement.get_aggregation_document_status(paragraph.document_id)()

        paginate(paragraphs, 10, generate_batch, interrupted)
    except Exception:
        failed = True
        raise
    finally:
        _finish_generation(documents, paragraphs, failed=failed)


def fail_generation_dispatch(knowledge_id, document_id):
    maxkb_logger.exception(f"Failed to queue question generation for document {document_id}")
    documents = Document.objects.filter(id=document_id, knowledge_id=knowledge_id)
    paragraphs = Paragraph.objects.filter(document_id=document_id, knowledge_id=knowledge_id)
    _finish_generation(documents, paragraphs, failed=True, pending_only=True)


@celery_app.task(base=QueueOnce, once={"keys": ["knowledge_id"]}, name="celery:generate_related_by_knowledge")
def generate_related_by_knowledge_id(knowledge_id, model_id, model_params_setting, prompt, state_list=None):
    documents = QuerySet(Document).filter(knowledge_id=knowledge_id)
    failures = 0
    for document_id in documents.values_list("id", flat=True).iterator():
        try:
            generate_related_by_document_id.delay(
                document_id, model_id, model_params_setting, prompt, state_list, knowledge_id=knowledge_id
            )
        except AlreadyQueued:
            continue
        except Exception:
            fail_generation_dispatch(knowledge_id, document_id)
            failures += 1
    if failures:
        raise RuntimeError(f"Failed to queue question generation for {failures} document(s)")


@celery_app.task(base=QueueOnce, once={"keys": ["document_id"]}, name="celery:generate_related_by_document")
def generate_related_by_document_id(
    document_id, model_id, model_params_setting, prompt, state_list=None, knowledge_id=None
):
    documents = QuerySet(Document).filter(id=document_id, knowledge_id=knowledge_id)
    workspace_id = documents.values_list("knowledge__workspace_id", flat=True).first()
    if not knowledge_id or not workspace_id:
        return
    paragraphs = QuerySet(Paragraph).filter(document_id=document_id, knowledge_id=knowledge_id)
    if state_list is not None:
        paragraphs = _generation_state(paragraphs).filter(generation_state__in=state_list)
    _run_generation(documents, paragraphs, workspace_id, model_id, model_params_setting, prompt, page_desc)


@celery_app.task(base=QueueOnce, once={"keys": ["paragraph_id_list"]}, name="celery:generate_related_by_paragraph_list")
def generate_related_by_paragraph_id_list(
    document_id, paragraph_id_list, model_id, model_params_setting, prompt, knowledge_id=None
):
    documents = QuerySet(Document).filter(id=document_id, knowledge_id=knowledge_id)
    paragraphs = QuerySet(Paragraph).filter(
        id__in=paragraph_id_list, document_id=document_id, knowledge_id=knowledge_id
    )
    workspace_id = documents.values_list("knowledge__workspace_id", flat=True).first()
    if not knowledge_id or not workspace_id or paragraphs.count() != len(set(paragraph_id_list)):
        maxkb_logger.warning("Skipping problem generation: document or paragraphs are outside the requested scope.")
        return
    if not paragraph_id_list:
        return
    _run_generation(documents, paragraphs, workspace_id, model_id, model_params_setting, prompt, page)
