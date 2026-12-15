"""API serializers for standalone image documents."""

from tempfile import TemporaryFile

from django.http import FileResponse
from django.utils.translation import gettext_lazy as _
from rest_framework import serializers

from knowledge.models import DocumentResourceType
from knowledge.serializers.document import DocumentInstanceFileIdsSerializer, DocumentNameField, DocumentSerializers
from knowledge.serializers.document_strategy import DocumentStrategySerializer
from knowledge.serializers.paragraph import ParagraphInstanceSerializer
from knowledge.services.image_archive import write_image_archive
from knowledge.services.image_documents import ImageDocumentService


class ImagePreviewUploadRequest(DocumentInstanceFileIdsSerializer):
    doc_strategy = DocumentStrategySerializer(required=False, allow_null=True)


class ImagePreviewResultSerializer(serializers.Serializer):
    name = serializers.CharField()
    source_file_id = serializers.UUIDField()
    resource_type = serializers.ChoiceField(choices=[DocumentResourceType.IMAGE])
    content = ParagraphInstanceSerializer(many=True)
    doc_strategy = DocumentStrategySerializer()


class ImagePreviewUpdateRequest(serializers.Serializer):
    name = DocumentNameField(required=False)
    caption = serializers.CharField(required=False, allow_blank=True, max_length=1024)
    ocr_text = serializers.CharField(required=False, allow_blank=True, max_length=102400)
    description = serializers.CharField(required=False, allow_blank=True, max_length=102400)

    def validate(self, attrs):
        if not attrs:
            raise serializers.ValidationError(_("At least one field must be provided"))
        return attrs


class ImagePreviewParagraph(ParagraphInstanceSerializer):
    def get_fields(self):
        fields = super().get_fields()
        # Preserve indentation and trailing newlines when resubmitting an exported paragraph.
        fields["content"].trim_whitespace = fields["title"].trim_whitespace = False
        return fields


class ImagePreviewImportDraft(serializers.Serializer):
    source_file_id = serializers.UUIDField()
    content = ImagePreviewParagraph(many=True, allow_empty=False)


class ImagePreviewBatchCreateRequest(serializers.Serializer):
    file_id_list = serializers.ListField(child=serializers.UUIDField(), allow_empty=False, label=_("image file ids"))
    doc_strategy = DocumentStrategySerializer(required=False, allow_null=True)
    preview_list = ImagePreviewImportDraft(many=True, required=False, allow_empty=False)


class ImageDocumentSerializers:
    class Preview(serializers.Serializer):
        workspace_id = serializers.CharField(required=True)
        knowledge_id = serializers.UUIDField(required=True)
        user_id = serializers.UUIDField(required=False, allow_null=True)

        def _service(self) -> ImageDocumentService:
            self.is_valid(raise_exception=True)
            return ImageDocumentService(
                self.validated_data["workspace_id"],
                self.validated_data["knowledge_id"],
                self.validated_data.get("user_id"),
            )

        def export_image_zip(self):
            knowledge = self._service().get_knowledge()
            destination = TemporaryFile()
            try:
                write_image_archive(knowledge, destination)
                destination.seek(0)
                return FileResponse(
                    destination,
                    as_attachment=True,
                    filename=f"{knowledge.name}_images.zip",
                    content_type="application/zip",
                )
            except Exception:
                destination.close()
                raise

        def upload(self, instance):
            request_serializer = ImagePreviewUploadRequest(data=instance)
            request_serializer.is_valid(raise_exception=True)
            previews = self._service().generate_previews_by_file_ids(
                request_serializer.validated_data["file_id_list"],
                request_serializer.validated_data.get("doc_strategy"),
            )
            return ImagePreviewResultSerializer(previews, many=True).data

        def one(self, preview_id):
            return self._service().get_preview(preview_id)

        def edit(self, preview_id, instance):
            request_serializer = ImagePreviewUpdateRequest(data=instance)
            request_serializer.is_valid(raise_exception=True)
            return self._service().update_preview(preview_id, request_serializer.validated_data)

        def delete(self, preview_id):
            return self._service().delete_preview(preview_id)

        def batch_create(self, instance):
            request_serializer = ImagePreviewBatchCreateRequest(data=instance)
            request_serializer.is_valid(raise_exception=True)
            service = self._service()
            preview_options = (
                {"preview_list": request_serializer.validated_data["preview_list"]}
                if "preview_list" in request_serializer.validated_data
                else {}
            )
            document_ids = service.import_previews(
                request_serializer.validated_data["file_id_list"],
                request_serializer.validated_data.get("doc_strategy"),
                **preview_options,
            )
            result = []
            for document_id in document_ids:
                operate = DocumentSerializers.Operate(
                    data={
                        "workspace_id": self.validated_data["workspace_id"],
                        "knowledge_id": self.validated_data["knowledge_id"],
                        "document_id": document_id,
                    }
                )
                result.append(operate.one(with_valid=True))
                operate.refresh(with_valid=False)
            return result
