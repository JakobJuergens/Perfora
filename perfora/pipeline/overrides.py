"""User corrections applied during source decoding and individual stages.

Overrides live in the pipeline context and round-trip with a session snapshot.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass(slots=True)
class NoteEdit:
    """A tagged correction to the assembled notes.

    Each edit refers to the original note order. Removing a note leaves
    later targets unchanged. Added notes get successive indices after the
    assembled notes. A ``("note", ref_id)`` in ``Overrides.resolved_reviews``
    accepts all flags for that index without changing the note's score.

    Parameters
    ----------
    op : str
        ``"add"``, ``"remove"`` or ``"move"``.
    ref_id : int or None
        Index before removals for ``"remove"`` or ``"move"``.
    lane : int or None
        Target lane for ``"add"`` or ``"move"``. Specifying the lane also
        confirms it, even when it matches the measured assignment.
    u_start_mm, u_end_mm : float or None
        New endpoints along ``u`` in mm. Changing only the endpoints keeps
        any lane ambiguity. The final length contributes to confidence.
    """

    op: str
    ref_id: int | None = None
    lane: int | None = None
    u_start_mm: float | None = None
    u_end_mm: float | None = None


@dataclass(slots=True)
class TextEdit:
    """A tagged correction to a detected/recognized text region.

    A nonempty transcription clears recognition reviews. Setting the scope
    clears a scope review and updates the links to notes. Changing the kind
    leaves both reviews and links alone.

    Parameters
    ----------
    op : str
        ``"set_text"``, ``"set_scope"``, ``"set_kind"``, ``"add"`` or
        ``"remove"``.
    ref_id : int or None
        Index before any removals in this edit list. Added regions take
        successive indices after the detected regions.
    text : str or None
        New string for ``"set_text"``/``"add"``.
    scope : str or None
        New :class:`~perfora.model.document.TextScope` *value* for
        ``"set_scope"``/``"add"``.
    kind : str or None
        New :class:`~perfora.model.document.TextKind` *value* for
        ``"set_kind"``/``"add"``.
    bbox_mm : tuple[float, float, float, float] or None
        ``(u0, v0, u1, v1)`` in mm on the scan for an ``"add"`` of a missed
        box. Lane curvature is applied only when linking the box to notes.
    """

    op: str
    ref_id: int | None = None
    text: str | None = None
    scope: str | None = None
    kind: str | None = None
    bbox_mm: tuple[float, float, float, float] | None = None


@dataclass(slots=True)
class Overrides:
    """All the user-supplied corrections a session may carry.

    For a scan, ``page_corners_px`` gives four ``(x, y)`` points in original
    pixels. ``orientation`` selects ``"auto"``, ``"as_is"`` or ``"rot90"``
    (90° clockwise). For video, ``roi_px`` gives ``(x, y, width, height)`` in
    frame pixels and ``travel`` selects ``"auto"``, ``"up"`` or ``"down"``.
    A value of ``None`` keeps the corresponding source constructor setting.

    ``lane_v0_mm`` fixes the centre of lane 0 on the cross axis ``v`` at
    ``u = 0``, in millimetres from the edge of the straightened roll.
    A value of ``0.0`` is valid. With ``None``, numbering starts at the
    first used lane. Set ``lane_pitch_mm`` to supply the spacing in mm
    and ``n_lanes`` to include silent lanes beyond the last used lane.

    Set ``lane_curvature=False`` to compare against the original grid.
    ``True`` enables the paper-edge check and ``None`` uses the config.

    Entries in ``resolved_reviews`` accept all flags for a note or text region.
    Use ``("note", ref_id)`` or ``("text", ref_id)`` with the same index as
    :class:`NoteEdit` or :class:`TextEdit`, respectively. Use ``("lane_model", 0)``
    to accept the measured pitch without changing the grid or its confidence.
    """

    # geometry / source
    page_corners_px: list[tuple[float, float]] | None = None
    orientation: str | None = None  # "auto" | "as_is" | "rot90"
    binarization_mode: str | None = None  # "bright_holes"|"dark_holes"|"adaptive"
    # lanes — skip or seed auto-detection
    lane_pitch_mm: float | None = None
    lane_v0_mm: float | None = None
    n_lanes: int | None = None
    # video
    roi_px: tuple[int, int, int, int] | None = None
    travel: str | None = None  # "auto" | "up" | "down"
    # content edits (applied after the relevant stage)
    note_edits: list[NoteEdit] = field(default_factory=list)
    text_edits: list[TextEdit] = field(default_factory=list)
    resolved_reviews: set[tuple[str, int]] = field(default_factory=set)

    # None uses Config.lane_curvature. True still requires a validated fit.
    lane_curvature: bool | None = None

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-serializable snapshot of these overrides."""
        return {
            "page_corners_px": (
                None
                if self.page_corners_px is None
                else [list(p) for p in self.page_corners_px]
            ),
            "orientation": self.orientation,
            "binarization_mode": self.binarization_mode,
            "lane_pitch_mm": self.lane_pitch_mm,
            "lane_v0_mm": self.lane_v0_mm,
            "n_lanes": self.n_lanes,
            "lane_curvature": self.lane_curvature,
            "roi_px": None if self.roi_px is None else list(self.roi_px),
            "travel": self.travel,
            "note_edits": [asdict(e) for e in self.note_edits],
            "text_edits": [asdict(e) for e in self.text_edits],
            "resolved_reviews": [list(t) for t in sorted(self.resolved_reviews)],
        }

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> Overrides:
        """Reconstruct :class:`Overrides` from :meth:`to_dict` output."""
        corners = d.get("page_corners_px")
        roi = d.get("roi_px")
        note_edits = [NoteEdit(**e) for e in d.get("note_edits", [])]
        text_edits: list[TextEdit] = []
        for e in d.get("text_edits", []):
            bb = e.get("bbox_mm")
            text_edits.append(
                TextEdit(
                    op=e["op"],
                    ref_id=e.get("ref_id"),
                    text=e.get("text"),
                    scope=e.get("scope"),
                    kind=e.get("kind"),
                    bbox_mm=(
                        None
                        if bb is None
                        else (float(bb[0]), float(bb[1]), float(bb[2]), float(bb[3]))
                    ),
                )
            )
        return cls(
            page_corners_px=(
                None
                if corners is None
                else [(float(p[0]), float(p[1])) for p in corners]
            ),
            orientation=d.get("orientation"),
            binarization_mode=d.get("binarization_mode"),
            lane_pitch_mm=d.get("lane_pitch_mm"),
            lane_v0_mm=d.get("lane_v0_mm"),
            n_lanes=d.get("n_lanes"),
            lane_curvature=d.get("lane_curvature"),
            roi_px=(
                None
                if roi is None
                else (int(roi[0]), int(roi[1]), int(roi[2]), int(roi[3]))
            ),
            travel=d.get("travel"),
            note_edits=note_edits,
            text_edits=text_edits,
            resolved_reviews={
                (str(t[0]), int(t[1])) for t in d.get("resolved_reviews", [])
            },
        )
