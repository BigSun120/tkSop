"""Pure, reversible edit decisions for one source media asset.

The decision model never touches the source file.  Deleted segments remain in
the ordered timeline with ``deleted=True`` so that a decision can be persisted
and later restored without reconstructing source media bytes.
"""

from dataclasses import dataclass, replace
import math
from typing import Any
from uuid import uuid4


class EditDecisionError(ValueError):
    """Raised when an edit would produce an invalid decision."""


def _number(value: object, label: str) -> float:
    if isinstance(value, bool):
        raise EditDecisionError(f"{label} must be a finite number")
    try:
        parsed = float(value)  # type: ignore[arg-type]
    except (TypeError, ValueError) as exc:
        raise EditDecisionError(f"{label} must be a finite number") from exc
    if not math.isfinite(parsed):
        raise EditDecisionError(f"{label} must be a finite number")
    return parsed


def _text(value: object, label: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise EditDecisionError(f"{label} cannot be empty")
    return value


@dataclass(frozen=True, slots=True)
class Segment:
    id: str
    start: float
    end: float
    deleted: bool = False

    def __post_init__(self) -> None:
        object.__setattr__(self, "id", _text(self.id, "segment id"))
        start = _number(self.start, "segment start")
        end = _number(self.end, "segment end")
        if start < 0:
            raise EditDecisionError("segment start cannot be negative")
        if end <= start:
            raise EditDecisionError("segment end must be greater than start")
        if not isinstance(self.deleted, bool):
            raise EditDecisionError("segment deleted flag must be boolean")
        object.__setattr__(self, "start", start)
        object.__setattr__(self, "end", end)

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "start": self.start,
            "end": self.end,
            "deleted": self.deleted,
        }


@dataclass(slots=True)
class EditDecision:
    source_asset_id: str
    source_duration: float
    segments: list[Segment]

    def __post_init__(self) -> None:
        self.source_asset_id = _text(self.source_asset_id, "source asset id")
        duration = _number(self.source_duration, "source duration")
        if duration <= 0:
            raise EditDecisionError("source duration must be greater than zero")
        self.source_duration = duration
        if not self.segments:
            raise EditDecisionError("segments cannot be empty")

        ids: set[str] = set()
        previous_end = 0.0
        for index, segment in enumerate(self.segments):
            if not isinstance(segment, Segment):
                raise EditDecisionError("segments must contain Segment values")
            if segment.id in ids:
                raise EditDecisionError(f"duplicate segment id: {segment.id}")
            ids.add(segment.id)
            if segment.end > duration:
                raise EditDecisionError("segment is outside source duration")
            if index and segment.start < previous_end:
                raise EditDecisionError("segments must be ordered and non-overlapping")
            previous_end = segment.end

        if not any(not segment.deleted for segment in self.segments):
            raise EditDecisionError("edit result cannot be empty")

    @classmethod
    def default(cls, source_asset_id: str, source_duration: float) -> "EditDecision":
        duration = _number(source_duration, "source duration")
        return cls(
            source_asset_id=source_asset_id,
            source_duration=duration,
            segments=[Segment(id="segment-1", start=0, end=duration)],
        )

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> "EditDecision":
        raw_segments = payload.get("segments")
        if not isinstance(raw_segments, list):
            raise EditDecisionError("segments must be a list")
        segments: list[Segment] = []
        for raw_segment in raw_segments:
            if not isinstance(raw_segment, dict):
                raise EditDecisionError("each segment must be an object")
            segments.append(
                Segment(
                    id=raw_segment.get("id"),
                    start=raw_segment.get("start"),
                    end=raw_segment.get("end"),
                    deleted=raw_segment.get("deleted", False),
                )
            )
        return cls(
            source_asset_id=payload.get("source_asset_id"),
            source_duration=payload.get("source_duration"),
            segments=segments,
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "source_asset_id": self.source_asset_id,
            "source_duration": self.source_duration,
            "segments": [segment.to_dict() for segment in self.segments],
        }

    def kept_time_ranges(self) -> list[tuple[float, float]]:
        return [
            (segment.start, segment.end)
            for segment in self.segments
            if not segment.deleted
        ]

    def split(self, time: float) -> "EditDecision":
        """Split the kept or deleted segment containing ``time``."""
        split_time = self._validate_time(time, "split time")
        for index, segment in enumerate(self.segments):
            if segment.start < split_time < segment.end:
                updated = self.segments[:index] + [
                    Segment(str(uuid4()), segment.start, split_time, segment.deleted),
                    Segment(str(uuid4()), split_time, segment.end, segment.deleted),
                ] + self.segments[index + 1 :]
                self.segments = updated
                return self
        raise EditDecisionError("split time must fall inside a segment")

    def split_at(self, time: float) -> "EditDecision":
        """Backward-compatible name for :meth:`split`."""
        return self.split(time)

    def delete(
        self,
        segment_id: str | None = None,
        start: float | None = None,
        end: float | None = None,
    ) -> "EditDecision":
        """Mark one segment or a time interval as deleted."""
        if segment_id is not None:
            if start is not None or end is not None:
                raise EditDecisionError("provide either segment_id or a time range")
            return self.delete_segment(segment_id)
        if start is None or end is None:
            raise EditDecisionError("provide either segment_id or both start and end")
        return self.delete_range(start, end)

    def delete_segment(self, segment_id: str) -> "EditDecision":
        if not isinstance(segment_id, str) or not segment_id:
            raise EditDecisionError("segment id cannot be empty")
        if not any(segment.id == segment_id for segment in self.segments):
            raise EditDecisionError(f"segment not found: {segment_id}")
        updated = [
            replace(segment, deleted=True) if segment.id == segment_id else segment
            for segment in self.segments
        ]
        self._replace_segments(updated)
        return self

    def delete_range(self, start: float, end: float) -> "EditDecision":
        range_start = self._validate_time(start, "range start")
        range_end = self._validate_time(end, "range end")
        if range_end <= range_start:
            raise EditDecisionError("delete range cannot be reversed or empty")

        updated = self._split_at_boundaries(self.segments, range_start, range_end)
        changed = False
        for index, segment in enumerate(updated):
            if segment.start >= range_start and segment.end <= range_end:
                if not segment.deleted:
                    changed = True
                updated[index] = replace(segment, deleted=True)
        if not changed:
            raise EditDecisionError("delete range does not include a kept segment")
        self._replace_segments(updated)
        return self

    def restore_default(self) -> "EditDecision":
        self.segments = [
            Segment(id="segment-1", start=0, end=self.source_duration, deleted=False)
        ]
        return self

    def _replace_segments(self, segments: list[Segment]) -> None:
        validated = type(self)(
            source_asset_id=self.source_asset_id,
            source_duration=self.source_duration,
            segments=segments,
        )
        self.segments = validated.segments

    def _split_at_boundaries(
        self, segments: list[Segment], first: float, second: float
    ) -> list[Segment]:
        updated = list(segments)
        for boundary in (first, second):
            if boundary <= 0 or boundary >= self.source_duration:
                continue
            for index, segment in enumerate(updated):
                if segment.start < boundary < segment.end:
                    updated = updated[:index] + [
                        Segment(str(uuid4()), segment.start, boundary, segment.deleted),
                        Segment(str(uuid4()), boundary, segment.end, segment.deleted),
                    ] + updated[index + 1 :]
                    break
        return updated

    def _validate_time(self, value: float, label: str) -> float:
        parsed = _number(value, label)
        if parsed < 0 or parsed > self.source_duration:
            raise EditDecisionError(
                f"{label} must be between 0 and {self.source_duration}"
            )
        return parsed
