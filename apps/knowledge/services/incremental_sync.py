"""Stable-ID, three-way paragraph synchronization for external documents."""

from collections import OrderedDict, defaultdict
from dataclasses import dataclass, field
from typing import Dict, Iterable, List, Optional

import uuid_utils.compat as uuid
from common.chunk import text_to_chunk
from django.db import connection, transaction
from django.db.models import Sum
from django.db.models.functions import Length
from django.utils import timezone

from knowledge.models import (
    ContentOrigin,
    Document,
    KnowledgeType,
    LocalState,
    Paragraph,
    Problem,
    ProblemParagraphMapping,
    SyncState,
)
from knowledge.services.document_cleanup import delete_synced_paragraph_data
from knowledge.services.paragraph_files import preserve_incoming_image_files
from knowledge.services.paragraph_assets import content_with_visual_descriptions
from knowledge.services.document_strategy import (
    document_source_hash,
    normalize_document_strategy,
    stable_hash,
    strategy_hashes,
)


def paragraph_hash(title: str, content: str) -> str:
    return stable_hash({"title": title or "", "content": content or ""})


def _normalized_title(value: str) -> str:
    return " ".join((value or "").strip().lower().split())[:240]


def prepare_remote_paragraphs(paragraphs: Iterable[Dict]) -> List[Dict]:
    """Fill stable keys when a connector cannot provide a native block id."""
    occurrences = defaultdict(int)
    source_key_occurrences = defaultdict(int)
    result = []
    for position, raw in enumerate(paragraphs, 1):
        title, content = raw.get("title") or "", raw.get("content") or ""
        identity = _normalized_title(title) or "untitled"
        occurrences[identity] += 1
        source_key = str(raw.get("source_key") or f"heading:{identity}:{occurrences[identity]}")[:480]
        source_key_occurrences[source_key] += 1
        if source_key_occurrences[source_key] > 1:
            source_key = f"{source_key}:duplicate:{source_key_occurrences[source_key]}"
        result.append(
            {
                **raw,
                "title": title,
                "content": content,
                "position": position,
                "source_key": source_key,
                "source_hash": paragraph_hash(title, content),
            }
        )
    return result


@dataclass
class MergeResult:
    created_ids: List[str] = field(default_factory=list)
    updated_ids: List[str] = field(default_factory=list)
    disabled_ids: List[str] = field(default_factory=list)
    deleted_ids: List[str] = field(default_factory=list)
    conflict_ids: List[str] = field(default_factory=list)
    unchanged_ids: List[str] = field(default_factory=list)

    @property
    def reembed_ids(self) -> List[str]:
        return [*self.created_ids, *self.updated_ids]


class _ParagraphIndex:
    """Keep source order and uniqueness checks current as matches consume candidates."""

    def __init__(self, paragraphs):
        self.remaining = {}
        self.by_key = {}
        self.by_hash = defaultdict(OrderedDict)
        self.by_title = defaultdict(OrderedDict)
        for paragraph in paragraphs:
            if paragraph.origin != ContentOrigin.SYNCED:
                continue
            digest = paragraph.source_hash or paragraph_hash(paragraph.title, paragraph.content)
            title = _normalized_title(paragraph.title)
            self.remaining[paragraph.id] = (paragraph, digest, title)
            if paragraph.source_key:
                self.by_key[paragraph.source_key] = paragraph
            self.by_hash[digest][paragraph.id] = paragraph
            self.by_title[title][paragraph.id] = paragraph

    def __iter__(self):
        return (row[0] for row in self.remaining.values())

    def remove(self, paragraph):
        _, digest, title = self.remaining.pop(paragraph.id)
        self.by_key.pop(paragraph.source_key, None)
        del self.by_hash[digest][paragraph.id]
        del self.by_title[title][paragraph.id]

    def match_hash(self, digest, *, unique=False):
        candidates = self.by_hash.get(digest)
        if candidates and (not unique or len(candidates) == 1):
            return next(iter(candidates.values()))
        return None


class IncrementalDocumentSync:
    def __init__(
        self,
        document: Document,
        strategy: Optional[Dict] = None,
        *,
        source_authoritative: bool = False,
        replace_content: bool = False,
    ):
        self.document = document
        self.strategy = normalize_document_strategy(strategy if strategy is not None else document.doc_strategy)
        # Lark follows source updates/deletes; other connectors retain three-way conflict handling.
        # Neither policy may overwrite manually created paragraphs.
        self.source_authoritative = source_authoritative
        self.replace_content = replace_content

    @staticmethod
    def _snapshot(item: Dict) -> Dict:
        return {"title": item.get("title") or "", "content": item.get("content") or ""}

    def _match(self, remote: Dict, unmatched: _ParagraphIndex | List[Paragraph]) -> Optional[Paragraph]:
        if not isinstance(unmatched, _ParagraphIndex):
            unmatched = _ParagraphIndex(unmatched)
        exact = unmatched.by_key.get(remote["source_key"])
        if exact is not None and not self.source_authoritative:
            return exact
        by_hash = unmatched.match_hash(remote["source_hash"], unique=not self.source_authoritative)
        if by_hash is not None:
            return by_hash
        by_title = unmatched.by_title.get(_normalized_title(remote["title"]))
        if not by_title:
            return None
        first = next(iter(by_title.values()))
        if self.source_authoritative:
            # Repeated headings prefer an unchanged key, then the first remaining source position.
            return exact if exact is not None and exact.id in by_title else first
        if len(by_title) == 1 and abs((first.position or 0) - remote["position"]) <= 2:
            return first
        return None

    def _merge_matched(self, paragraph: Paragraph, remote: Dict, result: MergeResult, *, child_length_changed=None):
        if child_length_changed is None:
            child_length_changed = self._child_length_changed()
        if self.source_authoritative:
            # An unchanged source chunk must not overwrite a user's local edits.
            if (
                not self.replace_content
                and (paragraph.source_hash or paragraph_hash(paragraph.title, paragraph.content))
                == remote["source_hash"]
                and paragraph.sync_state != SyncState.REMOTE_DELETED
            ):
                updated_fields = []
                if paragraph.source_key != remote["source_key"]:
                    paragraph.source_key = remote["source_key"]
                    updated_fields.append("source_key")
                if child_length_changed:
                    paragraph.chunks = text_to_chunk(paragraph.content, self.strategy["split"]["child_length"])
                    updated_fields.append("chunks")
                    result.updated_ids.append(str(paragraph.id))
                else:
                    result.unchanged_ids.append(str(paragraph.id))
                if updated_fields:
                    paragraph.save(update_fields=[*updated_fields, "update_time"])
                return
            paragraph.title, paragraph.content = remote["title"], remote["content"]
            paragraph.chunks = text_to_chunk(paragraph.content, self.strategy["split"]["child_length"])
            paragraph.source_key = remote["source_key"]
            paragraph.source_hash = remote["source_hash"]
            paragraph.source_snapshot = self._snapshot(remote)
            paragraph.source_updated_at = remote.get("source_updated_at")
            paragraph.local_state = LocalState.CLEAN
            paragraph.sync_state = SyncState.ACTIVE
            paragraph.is_active = True
            paragraph.save(
                update_fields=[
                    "title",
                    "content",
                    "chunks",
                    "source_key",
                    "source_hash",
                    "source_snapshot",
                    "source_updated_at",
                    "local_state",
                    "sync_state",
                    "is_active",
                    "update_time",
                ]
            )
            result.updated_ids.append(str(paragraph.id))
            return
        base = paragraph.source_snapshot or {"title": paragraph.title, "content": paragraph.content}
        local = {"title": paragraph.title or "", "content": paragraph.content or ""}
        incoming = self._snapshot(remote)
        comparable_base = base
        if self.document.type == KnowledgeType.WEB:
            comparable_base = {
                **base,
                "content": content_with_visual_descriptions(base.get("content") or "", paragraph.content_schema or []),
            }
        local_changed = paragraph.local_state == LocalState.MODIFIED or (local != base and local != comparable_base)
        remote_changed = incoming != base

        if (
            not local_changed
            and not remote_changed
            and not child_length_changed
            and paragraph.local_state == LocalState.CLEAN
            and paragraph.sync_state == SyncState.ACTIVE
            and paragraph.is_active
            and paragraph.source_key == remote["source_key"]
            and paragraph.source_hash == remote["source_hash"]
            and paragraph.source_updated_at == remote.get("source_updated_at")
            and paragraph.source_snapshot == incoming
            and paragraph.chunks
        ):
            result.unchanged_ids.append(str(paragraph.id))
            return

        paragraph.source_key = remote["source_key"]
        paragraph.source_hash = remote["source_hash"]
        paragraph.source_updated_at = remote.get("source_updated_at")
        paragraph.source_snapshot = incoming
        paragraph.origin = ContentOrigin.SYNCED

        if paragraph.local_state == LocalState.DELETED:
            paragraph.sync_state = SyncState.CONFLICT if remote_changed else SyncState.ACTIVE
            paragraph.is_active = False
            (result.conflict_ids if remote_changed else result.unchanged_ids).append(str(paragraph.id))
        elif local_changed and remote_changed and local != incoming:
            paragraph.sync_state = SyncState.CONFLICT
            paragraph.local_state = LocalState.MODIFIED
            paragraph.is_active = True
            result.conflict_ids.append(str(paragraph.id))
        elif not local_changed:
            changed = remote_changed or paragraph.sync_state != SyncState.ACTIVE or not paragraph.is_active
            # Keep generated descriptions when the source itself has not changed.
            if remote_changed:
                paragraph.title, paragraph.content = incoming["title"], incoming["content"]
            paragraph.chunks = text_to_chunk(paragraph.content, self.strategy["split"]["child_length"])
            paragraph.local_state = LocalState.CLEAN
            paragraph.sync_state = SyncState.ACTIVE
            paragraph.is_active = True
            (result.updated_ids if changed else result.unchanged_ids).append(str(paragraph.id))
        else:
            # Only local changed (or both arrived at the same value): keep local and advance the base snapshot.
            paragraph.sync_state = SyncState.ACTIVE
            paragraph.is_active = True
            result.unchanged_ids.append(str(paragraph.id))
        paragraph.save(
            update_fields=[
                "title",
                "content",
                "chunks",
                "origin",
                "source_key",
                "source_hash",
                "source_snapshot",
                "source_updated_at",
                "local_state",
                "sync_state",
                "is_active",
                "update_time",
            ]
        )

    def _child_length_changed(self):
        previous = normalize_document_strategy(self.document.doc_strategy)["split"]["child_length"]
        return previous != self.strategy["split"]["child_length"]

    def _create(self, remote: Dict, result: MergeResult) -> Paragraph:
        paragraph = Paragraph.objects.create(
            id=uuid.uuid7(),
            document=self.document,
            knowledge=self.document.knowledge,
            title=remote["title"],
            content=remote["content"],
            chunks=text_to_chunk(remote["content"], self.strategy["split"]["child_length"]),
            position=remote["position"],
            origin=ContentOrigin.SYNCED,
            source_key=remote["source_key"],
            source_hash=remote["source_hash"],
            source_snapshot=self._snapshot(remote),
            source_updated_at=remote.get("source_updated_at"),
            local_state=LocalState.CLEAN,
            sync_state=SyncState.ACTIVE,
        )
        result.created_ids.append(str(paragraph.id))
        return paragraph

    def _handle_remote_deletes(self, unmatched: List[Paragraph], result: MergeResult):
        if self.source_authoritative:
            missing_ids = [p.id for p in unmatched if p.origin == ContentOrigin.SYNCED]
            if missing_ids:
                result.deleted_ids.extend(delete_synced_paragraph_data(self.document.id, missing_ids))
            return
        for paragraph in unmatched:
            if paragraph.origin != ContentOrigin.SYNCED:
                continue
            if paragraph.local_state == LocalState.MODIFIED:
                paragraph.sync_state = SyncState.CONFLICT
                paragraph.is_active = True
                result.conflict_ids.append(str(paragraph.id))
            else:
                paragraph.sync_state = SyncState.REMOTE_DELETED
                paragraph.is_active = False
                result.disabled_ids.append(str(paragraph.id))
            paragraph.save(update_fields=["sync_state", "is_active", "update_time"])

    def _reorder(self, ordered_synced: List[Paragraph], all_existing: List[Paragraph]):
        # Older moves only stored the position. Keep an existing unanchored prefix at the front.
        old_first_position = next(
            (
                p.position
                for p in all_existing
                if p.origin == ContentOrigin.SYNCED and p.local_state != LocalState.DELETED
            ),
            None,
        )
        active_synced = [p for p in ordered_synced if p.sync_state != SyncState.REMOTE_DELETED]
        new_first_id = active_synced[0].id if active_synced else None
        sequence, remaining_manual = [], []
        for item in all_existing:  # locked in position order before merging
            if item.origin != ContentOrigin.MANUAL or item.local_state == LocalState.DELETED:
                continue
            if item.anchor_paragraph_id:
                at_front = item.placement == "before" and item.anchor_paragraph_id == new_first_id
            else:
                at_front = item.placement == "before" or (
                    old_first_position is not None and item.position < old_first_position
                )
            if at_front:
                sequence.append(item)
            else:
                remaining_manual.append(item)
        sequence.extend(active_synced)
        for item in remaining_manual:
            if item.anchor_paragraph_id:
                anchor_index = next((i for i, p in enumerate(sequence) if p.id == item.anchor_paragraph_id), None)
                if anchor_index is not None:
                    sequence.insert(anchor_index + (1 if item.placement == "after" else 0), item)
                    continue
            sequence.append(item)
        for position, paragraph in enumerate(sequence, 1):
            if paragraph.position != position:
                paragraph.position = position
                paragraph.save(update_fields=["position", "update_time"])

    @transaction.atomic(savepoint=False)
    def _sync_title_questions(self, paragraphs: List[Paragraph]):
        knowledge_id, document_id = self.document.knowledge_id, self.document.id
        mappings = ProblemParagraphMapping.objects.filter(knowledge_id=knowledge_id, document_id=document_id)
        if self.source_authoritative:
            mappings = mappings.filter(paragraph__origin=ContentOrigin.SYNCED)
        automatic = mappings.filter(meta__index_source="paragraph_title")
        needed = {}

        if not self.strategy["index"]["title_as_question"]:
            stale = dict(automatic.values_list("id", "problem_id"))
        else:
            titles = {
                str(p.id): (p.title or "").strip()[:256]
                for p in paragraphs
                if not self.source_authoritative or p.origin == ContentOrigin.SYNCED
            }
            if not titles:
                return
            needed = {pk: title for pk, title in titles.items() if title}
            stale = {}
            for mapping_id, paragraph_id, problem_id, content, source in mappings.filter(
                paragraph_id__in=titles
            ).values_list("id", "paragraph_id", "problem_id", "problem__content", "meta__index_source"):
                key = str(paragraph_id)
                if content and content == titles[key]:
                    # A manual link already covers this title. Never convert it into an automatic link.
                    needed.pop(key, None)
                elif source == "paragraph_title":
                    stale[mapping_id] = problem_id

        if not needed and not stale:
            return
        # Different documents can add the same title concurrently. There is no unique
        # constraint on (knowledge, content), so serialize title writes within this knowledge base.
        with connection.cursor() as cursor:
            cursor.execute(
                "SELECT pg_advisory_xact_lock(hashtext(%s), hashtext(%s))",
                ["knowledge.title_questions", str(knowledge_id)],
            )
        if needed:
            self._add_title_questions(needed)

        # Create links first so a title moving between paragraphs keeps its problem ID and statistics.
        if stale:
            automatic.filter(id__in=stale).delete()
            Problem.objects.filter(
                knowledge_id=knowledge_id, id__in=set(stale.values()), problemparagraphmapping__isnull=True
            ).delete()

    def _add_title_questions(self, titles):
        knowledge_id = self.document.knowledge_id
        contents = dict.fromkeys(titles.values())
        by_content = {}
        problems = Problem.objects.filter(knowledge_id=knowledge_id, content__in=contents).order_by("id")
        for content, pk in problems.values_list("content", "id"):
            by_content.setdefault(content, pk)
        missing = [Problem(knowledge_id=knowledge_id, content=title) for title in contents if title not in by_content]
        if missing:
            Problem.objects.bulk_create(missing, batch_size=500)
            by_content.update((problem.content, problem.id) for problem in missing)
        ProblemParagraphMapping.objects.bulk_create(
            [
                ProblemParagraphMapping(
                    knowledge_id=knowledge_id,
                    document_id=self.document.id,
                    paragraph_id=paragraph_id,
                    problem_id=by_content[title],
                    meta={"index_source": "paragraph_title"},
                )
                for paragraph_id, title in titles.items()
            ],
            batch_size=500,
        )

    @transaction.atomic
    def merge(self, paragraphs: Iterable[Dict]) -> MergeResult:
        remote_list = prepare_remote_paragraphs(paragraphs)
        # Serialize all synchronizations for the same document. Locking only the existing
        # paragraphs does not protect an initially empty document or concurrent inserts.
        self.document = Document.objects.select_for_update().get(id=self.document.id)
        existing = list(Paragraph.objects.select_for_update().filter(document=self.document).order_by("position"))
        if not remote_list and any(
            paragraph.origin == ContentOrigin.SYNCED and paragraph.sync_state != SyncState.REMOTE_DELETED
            for paragraph in existing
        ):
            raise ValueError("Remote synchronization returned an empty paragraph snapshot")
        unmatched = _ParagraphIndex(existing)
        ordered_synced, result = [], MergeResult()
        matches = [None] * len(remote_list)
        is_web = self.document.type == KnowledgeType.WEB
        if self.source_authoritative or is_web:
            # Reserve every unchanged chunk before matching changed chunks by title. Otherwise
            # an inserted chunk under a repeated heading could consume an unchanged old chunk.
            for index, remote in enumerate(remote_list):
                paragraph = unmatched.match_hash(remote["source_hash"])
                if paragraph is not None:
                    matches[index] = paragraph
                    unmatched.remove(paragraph)
        if is_web:
            # Web keys contain heading text. A rename can still be identified by a
            # unique unchanged source body, even when local/visual edits changed it.
            source_bodies = defaultdict(list)
            remote_bodies = defaultdict(list)
            for paragraph in unmatched:
                content = (paragraph.source_snapshot or {}).get("content", paragraph.content)
                if content:
                    source_bodies[content].append(paragraph)
            for index, remote in enumerate(remote_list):
                if matches[index] is None and remote["content"]:
                    remote_bodies[remote["content"]].append(index)
            for content, indexes in remote_bodies.items():
                candidates = source_bodies.get(content, [])
                if len(indexes) == 1 and len(candidates) == 1:
                    matches[indexes[0]] = candidates[0]
                    unmatched.remove(candidates[0])
        for index, remote in enumerate(remote_list):
            if matches[index] is None:
                paragraph = self._match(remote, unmatched)
                if paragraph is not None:
                    matches[index] = paragraph
                    unmatched.remove(paragraph)

        unmatched = list(unmatched)
        if self.source_authoritative:
            preserve_incoming_image_files(
                [paragraph.id for paragraph in unmatched], self.document.knowledge_id, remote_list
            )
            self._handle_remote_deletes(unmatched, result)
        if self.source_authoritative or is_web:
            # Release changing keys together before a heading reorder swaps unique source keys.
            rekey_ids = [
                paragraph.id
                for remote, paragraph in zip(remote_list, matches)
                if paragraph is not None and paragraph.source_key != remote["source_key"]
            ]
            if is_web:
                # Missing Web chunks are retained, so release keys now used by a
                # different chunk after duplicate headings shift their occurrence.
                incoming_keys = {remote["source_key"] for remote in remote_list}
                rekey_ids.extend(p.id for p in unmatched if p.source_key in incoming_keys)
            if rekey_ids:
                Paragraph.objects.filter(document=self.document, id__in=rekey_ids).update(source_key="")
        child_length_changed = self._child_length_changed()
        for remote, paragraph in zip(remote_list, matches):
            if paragraph is None:
                paragraph = self._create(remote, result)
            else:
                self._merge_matched(paragraph, remote, result, child_length_changed=child_length_changed)
            ordered_synced.append(paragraph)
        if not self.source_authoritative:
            self._handle_remote_deletes(unmatched, result)
        self._reorder(ordered_synced, existing)
        self._sync_title_questions(ordered_synced)

        hashes = strategy_hashes(self.strategy)
        if (
            self.document.split_strategy_hash != hashes["split_strategy_hash"]
            or self.document.visual_strategy_hash != hashes["visual_strategy_hash"]
            or self.document.index_strategy_hash != hashes["index_strategy_hash"]
        ):
            active_paragraphs = Paragraph.objects.filter(document=self.document, is_active=True)
            if self.source_authoritative:
                active_paragraphs = active_paragraphs.filter(origin=ContentOrigin.SYNCED)
            already_scheduled = set(result.reembed_ids)
            for paragraph_id in active_paragraphs.values_list("id", flat=True):
                value = str(paragraph_id)
                if value not in already_scheduled:
                    result.updated_ids.append(value)
        self.document.doc_strategy = self.strategy
        self.document.source_hash = document_source_hash(remote_list)
        if is_web:
            # Use the same locally retained content as paragraph edits, including manual and disabled rows.
            self.document.char_length = (
                Paragraph.objects.filter(document=self.document)
                .exclude(local_state=LocalState.DELETED)
                .aggregate(total=Sum(Length("content"), default=0))["total"]
            )
        elif self.source_authoritative:
            self.document.char_length = sum(len(paragraph.content) for paragraph in ordered_synced)
        else:
            self.document.char_length = sum(len(item["content"]) for item in remote_list)
        self.document.sync_version += 1
        self.document.last_sync_time = timezone.now()
        for key, value in hashes.items():
            setattr(self.document, key, value)
        self.document.save(
            update_fields=[
                "doc_strategy",
                "source_hash",
                "char_length",
                "sync_version",
                "last_sync_time",
                "split_strategy_hash",
                "visual_strategy_hash",
                "index_strategy_hash",
                "update_time",
            ]
        )
        return result
