"""Large Markdown archives are processed in a worker, one committed batch at a time."""

from itertools import batched
from uuid import UUID, uuid4

from common.exception.app_exception import AppApiException
from common.handle.impl.text.zip_split_handle import ZipSplitHandle
from common.utils.logger import maxkb_logger
from django.core.cache import cache
from django.core.files.base import ContentFile
from django.utils.translation import gettext_lazy as _

from knowledge.services.document_name import imported_document_name
from knowledge.services.document_strategy import normalize_file_document_strategy, stable_hash


IMPORT_BATCH_SIZE = 50
IMPORT_TIMEOUT = 2 * 60 * 60  # Same lifetime as uploads from the document drawer.


def _upload_key(file_ids):
    return f"knowledge:import:uploads:{stable_hash(sorted(file_ids))}"


def submit_document_import(scope, source_ids, *, strategy=None, previews=None):
    from knowledge.tasks import import_text_documents

    file_ids = [str(file_id) for file_id in source_ids]
    task_id = str(uuid4())
    lock = _upload_key(file_ids)
    if not cache.add(lock, task_id, timeout=IMPORT_TIMEOUT):
        raise AppApiException(500, _("The task is being executed, please do not send it repeatedly."))
    try:
        # Keep edited paragraphs out of broker messages and worker logs.
        if previews is not None:
            cache.set(f"knowledge:import:preview:{task_id}", previews, timeout=IMPORT_TIMEOUT)
        import_text_documents.delay(scope, task_id, file_ids, strategy, previews is not None)
    except Exception:
        cache.delete_many([lock, f"knowledge:import:preview:{task_id}"])
        raise


def _parse_batches(scope, sources, strategy):
    from knowledge.serializers.document import DocumentSerializers

    splitter = DocumentSerializers.Split(data=scope)
    strategy = normalize_file_document_strategy(strategy)
    split = strategy["split"]
    for source in sources:
        with ContentFile(source.get_bytes(), name=source.file_name) as file:
            if file.name.lower().endswith(".zip"):
                splitter.is_valid(instance={"file": [file]})
                batches = ZipSplitHandle.iter_batches(
                    file, split["patterns"], split["auto_clean"], split["limit"], splitter.save_image, IMPORT_BATCH_SIZE
                )
            else:
                documents = splitter.parse({"file": [file], "doc_strategy": strategy}, source_file_ids=[source.id])
                batches = batched(documents, IMPORT_BATCH_SIZE)
            for batch in batches:
                if not any(document.get("content") for document in batch):
                    continue
                yield [
                    {
                        "name": imported_document_name(document["name"]),
                        "source_file_id": source.id,
                        "doc_strategy": strategy,
                        "paragraphs": document["content"],
                    }
                    for document in batch
                ]


def run_document_import(scope, task_id, file_ids, strategy, has_preview):
    from knowledge.serializers.document import DocumentSerializers

    lock = _upload_key(file_ids)
    if cache.get(lock) != task_id:
        return
    preview_key = f"knowledge:import:preview:{task_id}"
    imported = 0
    try:
        _, sources = DocumentSerializers.Create(data=scope)._get_uploaded_files([UUID(i) for i in file_ids])
        if has_preview:
            previews = cache.get(preview_key)
            if not previews:
                raise AppApiException(500, _("No importable paragraphs found"))
            batches = (list(batch) for batch in batched(previews, IMPORT_BATCH_SIZE))
        else:
            batches = _parse_batches(scope, sources, strategy)
        for documents in batches:
            DocumentSerializers.Batch(data=scope).import_batch(documents)
            imported += len(documents)
        if not imported:
            raise AppApiException(500, _("No importable paragraphs found"))
        return imported
    except Exception:
        maxkb_logger.error("Document import %s stopped after %d committed documents", task_id, imported)
        raise
    finally:
        cache.delete(preview_key)
        if cache.get(lock) == task_id:
            cache.delete(lock)
