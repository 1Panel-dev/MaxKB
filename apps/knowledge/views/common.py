from django.db.models import QuerySet

from common.log.log import log
from knowledge.models import Document, DocumentResourceType


def _get_document_resource_type(request, kwargs, *, batch=False):
    document_query = Document.objects.filter(knowledge_id=kwargs.get("knowledge_id"))
    workspace_id = kwargs.get("workspace_id")
    if workspace_id is not None:
        document_query = document_query.filter(knowledge__workspace_id=workspace_id)
    if batch:
        document_query = document_query.filter(id__in=request.data.get("id_list", []))
    else:
        document_query = document_query.filter(id=kwargs.get("document_id"))
    resource_types = set(document_query.values_list("resource_type", flat=True))
    return (
        DocumentResourceType.IMAGE if resource_types == {DocumentResourceType.IMAGE} else DocumentResourceType.DOCUMENT
    )


def document_operation_log(*, document_operation, image_operation, batch=False, get_operation_object=None):
    def inner(func):
        def run(view, request, **kwargs):
            is_image = _get_document_resource_type(request, kwargs, batch=batch) == DocumentResourceType.IMAGE
            return log(
                menu="image" if is_image else "document",
                operate=image_operation if is_image else document_operation,
                get_operation_object=get_operation_object,
            )(func)(view, request, **kwargs)

        return run

    return inner


def get_document_operation_object(document_id: str):
    document_model = QuerySet(model=Document).filter(id=document_id).first()
    if document_model is not None:
        return {
            "name": document_model.name,
            "type": document_model.type,
        }
    return {}


def get_document_operation_object_batch(document_id_list, knowledge_id, workspace_id=None):
    document_model_list = QuerySet(Document).filter(id__in=document_id_list, knowledge_id=knowledge_id)
    if workspace_id is not None:
        document_model_list = document_model_list.filter(knowledge__workspace_id=workspace_id)
    if document_model_list is not None:
        return {
            "name": f"[{','.join([document_model.name for document_model in document_model_list])}]",
            "document_list": [
                {"name": document_model.name, "type": document_model.type} for document_model in document_model_list
            ],
        }
    return {}


def get_knowledge_document_operation_object(knowledge_dict: dict, document_dict: dict):
    return {
        "name": f"{knowledge_dict.get('name', '')}/{document_dict.get('name', '')}",
        "dataset_name": knowledge_dict.get("name", ""),
        "dataset_desc": knowledge_dict.get("desc", ""),
        "dataset_type": knowledge_dict.get("type", ""),
        "document_name": document_dict.get("name", ""),
        "document_type": document_dict.get("type", ""),
    }
