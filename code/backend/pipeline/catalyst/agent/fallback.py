from __future__ import annotations

from typing import Any

from catalyst.agent.events import _emit
from catalyst.agent.helpers import (
    _dedupe_actions,
    _dedupe_dicts,
    _empty_aggregate,
    _fallback_requirement,
    _fallback_screen_text,
    _is_identity_or_viewport_query,
    _is_select_or_open_command,
    _material_focus_ui_actions,
    _message_requires_tool,
    _open_material_action,
    _open_material_id,
    _refers_to_open_material,
)
from catalyst.agent.tool_exec import _assistant_response, _execute_tool
from catalyst.session_store import compact_session_context

EventCallback = Any


def _answer_open_material(
    controller: Any,
    *,
    session_id: str,
    message: str,
    current_workspace: dict[str, Any],
    material_id: str,
) -> dict[str, Any]:
    """Ground identity / open-material answers on live viewport — never candidate screening."""
    aggregate = _empty_aggregate()
    formula = str(current_workspace.get("formula_pretty") or "").strip()
    chemsys = str(current_workspace.get("chemsys") or "").strip()
    identity = _is_identity_or_viewport_query(message)

    # Always load workspace when possible so density/spacegroup answers are grounded.
    _execute_tool(
        controller,
        session_id,
        "get_material_workspace",
        {"material_id": material_id},
        aggregate,
    )
    workspace = {}
    if aggregate["tool_results"]:
        workspace = (aggregate["tool_results"][0].get("result") or {}).get("workspace") or {}
    summary = workspace.get("summary") or {}
    structure = workspace.get("structure") or {}
    symmetry = structure.get("symmetry") if isinstance(structure.get("symmetry"), dict) else {}
    formula = str(summary.get("formula_pretty") or formula or material_id)
    density = structure.get("density") or summary.get("density")
    spacegroup = (
        symmetry.get("symbol")
        or symmetry.get("space_group_symbol")
        or summary.get("spacegroup")
        or summary.get("space_group")
    )
    band_gap = summary.get("band_gap")

    if identity:
        bits = [f"You are looking at **{formula}** (`{material_id}`)"]
        if chemsys:
            bits.append(f"chemsys {chemsys}")
        text = ". ".join(bits) + " (live viewport)."
    else:
        facts = []
        if density is not None:
            try:
                facts.append(f"density {float(density):.2f} g/cm³")
            except (TypeError, ValueError):
                facts.append(f"density {density}")
        if spacegroup:
            facts.append(f"space group {spacegroup}")
        if band_gap is not None:
            try:
                facts.append(f"band gap {float(band_gap):.2f} eV")
            except (TypeError, ValueError):
                facts.append(f"band gap {band_gap}")
        if facts:
            text = f"**{formula}** (`{material_id}`): " + "; ".join(facts) + "."
        else:
            text = f"Loaded open material **{formula}** (`{material_id}`) from the local snapshot."

    return _assistant_response(
        controller,
        session_id=session_id,
        text=text,
        aggregate=aggregate,
        current_workspace=current_workspace,
        confidence="grounded",
    )


def run_local_agent_fallback(
    controller: Any,
    *,
    session_id: str,
    message: str,
    current_workspace: dict[str, Any] | None,
) -> dict[str, Any] | None:
    text = message.strip()
    lowered = text.lower()
    open_mid = _open_material_id(current_workspace)
    aggregate = _empty_aggregate()
    wants_select = any(term in lowered for term in {"select", "open", "show", "highlight", "locate", "zoom", "load", "view"})
    # Do NOT treat bare "material" as find — that stole identity answers (CdS screener).
    wants_find = any(term in lowered for term in {"find", "screen", "recommend", "rank", "candidate", "candidates"})
    if "material" in lowered and any(
        t in lowered for t in ("find", "screen", "recommend", "search", "suggest", "pick", "need", "list")
    ):
        wants_find = True
    explicit_material = controller._resolve_material_reference(text)

    # "open cds structure" — resolve + select BEFORE sticky open-material path.
    if explicit_material and (wants_select or _is_select_or_open_command(text)) and not wants_find:
        _execute_tool(
            controller,
            session_id,
            "select_material",
            {"material_id": explicit_material, "open_inspector": True},
            aggregate,
        )
        workspace = (aggregate["tool_results"][0]["result"].get("workspace") if aggregate["tool_results"] else None) or {}
        summary = (workspace.get("summary") if isinstance(workspace, dict) else None) or {}
        formula = summary.get("formula_pretty") or explicit_material
        return _assistant_response(
            controller,
            session_id=session_id,
            text=f"Opened **{formula}** (`{explicit_material}`) in the structure viewer.",
            aggregate=aggregate,
            current_workspace=current_workspace,
            confidence="grounded",
        )

    # Viewport / identity / "this material" — answer from open material, never screen.
    if open_mid and current_workspace and (
        _is_identity_or_viewport_query(text) or _refers_to_open_material(text, current_workspace)
    ):
        # Discovery phrasing still wins when user clearly wants candidates.
        discovery = any(t in lowered for t in ("find", "screen", "recommend", "rank", "candidates", "search for"))
        if not discovery and not _is_select_or_open_command(text):
            return _answer_open_material(
                controller,
                session_id=session_id,
                message=text,
                current_workspace=current_workspace,
                material_id=open_mid,
            )

    if not _message_requires_tool(text, current_workspace):
        # Still allow open-material property answers when require_tool was relaxed for identity.
        if open_mid and current_workspace and _is_identity_or_viewport_query(text):
            return _answer_open_material(
                controller,
                session_id=session_id,
                message=text,
                current_workspace=current_workspace,
                material_id=open_mid,
            )
        return None

    if explicit_material and not wants_find:
        _execute_tool(
            controller,
            session_id,
            "select_material" if wants_select else "get_material_workspace",
            {"material_id": explicit_material, "open_inspector": True},
            aggregate,
        )
        workspace = (aggregate["tool_results"][0]["result"].get("workspace") if aggregate["tool_results"] else None) or {}
        summary = workspace.get("summary") or {}
        formula = summary.get("formula_pretty") or explicit_material
        return _assistant_response(
            controller,
            session_id=session_id,
            text=f"Loaded **{formula}** (`{explicit_material}`) from the local snapshot.",
            aggregate=aggregate,
            current_workspace=current_workspace,
            confidence="grounded",
        )

    if wants_find:
        requirement = _fallback_requirement(text)
        _execute_tool(
            controller,
            session_id,
            "screen_candidates",
            {"requirement": requirement, "limit": 8, "include_research_candidates": False},
            aggregate,
        )
        candidates = aggregate["candidate_results"] or []
        selected = candidates[0] if candidates else None
        if selected and wants_select:
            _execute_tool(
                controller,
                session_id,
                "select_material",
                {"material_id": selected.get("material_id"), "open_inspector": True},
                aggregate,
            )
        return _assistant_response(
            controller,
            session_id=session_id,
            text=_fallback_screen_text(text, selected, selected_is_open=bool(selected and wants_select)),
            aggregate=aggregate,
            current_workspace=current_workspace,
            confidence="grounded" if selected else "partial",
        )

    if open_mid and current_workspace and any(
        term in lowered.split() for term in {"it", "this", "that", "current", "selected", "open"}
    ):
        return _answer_open_material(
            controller,
            session_id=session_id,
            message=text,
            current_workspace=current_workspace,
            material_id=open_mid,
        )

    return None


def should_use_local_agent_fast_path(message: str) -> bool:
    text = message.lower()
    application_terms = {"spacecraft", "space craft", "aerospace", "thermal protection"}
    action_terms = {"find", "screen", "recommend", "select", "open", "show", "highlight", "locate"}
    return any(term in text for term in application_terms) and any(term in text for term in action_terms)


