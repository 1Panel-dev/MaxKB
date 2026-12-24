import base64
import traceback
from imghdr import what

from celery_once import QueueOnce
from django.db.models import Q, QuerySet
from django.db.models.functions import Reverse, Substr
from django.utils.translation import gettext_lazy as _
from langchain_core.messages import HumanMessage

from common.event.listener_manage import ListenerManagement
from common.utils.common import is_valid_uuid, parse_image
from common.utils.logger import maxkb_logger
from common.utils.page_utils import page, page_desc
from knowledge.models import Paragraph, Document, File, FileSourceType, Status, TaskType, State
from knowledge.task.handler import save_generated_problems
from models_provider.tools import get_model_instance, get_question_model_by_id
from ops import celery_app


def get_llm_model(model_id, workspace_id, model_params_setting=None):
    # Recheck the current workspace grant and model form for queued jobs.
    model = get_question_model_by_id(model_id, workspace_id)
    llm_model = get_model_instance(model, model_params_setting)
    if model.model_type == 'IMAGE':
        profile = {**(llm_model.profile or {}), 'image_inputs': True}
        return llm_model.model_copy(update={'profile': profile})
    return llm_model


def get_question_message(paragraph, prompt, image_inputs):
    text = prompt.replace('{data}', paragraph.content).replace('{title}', paragraph.title)
    if not image_inputs or '{data}' not in prompt:
        return HumanMessage(content=text)

    ids = [link.removesuffix(')').rsplit('/', 1)[-1] for link in parse_image(paragraph.content)]
    file_ids = dict.fromkeys(file_id for file_id in ids if is_valid_uuid(file_id))
    files = File.objects.filter(
        Q(source_type=FileSourceType.DOCUMENT, source_id=paragraph.document_id)
        | Q(source_type=FileSourceType.KNOWLEDGE, source_id=paragraph.knowledge_id),
        id__in=file_ids,
    )
    files_by_id = {str(file.id): file for file in files}
    blocks = []
    for file_id in file_ids:
        file = files_by_id.get(file_id)
        if file is None:
            continue
        data = file.get_bytes()
        image_format = what(None, data)
        if image_format:
            encoded = base64.b64encode(data).decode('ascii')
            url = f'data:image/{image_format};base64,{encoded}'
            blocks.append({'type': 'image_url', 'image_url': {'url': url}})
    return HumanMessage(content=[{'type': 'text', 'text': text}, *blocks] if blocks else text)


def generate_problem_by_paragraph(paragraph, llm_model, prompt):
    try:
        ListenerManagement.update_status(QuerySet(Paragraph).filter(id=paragraph.id), TaskType.GENERATE_PROBLEM,
                                         State.STARTED)
        profile = getattr(llm_model, 'profile', None) or {}
        res = llm_model.invoke([get_question_message(paragraph, prompt, profile.get('image_inputs', False))])
        save_generated_problems(paragraph, res.text)
        ListenerManagement.update_status(QuerySet(Paragraph).filter(id=paragraph.id), TaskType.GENERATE_PROBLEM,
                                         State.SUCCESS)
    except Exception:
        maxkb_logger.exception('Failed to generate questions for paragraph %s', paragraph.id)
        ListenerManagement.update_status(QuerySet(Paragraph).filter(id=paragraph.id), TaskType.GENERATE_PROBLEM,
                                         State.FAILURE)


def get_generate_problem(llm_model, prompt, post_apply=lambda: None, is_the_task_interrupted=lambda: False):
    def generate_problem(paragraph_list):
        for paragraph in paragraph_list:
            if is_the_task_interrupted():
                return
            generate_problem_by_paragraph(paragraph, llm_model, prompt)
            post_apply()

    return generate_problem


def get_is_the_task_interrupted(document_id):
    def is_the_task_interrupted():
        document = QuerySet(Document).filter(id=document_id).first()
        if document is None or Status(document.status)[TaskType.GENERATE_PROBLEM] == State.REVOKE:
            return True
        return False

    return is_the_task_interrupted


@celery_app.task(base=QueueOnce, once={'keys': ['knowledge_id']},
                 name='celery:generate_related_by_knowledge')
def generate_related_by_knowledge_id(knowledge_id, model_id, model_params_setting, prompt, state_list=None):
    document_list = QuerySet(Document).filter(knowledge_id=knowledge_id)
    for document in document_list:
        try:
            generate_related_by_document_id.delay(
                document.id, model_id, model_params_setting, prompt, state_list, knowledge_id=knowledge_id
            )
        except Exception as e:
            pass


@celery_app.task(base=QueueOnce, once={'keys': ['document_id']},
                 name='celery:generate_related_by_document')
def generate_related_by_document_id(document_id, model_id, model_params_setting, prompt, state_list=None,
                                    knowledge_id=None):
    # Reject legacy unscoped tasks and documents moved after the request was validated.
    document_queryset = QuerySet(Document).filter(id=document_id, knowledge_id=knowledge_id)
    workspace_id = document_queryset.values_list('knowledge__workspace_id', flat=True).first()
    if knowledge_id is None or not workspace_id:
        maxkb_logger.warning('Skipping problem generation: document is outside the requested knowledge base.')
        return
    if state_list is None:
        state_list = [State.PENDING.value, State.STARTED.value, State.SUCCESS.value, State.FAILURE.value,
                      State.REVOKE.value,
                      State.REVOKED.value, State.IGNORED.value]
    try:
        is_the_task_interrupted = get_is_the_task_interrupted(document_id)
        if is_the_task_interrupted():
            return
        ListenerManagement.update_status(document_queryset,
                                         TaskType.GENERATE_PROBLEM,
                                         State.STARTED)
        llm_model = get_llm_model(model_id, workspace_id, model_params_setting)

        # 生成问题函数
        generate_problem = get_generate_problem(llm_model, prompt,
                                                ListenerManagement.get_aggregation_document_status(
                                                    document_id), is_the_task_interrupted)
        query_set = QuerySet(Paragraph).annotate(
            reversed_status=Reverse('status'),
            task_type_status=Substr('reversed_status', TaskType.GENERATE_PROBLEM.value,
                                    1),
        ).filter(task_type_status__in=state_list, document_id=document_id, knowledge_id=knowledge_id)
        page_desc(query_set, 10, generate_problem, is_the_task_interrupted)
    except Exception as e:
        maxkb_logger.error(f'根据文档生成问题:{document_id}出现错误{str(e)}{traceback.format_exc()}')
        maxkb_logger.error(_('Generate issue based on document: {document_id} error {error}{traceback}').format(
            document_id=document_id, error=str(e), traceback=traceback.format_exc()))
    finally:
        ListenerManagement.post_update_document_status(document_id, TaskType.GENERATE_PROBLEM)
        maxkb_logger.info(_('End--->Generate problem: {document_id}').format(document_id=document_id))


@celery_app.task(base=QueueOnce, once={'keys': ['paragraph_id_list']},
                 name='celery:generate_related_by_paragraph_list')
def generate_related_by_paragraph_id_list(document_id, paragraph_id_list, model_id, model_params_setting, prompt,
                                         knowledge_id=None):
    document_queryset = QuerySet(Document).filter(id=document_id, knowledge_id=knowledge_id)
    paragraph_queryset = QuerySet(Paragraph).filter(
        id__in=paragraph_id_list, document_id=document_id, knowledge_id=knowledge_id
    )
    workspace_id = document_queryset.values_list('knowledge__workspace_id', flat=True).first()
    if knowledge_id is None or not workspace_id or paragraph_queryset.count() != len(set(paragraph_id_list)):
        maxkb_logger.warning('Skipping problem generation: document or paragraphs are outside the requested scope.')
        return
    if not paragraph_id_list:
        return
    try:
        is_the_task_interrupted = get_is_the_task_interrupted(document_id)
        if is_the_task_interrupted():
            ListenerManagement.update_status(document_queryset,
                                             TaskType.GENERATE_PROBLEM,
                                             State.REVOKED)
            return
        ListenerManagement.update_status(document_queryset,
                                         TaskType.GENERATE_PROBLEM,
                                         State.STARTED)
        llm_model = get_llm_model(model_id, workspace_id, model_params_setting)
        # 生成问题函数
        generate_problem = get_generate_problem(llm_model, prompt, ListenerManagement.get_aggregation_document_status(
            document_id))

        def is_the_task_interrupted():
            document = QuerySet(Document).filter(id=document_id).first()
            if document is None or Status(document.status)[TaskType.GENERATE_PROBLEM] == State.REVOKE:
                return True
            return False

        page(paragraph_queryset, 10, generate_problem, is_the_task_interrupted)
    finally:
        ListenerManagement.post_update_document_status(document_id, TaskType.GENERATE_PROBLEM)
