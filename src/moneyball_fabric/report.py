"""Deterministic Dark-First Power BI report.json for the 8-page showcase."""

from __future__ import annotations

import base64
import inspect
import json
import uuid
from pathlib import Path
from typing import Any

from moneyball_fabric.config import BRAND, SHOWCASE_REPORT_PAGES

PAGE_WIDTH = 1280
PAGE_HEIGHT = 720


def _uid(seed: str) -> str:
    return uuid.uuid5(uuid.NAMESPACE_URL, f"moneyball-fabric:{seed}").hex[:20]


def _col(entity: str, prop: str) -> dict[str, Any]:
    return {"Column": {"Expression": {"SourceRef": {"Entity": entity}}, "Property": prop}}


def make_filter(entity: str, prop: str, val_literal: str, *, seed: str) -> dict[str, Any]:
    return {
        "name": _uid(f"filter:{seed}"),
        "expression": _col(entity, prop),
        "filter": {
            "Version": 2,
            "From": [{"Name": "f", "Entity": entity, "Type": 0}],
            "Where": [
                {
                    "Condition": {
                        "In": {
                            "Expressions": [
                                {"Column": {"Expression": {"SourceRef": {"Source": "f"}}, "Property": prop}}
                            ],
                            "Values": [[{"Literal": {"Value": val_literal}}]],
                        }
                    }
                }
            ],
        },
        "type": "Categorical",
        "howCreated": 1,
    }


def make_bool_filter(entity: str, prop: str, value: bool, *, seed: str) -> dict[str, Any]:
    return make_filter(entity, prop, "true" if value else "false", seed=seed)


def _card(x: int, y: int, w: int, h: int, entity: str, measure_name: str, *, seed: str) -> dict[str, Any]:
    qref = f"{entity}.{measure_name}"
    cfg = {
        "name": _uid(f"card:{seed}"),
        "layouts": [{"id": 0, "position": {"x": x, "y": y, "z": 1000, "width": w, "height": h, "tabOrder": 1000}}],
        "singleVisual": {
            "visualType": "card",
            "projections": {"Values": [{"queryRef": qref}]},
            "prototypeQuery": {
                "Version": 2,
                "From": [{"Name": "m", "Entity": entity, "Type": 0}],
                "Select": [
                    {
                        "Measure": {"Expression": {"SourceRef": {"Source": "m"}}, "Property": measure_name},
                        "Name": qref,
                        "NativeReferenceName": measure_name,
                    }
                ],
            },
            "drillFilterOtherVisuals": True,
        },
    }
    return {"x": x, "y": y, "z": 1000, "width": w, "height": h, "config": json.dumps(cfg), "filters": "[]"}


def _bar(
    x: int,
    y: int,
    w: int,
    h: int,
    cat_entity: str,
    cat_col: str,
    measures: list[tuple[str, str]],
    title: str,
    *,
    seed: str,
    filters: list | None = None,
    cat_label: str | None = None,
) -> dict[str, Any]:
    aliases: dict[str, str] = {}
    from_list: list[dict[str, Any]] = []

    def alias(ent: str) -> str:
        if ent not in aliases:
            aliases[ent] = f"t{len(aliases)}"
            from_list.append({"Name": aliases[ent], "Entity": ent, "Type": 0})
        return aliases[ent]

    ca = alias(cat_entity)
    cat_qref = f"{cat_entity}.{cat_col}"
    selects = [{"Column": {"Expression": {"SourceRef": {"Source": ca}}, "Property": cat_col}, "Name": cat_qref}]
    y_proj = []
    for me, mn in measures:
        ma = alias(me)
        mq = f"{me}.{mn}"
        y_proj.append({"queryRef": mq})
        selects.append({"Measure": {"Expression": {"SourceRef": {"Source": ma}}, "Property": mn}, "Name": mq})
    sort_e, sort_m = measures[0]
    cfg = {
        "name": _uid(f"bar:{seed}"),
        "layouts": [{"id": 0, "position": {"x": x, "y": y, "z": 2000, "width": w, "height": h, "tabOrder": 2000}}],
        "singleVisual": {
            "visualType": "clusteredBarChart",
            "projections": {"Category": [{"queryRef": cat_qref, "active": True}], "Y": y_proj},
            "prototypeQuery": {
                "Version": 2,
                "From": from_list,
                "Select": selects,
                "OrderBy": [
                    {
                        "Direction": 2,
                        "Expression": {
                            "Measure": {"Expression": {"SourceRef": {"Source": aliases[sort_e]}}, "Property": sort_m}
                        },
                    }
                ],
            },
            "drillFilterOtherVisuals": True,
            "vcObjects": {
                "title": [
                    {
                        "properties": {
                            "show": {"expr": {"Literal": {"Value": "true"}}},
                            "text": {"expr": {"Literal": {"Value": f"'{title}'"}}},
                        }
                    }
                ]
            },
        },
    }
    if cat_label:
        cfg["singleVisual"]["columnProperties"] = {cat_qref: {"displayName": cat_label}}
    return {
        "x": x,
        "y": y,
        "z": 2000,
        "width": w,
        "height": h,
        "config": json.dumps(cfg),
        "filters": json.dumps(filters or []),
    }


def _line(
    x: int,
    y: int,
    w: int,
    h: int,
    cat_entity: str,
    cat_col: str,
    measures: list[tuple[str, str]],
    title: str,
    *,
    seed: str,
) -> dict[str, Any]:
    visual = _bar(x, y, w, h, cat_entity, cat_col, measures, title, seed=seed)
    cfg = json.loads(visual["config"])
    cfg["singleVisual"]["visualType"] = "lineChart"
    visual["config"] = json.dumps(cfg)
    return visual


def _scatter(
    x: int,
    y: int,
    w: int,
    h: int,
    x_entity: str,
    x_col: str,
    y_entity: str,
    y_col: str,
    title: str,
    *,
    seed: str,
    legend_entity: str | None = None,
    legend_col: str | None = None,
    x_kind: str = "meas",
    y_kind: str = "meas",
) -> dict[str, Any]:
    aliases: dict[str, str] = {}
    from_list: list[dict[str, Any]] = []

    def alias(ent: str) -> str:
        if ent not in aliases:
            aliases[ent] = f"t{len(aliases)}"
            from_list.append({"Name": aliases[ent], "Entity": ent, "Type": 0})
        return aliases[ent]

    def select(kind: str, ent: str, col: str) -> tuple[str, dict[str, Any]]:
        a = alias(ent)
        qref = f"{ent}.{col}"
        if kind == "meas":
            node = {"Measure": {"Expression": {"SourceRef": {"Source": a}}, "Property": col}, "Name": qref}
        else:
            node = {"Column": {"Expression": {"SourceRef": {"Source": a}}, "Property": col}, "Name": qref}
        return qref, node

    x_q, x_sel = select(x_kind, x_entity, x_col)
    y_q, y_sel = select(y_kind, y_entity, y_col)
    projections = {"X": [{"queryRef": x_q}], "Y": [{"queryRef": y_q}]}
    selects = [x_sel, y_sel]
    if legend_entity and legend_col:
        lq, lsel = select("col", legend_entity, legend_col)
        projections["Series"] = [{"queryRef": lq, "active": True}]
        selects.append(lsel)
    cfg = {
        "name": _uid(f"scatter:{seed}"),
        "layouts": [{"id": 0, "position": {"x": x, "y": y, "z": 2500, "width": w, "height": h, "tabOrder": 2500}}],
        "singleVisual": {
            "visualType": "scatterChart",
            "projections": projections,
            "prototypeQuery": {"Version": 2, "From": from_list, "Select": selects},
            "drillFilterOtherVisuals": True,
            "vcObjects": {
                "title": [
                    {
                        "properties": {
                            "show": {"expr": {"Literal": {"Value": "true"}}},
                            "text": {"expr": {"Literal": {"Value": f"'{title}'"}}},
                        }
                    }
                ]
            },
        },
    }
    return {"x": x, "y": y, "z": 2500, "width": w, "height": h, "config": json.dumps(cfg), "filters": "[]"}


def _table(
    x: int,
    y: int,
    w: int,
    h: int,
    items: list[tuple[str, str, str, str]],
    title: str,
    *,
    seed: str,
    sort_idx: int | None = None,
    filters: list | None = None,
) -> dict[str, Any]:
    aliases: dict[str, str] = {}
    from_list: list[dict[str, Any]] = []

    def alias(ent: str) -> str:
        if ent not in aliases:
            aliases[ent] = f"t{len(aliases)}"
            from_list.append({"Name": aliases[ent], "Entity": ent, "Type": 0})
        return aliases[ent]

    selects = []
    proj = []
    for kind, ent, name, label in items:
        a = alias(ent)
        qref = f"{ent}.{name}"
        proj.append({"queryRef": qref})
        if kind == "col":
            selects.append(
                {
                    "Column": {"Expression": {"SourceRef": {"Source": a}}, "Property": name},
                    "Name": qref,
                    "NativeReferenceName": label,
                }
            )
        else:
            selects.append(
                {
                    "Measure": {"Expression": {"SourceRef": {"Source": a}}, "Property": name},
                    "Name": qref,
                    "NativeReferenceName": label,
                }
            )
    order_by = []
    if sort_idx is not None:
        sk, se, sn, _ = items[sort_idx]
        sa = aliases[se]
        expr = (
            {"Measure": {"Expression": {"SourceRef": {"Source": sa}}, "Property": sn}}
            if sk == "meas"
            else {"Column": {"Expression": {"SourceRef": {"Source": sa}}, "Property": sn}}
        )
        order_by = [{"Direction": 2, "Expression": expr}]
    pq: dict[str, Any] = {"Version": 2, "From": from_list, "Select": selects}
    if order_by:
        pq["OrderBy"] = order_by
    cfg = {
        "name": _uid(f"table:{seed}"),
        "layouts": [{"id": 0, "position": {"x": x, "y": y, "z": 3000, "width": w, "height": h, "tabOrder": 3000}}],
        "singleVisual": {
            "visualType": "tableEx",
            "projections": {"Values": proj},
            "prototypeQuery": pq,
            "drillFilterOtherVisuals": True,
            "vcObjects": {
                "title": [
                    {
                        "properties": {
                            "show": {"expr": {"Literal": {"Value": "true"}}},
                            "text": {"expr": {"Literal": {"Value": f"'{title}'"}}},
                        }
                    }
                ]
            },
            "columnProperties": {f"{ent}.{name}": {"displayName": label} for _k, ent, name, label in items},
        },
    }
    return {
        "x": x,
        "y": y,
        "z": 3000,
        "width": w,
        "height": h,
        "config": json.dumps(cfg),
        "filters": json.dumps(filters or []),
    }


def _slicer(x: int, y: int, w: int, h: int, entity: str, col: str, title: str, *, seed: str) -> dict[str, Any]:
    qref = f"{entity}.{col}"
    cfg = {
        "name": _uid(f"slicer:{seed}"),
        "layouts": [{"id": 0, "position": {"x": x, "y": y, "z": 500, "width": w, "height": h, "tabOrder": 500}}],
        "singleVisual": {
            "visualType": "slicer",
            "projections": {"Values": [{"queryRef": qref, "active": True}]},
            "prototypeQuery": {
                "Version": 2,
                "From": [{"Name": "s", "Entity": entity, "Type": 0}],
                "Select": [{"Column": {"Expression": {"SourceRef": {"Source": "s"}}, "Property": col}, "Name": qref}],
            },
            "drillFilterOtherVisuals": True,
            "objects": {"data": [{"properties": {"mode": {"expr": {"Literal": {"Value": "'Dropdown'"}}}}}]},
            "vcObjects": {
                "title": [
                    {
                        "properties": {
                            "show": {"expr": {"Literal": {"Value": "true"}}},
                            "text": {"expr": {"Literal": {"Value": f"'{title}'"}}},
                        }
                    }
                ]
            },
        },
    }
    return {"x": x, "y": y, "z": 500, "width": w, "height": h, "config": json.dumps(cfg), "filters": "[]"}


def _section(ordinal: int, display_name: str, visuals: list[dict[str, Any]], page_filters: list | None = None) -> dict:
    return {
        "name": f"ReportSection{_uid(f'section:{ordinal}:{display_name}')}",
        "displayName": display_name,
        "filters": json.dumps(page_filters or []),
        "ordinal": ordinal,
        "visualContainers": visuals,
        "config": "{}",
        "displayOption": 1,
        "width": PAGE_WIDTH,
        "height": PAGE_HEIGHT,
    }


def dark_first_theme() -> dict[str, Any]:
    return {
        "name": "Moneyball Dark First",
        "dataColors": [
            BRAND["teal"],
            BRAND["coral"],
            BRAND["gold"],
            BRAND["surface_2"],
            BRAND["muted"],
            BRAND["surface_1"],
            BRAND["text"],
            BRAND["surface_0"],
        ],
        "foreground": BRAND["text"],
        "foregroundNeutralSecondary": BRAND["muted"],
        "background": BRAND["background"],
        "backgroundLight": BRAND["surface_1"],
        "backgroundNeutral": BRAND["surface_0"],
        "tableAccent": BRAND["teal"],
        "good": BRAND["teal"],
        "neutral": BRAND["gold"],
        "bad": BRAND["coral"],
        "visualStyles": {
            "*": {
                "*": {
                    "background": [{"color": {"solid": {"color": BRAND["surface_0"]}}, "transparency": 0}],
                    "border": [{"show": True, "color": {"solid": {"color": BRAND["surface_2"]}}}],
                }
            },
            "page": {
                "*": {
                    "background": [{"color": {"solid": {"color": BRAND["background"]}}, "transparency": 0}],
                    "outspace": [{"color": {"solid": {"color": BRAND["surface_0"]}}}],
                }
            },
        },
    }


THEME_CANDIDATES: tuple[Path, ...] = (
    Path("/workspace/emil-dark-first-theme.json"),
    Path("/lakehouse/default/Files/emil-dark-first-theme.json"),
    Path("/lakehouse/default/Files/moneyball-fabric/powerbi/theme/emil-dark-first-theme.json"),
)


def repo_theme_path(repo_root: Path | None = None) -> Path:
    if repo_root is not None:
        return Path(repo_root) / "powerbi" / "theme" / "emil-dark-first-theme.json"
    return Path(__file__).resolve().parents[2] / "powerbi" / "theme" / "emil-dark-first-theme.json"


def load_dark_first_theme(repo_root: Path | str | None = None) -> tuple[dict[str, Any], Path | None]:
    """Prefer the live workspace theme file, then the repo copy, then the generated fallback."""
    root = Path(repo_root) if repo_root is not None else None
    candidates = list(THEME_CANDIDATES)
    candidates.append(repo_theme_path(root))
    seen: set[str] = set()
    for path in candidates:
        key = str(path)
        if key in seen:
            continue
        seen.add(key)
        if not path.exists():
            continue
        payload = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(payload, dict) and payload:
            return payload, path
    return dark_first_theme(), None


CUSTOM_THEME_FILE = "emil-dark-first-theme.json"
REGISTERED_THEME_ITEM_PATH = CUSTOM_THEME_FILE
REGISTERED_THEME_DEFINITION_PATH = f"StaticResources/RegisteredResources/{CUSTOM_THEME_FILE}"
THEME_DEFINITION_PATHS: tuple[str, ...] = (
    REGISTERED_THEME_DEFINITION_PATH,
    "StaticResources/SharedResources/BaseThemes/Theme.json",
    "StaticResources/SharedResources/BaseThemes/emil-dark-first-theme.json",
)


def attach_theme_to_reportjson(report_json: dict[str, Any], theme: dict[str, Any]) -> dict[str, Any]:
    """Stamp Dark-First onto report.json so definition updates keep the custom theme."""
    payload = json.loads(json.dumps(report_json))
    theme_name = str(theme.get("name") or "Emil Dark First")
    try:
        cfg = json.loads(payload.get("config") or "{}")
    except json.JSONDecodeError:
        cfg = {}
    if not isinstance(cfg, dict):
        cfg = {}
    existing = cfg.get("themeCollection") if isinstance(cfg.get("themeCollection"), dict) else {}
    base = existing.get("baseTheme") if isinstance(existing.get("baseTheme"), dict) else {
        "name": "CY24SU06",
        "version": "5.55",
        "type": 2,
    }
    cfg["themeCollection"] = {
        "baseTheme": base,
        "customTheme": {"name": CUSTOM_THEME_FILE, "version": "5.55", "type": 2},
        "customThemeName": theme_name,
    }
    payload["config"] = json.dumps(cfg)
    packages = list(payload.get("resourcePackages") or [])
    has_registered = False
    for package in packages:
        resource = package.get("resourcePackage") if isinstance(package, dict) else None
        if not isinstance(resource, dict):
            continue
        if str(resource.get("name") or "") != "RegisteredResources":
            continue
        has_registered = True
        items = list(resource.get("items") or [])
        fixed_items = []
        seen_theme = False
        for item in items:
            if not isinstance(item, dict):
                fixed_items.append(item)
                continue
            name = str(item.get("name") or "")
            path = str(item.get("path") or "").replace("\\", "/")
            is_theme = name == CUSTOM_THEME_FILE or path.endswith(CUSTOM_THEME_FILE)
            if is_theme:
                item = {
                    **item,
                    "name": CUSTOM_THEME_FILE,
                    "path": REGISTERED_THEME_ITEM_PATH,
                    "type": item.get("type") or 201,
                }
                if seen_theme:
                    continue
                seen_theme = True
            fixed_items.append(item)
        if not seen_theme:
            fixed_items.append(
                {
                    "name": CUSTOM_THEME_FILE,
                    "path": REGISTERED_THEME_ITEM_PATH,
                    "type": 201,
                }
            )
        resource["items"] = fixed_items
        break
    if not has_registered:
        packages.append(
            {
                "resourcePackage": {
                    "disabled": False,
                    "items": [
                        {
                            "name": CUSTOM_THEME_FILE,
                            "path": REGISTERED_THEME_ITEM_PATH,
                            "type": 201,
                        }
                    ],
                    "name": "RegisteredResources",
                    "type": 1,
                }
            }
        )
    payload["resourcePackages"] = packages
    return payload


def _theme_success(notes: list[str], theme: dict[str, Any], theme_path: Path | None, method: str) -> dict[str, Any]:
    notes.append(method)
    return {
        "theme_applied": True,
        "theme_name": theme.get("name"),
        "theme_path": str(theme_path) if theme_path else None,
        "theme_notes": notes,
        "theme_method": method,
    }


def _call_theme_fn(fn: Any, attempts: list[dict[str, Any]], notes: list[str], label: str) -> bool:
    for kwargs in attempts:
        try:
            fn(**kwargs)
            notes.append(f"{label} applied with {sorted(kwargs)}")
            return True
        except TypeError as exc:
            notes.append(f"{label} signature {sorted(kwargs)}: {exc}")
        except Exception as exc:
            notes.append(f"{label} {type(exc).__name__}: {exc}")
    return False


def _theme_kw_attempts(
    *,
    report: str,
    workspace: str,
    theme: dict[str, Any],
    theme_path: Path | None,
    report_json: dict[str, Any] | None = None,
    extra: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    attempts: list[dict[str, Any]] = []
    base = {"report": report, "workspace": workspace}
    if extra:
        base = {**base, **extra}
    if theme_path is not None:
        path = str(theme_path)
        attempts.append({**base, "theme_file_path": path})
        attempts.append({**base, "file_path": path})
        attempts.append({**base, "theme_path": path})
        attempts.append({**base, "path": path})
    attempts.append({**base, "theme_json": theme})
    attempts.append({**base, "theme": theme})
    if report_json is not None:
        attempts.append({**base, "report_json": report_json, "theme_json": theme})
        attempts.append({**base, "report_json": report_json, "theme": theme})
    return attempts


def _iter_theme_callables(*modules: Any) -> list[tuple[str, Any]]:
    found: list[tuple[str, Any]] = []
    seen: set[int] = set()
    for mod in modules:
        if mod is None:
            continue
        for name in dir(mod):
            lname = name.lower()
            if "theme" not in lname:
                continue
            if not any(tok in lname for tok in ("apply", "set", "update", "upload", "put", "patch", "import")):
                continue
            obj = getattr(mod, name, None)
            if not callable(obj) or id(obj) in seen:
                continue
            seen.add(id(obj))
            found.append((f"{getattr(mod, '__name__', type(mod).__name__)}.{name}", obj))
        wrapper_cls = getattr(mod, "ReportWrapper", None)
        if wrapper_cls is None or not inspect.isclass(wrapper_cls):
            continue
        for name in dir(wrapper_cls):
            lname = name.lower()
            if "theme" not in lname or name.startswith("_"):
                continue
            if not any(tok in lname for tok in ("apply", "set", "update", "upload", "put", "patch", "import")):
                continue
            obj = getattr(wrapper_cls, name, None)
            if not callable(obj) or id(obj) in seen:
                continue
            seen.add(id(obj))
            found.append((f"ReportWrapper.{name}", obj))
    return found


def _b64_json(payload: dict[str, Any] | str) -> str:
    raw = payload if isinstance(payload, str) else json.dumps(payload, ensure_ascii=False)
    return base64.b64encode(raw.encode("utf-8")).decode("ascii")


def _decode_part_payload(payload: Any) -> str:
    if payload is None:
        return ""
    if isinstance(payload, bytes):
        return payload.decode("utf-8", errors="replace")
    text = str(payload)
    try:
        return base64.b64decode(text).decode("utf-8")
    except Exception:
        return text


def _definition_parts(defn: Any) -> list[dict[str, Any]] | None:
    if defn is None:
        return None
    if isinstance(defn, dict):
        inner = defn.get("definition") if isinstance(defn.get("definition"), dict) else defn
        parts = inner.get("parts") if isinstance(inner, dict) else None
        if isinstance(parts, list):
            return [dict(part) for part in parts if isinstance(part, dict)]
        return None
    if hasattr(defn, "iterrows"):
        rows: list[dict[str, Any]] = []
        for _, row in defn.iterrows():
            data = dict(row)
            path = data.get("path") or data.get("Path")
            payload = data.get("payload") or data.get("Payload")
            if path:
                rows.append(
                    {
                        "path": str(path),
                        "payload": payload,
                        "payloadType": data.get("payloadType") or data.get("PayloadType") or "InlineBase64",
                    }
                )
        return rows
    return None


def _upsert_theme_parts(
    parts: list[dict[str, Any]],
    theme: dict[str, Any],
    report_json: dict[str, Any] | None,
) -> list[dict[str, Any]]:
    stamped = attach_theme_to_reportjson(report_json, theme) if report_json is not None else None
    encoded_theme = _b64_json(theme)
    by_path = {str(part.get("path") or ""): dict(part) for part in parts}
    doubled = "StaticResources/RegisteredResources/RegisteredResources/"
    for stale in [key for key in by_path if doubled in key.replace("\\", "/")]:
        by_path.pop(stale, None)
    for path in THEME_DEFINITION_PATHS:
        by_path[path] = {
            "path": path,
            "payload": encoded_theme,
            "payloadType": "InlineBase64",
        }
    if stamped is not None:
        encoded_report = _b64_json(stamped)
        for key in ("report.json", "definition/report.json"):
            if key in by_path or key == "report.json":
                by_path[key] = {
                    "path": key if key in by_path else "report.json",
                    "payload": encoded_report,
                    "payloadType": "InlineBase64",
                }
                break
        if "report.json" not in by_path:
            by_path["report.json"] = {
                "path": "report.json",
                "payload": encoded_report,
                "payloadType": "InlineBase64",
            }
    else:
        for key, part in list(by_path.items()):
            if str(part.get("path") or "").endswith("report.json"):
                try:
                    current = json.loads(_decode_part_payload(part.get("payload")))
                except Exception:
                    continue
                if isinstance(current, dict):
                    stamped_part = attach_theme_to_reportjson(current, theme)
                    by_path[key] = {
                        "path": part.get("path"),
                        "payload": _b64_json(stamped_part),
                        "payloadType": "InlineBase64",
                    }
    return list(by_path.values())


def _try_update_definition(
    fn: Any,
    *,
    report: str,
    workspace: str,
    parts: list[dict[str, Any]],
    notes: list[str],
    label: str,
) -> bool:
    definition = {"parts": parts}
    attempts = [
        {"report": report, "workspace": workspace, "definition": definition},
        {"item": report, "workspace": workspace, "definition": definition, "type": "Report"},
        {"name": report, "workspace": workspace, "definition": definition, "type": "Report"},
        {"report": report, "workspace": workspace, "parts": parts},
        {
            "report": report,
            "workspace": workspace,
            "definition": definition,
            "update_metadata": True,
        },
    ]
    return _call_theme_fn(fn, attempts, notes, label)


def _try_get_definition(fn: Any, report: str, workspace: str, notes: list[str], label: str) -> Any:
    attempts = [
        {"report": report, "workspace": workspace},
        {"item": report, "workspace": workspace, "type": "Report"},
        {"name": report, "workspace": workspace, "type": "Report"},
        {"report": report, "workspace": workspace, "type": "Report"},
    ]
    for kwargs in attempts:
        try:
            return fn(**kwargs)
        except TypeError as exc:
            notes.append(f"{label} get signature {sorted(kwargs)}: {exc}")
        except Exception as exc:
            notes.append(f"{label} get {type(exc).__name__}: {exc}")
            return None
    return None


def _patch_report_definition_theme(
    modules: list[Any],
    *,
    report: str,
    workspace: str,
    theme: dict[str, Any],
    report_json: dict[str, Any] | None,
    notes: list[str],
) -> bool:
    getters: list[tuple[str, Any]] = []
    setters: list[tuple[str, Any]] = []
    for mod in modules:
        if mod is None:
            continue
        prefix = getattr(mod, "__name__", type(mod).__name__)
        for name in dir(mod):
            obj = getattr(mod, name, None)
            if not callable(obj):
                continue
            lname = name.lower()
            if "definition" not in lname:
                continue
            if lname.startswith("get") or lname.startswith("list") or "download" in lname:
                getters.append((f"{prefix}.{name}", obj))
            if lname.startswith("update") or lname.startswith("set") or "upload" in lname:
                setters.append((f"{prefix}.{name}", obj))
    parts: list[dict[str, Any]] | None = None
    for label, fn in getters:
        defn = _try_get_definition(fn, report, workspace, notes, label)
        parts = _definition_parts(defn)
        if parts:
            notes.append(f"{label} returned {len(parts)} parts")
            break
    if parts is None:
        if report_json is None:
            notes.append("definition parts unavailable")
            return False
        parts = [{"path": "report.json", "payload": _b64_json(report_json), "payloadType": "InlineBase64"}]
    updated = _upsert_theme_parts(parts, theme, report_json)
    for label, fn in setters:
        if _try_update_definition(
            fn, report=report, workspace=workspace, parts=updated, notes=notes, label=label
        ):
            return True
    return False


def _recreate_report_with_theme(
    sl_report: Any,
    labs: Any | None,
    fabric: Any | None,
    *,
    report: str,
    dataset: str,
    workspace: str,
    report_json: dict[str, Any],
    theme: dict[str, Any],
    notes: list[str],
) -> bool:
    stamped = attach_theme_to_reportjson(report_json, theme)
    deleted = False
    for mod, name in (
        (sl_report, "delete_report"),
        (labs, "delete_report"),
        (fabric, "delete_item"),
        (fabric, "delete_report"),
    ):
        fn = getattr(mod, name, None) if mod is not None else None
        if not callable(fn):
            continue
        attempts = [
            {"report": report, "workspace": workspace},
            {"item": report, "workspace": workspace, "type": "Report"},
            {"name": report, "workspace": workspace},
        ]
        if _call_theme_fn(fn, attempts, notes, f"{name}"):
            deleted = True
            break
    create = getattr(sl_report, "create_report_from_reportjson", None)
    if not callable(create):
        notes.append("create_report_from_reportjson is not available")
        return False
    attempts = [
        {
            "report": report,
            "dataset": dataset,
            "report_json": stamped,
            "theme_json": theme,
            "workspace": workspace,
        }
    ]
    if _call_theme_fn(create, attempts, notes, "create_report_from_reportjson"):
        return True
    if deleted:
        notes.append("report deleted but recreate failed")
    return False


def apply_dark_first_theme(
    sl_report: Any,
    *,
    report: str,
    workspace: str,
    theme: dict[str, Any],
    theme_path: Path | None = None,
    report_json: dict[str, Any] | None = None,
    dataset: str | None = None,
    fabric: Any | None = None,
    labs: Any | None = None,
) -> dict[str, Any]:
    """Apply Dark-First through whichever report APIs this Fabric runtime exposes.

    ``sempy_labs.report.apply_report_theme`` is missing on some trial runtimes, and
    ``update_report_from_reportjson`` resets the theme. Success is only reported when
    a real apply/create/definition call succeeded.
    """
    notes: list[str] = []
    if not isinstance(theme, dict) or not theme:
        return {
            "theme_applied": False,
            "theme_name": None,
            "theme_path": str(theme_path) if theme_path else None,
            "theme_notes": ["theme payload is empty"],
        }
    stamped = attach_theme_to_reportjson(report_json, theme) if report_json is not None else None
    modules = [sl_report, labs, fabric]
    attempts = _theme_kw_attempts(
        report=report,
        workspace=workspace,
        theme=theme,
        theme_path=theme_path,
        report_json=stamped,
    )

    apply_fn = getattr(sl_report, "apply_report_theme", None)
    if callable(apply_fn):
        if _call_theme_fn(apply_fn, attempts, notes, "apply_report_theme"):
            return _theme_success(notes, theme, theme_path, "apply_report_theme")
    else:
        notes.append("apply_report_theme is not available")

    wrapper_cls = getattr(sl_report, "ReportWrapper", None)
    wrapper = None
    if inspect.isclass(wrapper_cls):
        for kwargs in (
            {"report": report, "workspace": workspace},
            {"dataset": report, "workspace": workspace},
        ):
            try:
                wrapper = wrapper_cls(**kwargs)
                notes.append(f"ReportWrapper opened with {sorted(kwargs)}")
                break
            except TypeError as exc:
                notes.append(f"ReportWrapper signature {sorted(kwargs)}: {exc}")
            except Exception as exc:
                notes.append(f"ReportWrapper {type(exc).__name__}: {exc}")
                break
    if wrapper is not None:
        modules.append(wrapper)

    for label, fn in _iter_theme_callables(*modules, wrapper):
        if label.endswith("apply_report_theme") or fn is apply_fn:
            continue
        if _call_theme_fn(fn, attempts, notes, label):
            return _theme_success(notes, theme, theme_path, label)

    update_fn = getattr(sl_report, "update_report_from_reportjson", None)
    if callable(update_fn) and stamped is not None:
        update_attempts = [
            {
                "report": report,
                "report_json": stamped,
                "workspace": workspace,
                "theme_json": theme,
            },
            {
                "report": report,
                "report_json": stamped,
                "workspace": workspace,
                "theme": theme,
            },
            {
                "report": report,
                "report_json": stamped,
                "workspace": workspace,
            },
        ]
        if _call_theme_fn(update_fn, update_attempts, notes, "update_report_from_reportjson"):
            # Updating report.json alone is known to reset a custom theme unless
            # theme_json was accepted. Only treat the theme_json signatures as success.
            if any("theme_json" in note or "'theme'" in note for note in notes[-1:]):
                return _theme_success(notes, theme, theme_path, "update_report_from_reportjson")
            notes.append("update_report_from_reportjson without theme_json does not count as applied")

    if _patch_report_definition_theme(
        [sl_report, labs, fabric, wrapper],
        report=report,
        workspace=workspace,
        theme=theme,
        report_json=stamped or report_json,
        notes=notes,
    ):
        return _theme_success(notes, theme, theme_path, "report_definition")

    if dataset and (stamped or report_json) is not None:
        if _recreate_report_with_theme(
            sl_report,
            labs,
            fabric,
            report=report,
            dataset=dataset,
            workspace=workspace,
            report_json=stamped or report_json,
            theme=theme,
            notes=notes,
        ):
            return _theme_success(notes, theme, theme_path, "create_report_from_reportjson")

    notes.append("Dark-First theme was not applied")
    return {
        "theme_applied": False,
        "theme_name": theme.get("name"),
        "theme_path": str(theme_path) if theme_path else None,
        "theme_notes": notes,
    }


def build_showcase_report(
    *,
    include_latest_snapshot_filter: bool = True,
    measure_table: str = "fact_player_fair_value",
) -> dict[str, Any]:
    """Eight-page report.json using only card / table / clustered bar / line / scatter / slicer.

    Live Fabric stores DAX on ``fact_player_fair_value`` (notebook 05), not ``_Measures``.
    """
    M = measure_table
    latest = (
        [make_bool_filter("fact_player_fair_value", "is_latest_snapshot", True, seed="latest")]
        if include_latest_snapshot_filter
        else []
    )
    test_filter = [make_filter("fact_player_fair_value", "split_name", "'test'", seed="test")]

    p1 = [
        _card(24, 16, 240, 108, M, "Market Value EUR", seed="p1-mv"),
        _card(276, 16, 240, 108, M, "Fair Value EUR", seed="p1-fv"),
        _card(528, 16, 240, 108, M, "Valuation Gap EUR", seed="p1-gap"),
        _card(780, 16, 230, 108, M, "YoY Valuation Growth", seed="p1-yoy"),
        _card(1022, 16, 234, 108, M, "Undervaluation Index", seed="p1-idx"),
        _slicer(24, 132, 200, 88, "dim_season", "season_label", "Season", seed="p1-season"),
        _slicer(236, 132, 200, 88, "dim_competition", "league_name", "League", seed="p1-league"),
        _slicer(448, 132, 200, 88, "dim_player", "position", "Position", seed="p1-pos"),
        _bar(
            24,
            232,
            500,
            468,
            "dim_competition",
            "league_name",
            [(M, "Market Value EUR"), (M, "Fair Value EUR")],
            "Market vs Fair Value by League",
            seed="p1-bar",
        ),
        _table(
            540,
            232,
            716,
            468,
            [
                ("col", "dim_player", "name", "Player"),
                ("col", "dim_player", "position", "Position"),
                ("col", "dim_competition", "league_name", "League"),
                ("meas", M, "Market Value EUR", "Market Value"),
                ("meas", M, "Fair Value EUR", "Fair Value"),
                ("meas", M, "Valuation Gap EUR", "Valuation Gap"),
                ("meas", M, "Undervalued Score", "Z-Score"),
                ("meas", M, "Dynamic Top-N Rank", "Rank"),
            ],
            "Top undervalued (latest snapshot)",
            seed="p1-table",
            sort_idx=6,
            filters=latest,
        ),
    ]

    p2 = [
        _slicer(24, 16, 220, 88, "dim_competition", "league_name", "League", seed="p2-league"),
        _slicer(256, 16, 220, 88, "dim_player", "position", "Position", seed="p2-pos"),
        _slicer(488, 16, 220, 88, "dim_player", "sub_position", "Sub-position", seed="p2-sub"),
        _card(720, 16, 260, 88, M, "Players Evaluated", seed="p2-n"),
        _card(996, 16, 260, 88, M, "Undervalued Score", seed="p2-z"),
        _table(
            24,
            120,
            820,
            580,
            [
                ("col", "dim_player", "name", "Player"),
                ("col", "dim_player", "position", "Position"),
                ("col", "dim_club", "name", "Club"),
                ("meas", M, "Market Value EUR", "Market Value"),
                ("meas", M, "Fair Value EUR", "Fair Value"),
                ("meas", M, "Age-Adjusted Fair Value", "Age-Adj Fair"),
                ("meas", M, "Valuation Gap EUR", "Gap"),
                ("meas", M, "Undervalued Score", "Score"),
                ("col", "fact_player_fair_value", "shap_driver_1", "Primary Driver"),
            ],
            "Scouting shortlist",
            seed="p2-table",
            sort_idx=7,
            filters=latest,
        ),
        _bar(
            860,
            120,
            396,
            580,
            "fact_player_fair_value",
            "shap_driver_1",
            [(M, "Players Evaluated")],
            "Primary SHAP drivers",
            seed="p2-bar",
            cat_label="Primary Driver",
            filters=latest,
        ),
    ]

    p3 = [
        _card(24, 16, 300, 108, M, "Model R2 Log", seed="p3-r2"),
        _card(340, 16, 300, 108, M, "Model MAE EUR", seed="p3-mae"),
        _card(656, 16, 300, 108, M, "Fair Value EUR", seed="p3-fv"),
        _card(972, 16, 284, 108, M, "Fair Value OLS EUR", seed="p3-ols"),
        _table(
            24,
            140,
            620,
            260,
            [
                ("col", "fact_model_diagnostics", "model_name", "Model"),
                ("col", "fact_model_diagnostics", "split_name", "Split"),
                ("col", "fact_model_diagnostics", "n_rows", "Rows"),
                ("col", "fact_model_diagnostics", "r2_log", "Log R2"),
                ("col", "fact_model_diagnostics", "medae_eur", "MedAE"),
                ("col", "fact_model_diagnostics", "mae_eur", "MAE"),
            ],
            "OLS vs tree across splits",
            seed="p3-diag",
        ),
        _bar(
            24,
            420,
            620,
            280,
            "dim_player",
            "position",
            [(M, "Fair Value EUR"), (M, "Fair Value OLS EUR")],
            "Fair value by position",
            seed="p3-bar",
        ),
        _table(
            660,
            140,
            596,
            560,
            [
                ("col", "dim_player", "name", "Player"),
                ("col", "fact_player_fair_value", "shap_driver_1", "Primary Driver"),
                ("col", "fact_player_fair_value", "shap_driver_2", "Secondary Driver"),
                ("col", "fact_player_fair_value", "shap_driver_3", "Third Driver"),
                ("meas", M, "Valuation Gap EUR", "Gap"),
            ],
            "Top SHAP drivers per player",
            seed="p3-shap",
            sort_idx=4,
            filters=latest,
        ),
    ]

    p4 = [
        _card(24, 16, 400, 108, M, "Paid Transfer Fee EUR", seed="p4-fee"),
        _card(440, 16, 400, 108, M, "Transfer Surplus EUR", seed="p4-surplus"),
        _card(856, 16, 400, 108, M, "Club Transfer Efficiency %", seed="p4-eff"),
        _bar(
            24,
            140,
            560,
            560,
            "dim_club",
            "name",
            [(M, "Transfer Surplus EUR")],
            "Buying clubs by surplus",
            seed="p4-bar",
        ),
        _table(
            600,
            140,
            656,
            560,
            [
                ("col", "dim_club", "name", "Buying Club"),
                ("meas", M, "Paid Transfer Fee EUR", "Paid Fees"),
                ("meas", M, "Transfer Surplus EUR", "Surplus"),
                ("meas", M, "Club Transfer Efficiency %", "Efficiency"),
                ("meas", M, "Transfer ROI %", "ROI 12m"),
            ],
            "Club transfer efficiency",
            seed="p4-table",
            sort_idx=2,
        ),
    ]

    p5 = [
        _card(24, 16, 300, 108, M, "YoY Valuation Growth", seed="p5-yoy"),
        _card(340, 16, 300, 108, M, "Age-Adjusted Fair Value", seed="p5-age"),
        _card(656, 16, 300, 108, M, "Market Value EUR", seed="p5-mv"),
        _slicer(972, 16, 284, 108, "dim_player", "position", "Position", seed="p5-pos"),
        _line(
            24,
            140,
            760,
            560,
            "fact_age_curve_point",
            "age",
            [(M, "Age-Adjusted Fair Value")],
            "Position age curves",
            seed="p5-line",
        ),
        _table(
            800,
            140,
            456,
            560,
            [
                ("col", "dim_age_curve", "position", "Position"),
                ("col", "dim_age_curve", "peak_age", "Peak Age"),
                ("col", "dim_age_curve", "n_obs", "N"),
                ("col", "dim_age_curve", "r2", "Curve R2"),
            ],
            "Fitted peak age by position",
            seed="p5-table",
        ),
    ]

    p6 = [
        _card(24, 16, 300, 108, M, "Peer Similarity Score", seed="p6-sim"),
        _card(340, 16, 300, 108, M, "Peer Fair Value Gap EUR", seed="p6-gap"),
        _card(656, 16, 300, 108, M, "Undervaluation Index", seed="p6-idx"),
        _slicer(972, 16, 284, 108, "dim_player", "position", "Position", seed="p6-pos"),
        _table(
            24,
            140,
            760,
            560,
            [
                ("col", "fact_player_similarity", "target_name", "Target"),
                ("col", "fact_player_similarity", "similar_name", "Replacement"),
                ("col", "fact_player_similarity", "rank", "Rank"),
                ("col", "fact_player_similarity", "similarity_score", "Similarity"),
                ("col", "fact_player_similarity", "market_value_gap_eur", "Cheaper by"),
                ("col", "fact_player_similarity", "fair_value_gap_eur", "Fair-value gap"),
            ],
            "Replacement finder",
            seed="p6-table",
            sort_idx=3,
        ),
        _scatter(
            800,
            140,
            456,
            560,
            "fact_player_similarity",
            "similarity_score",
            "fact_player_similarity",
            "fair_value_gap_eur",
            "Similarity vs fair-value gap",
            seed="p6-scatter",
            x_kind="col",
            y_kind="col",
        ),
    ]

    p7 = [
        _card(24, 16, 300, 108, M, "Transfer ROI %", seed="p7-roi"),
        _card(340, 16, 300, 108, M, "Transfer ROI 24m %", seed="p7-roi24"),
        _card(656, 16, 300, 108, M, "Paid Transfer Fee EUR", seed="p7-fee"),
        _slicer(972, 16, 284, 108, "dim_league_tier", "tier_group", "Tier group", seed="p7-tier"),
        _bar(
            24,
            140,
            620,
            560,
            "dim_league_tier",
            "league_name",
            [(M, "Transfer ROI %")],
            "Transfer ROI by league",
            seed="p7-bar",
        ),
        _table(
            660,
            140,
            596,
            560,
            [
                ("col", "dim_club", "name", "Buying Club"),
                ("col", "dim_league_tier", "league_name", "League"),
                ("meas", M, "Paid Transfer Fee EUR", "Fees"),
                ("meas", M, "Transfer ROI %", "ROI 12m"),
                ("meas", M, "Transfer Surplus EUR", "Surplus"),
            ],
            "Club × league arbitrage",
            seed="p7-table",
            sort_idx=3,
        ),
    ]

    p8 = [
        _card(24, 16, 240, 108, M, "Model R2 Log", seed="p8-r2"),
        _card(276, 16, 240, 108, M, "Direct Lake Fallbacks", seed="p8-fb"),
        _card(528, 16, 240, 108, M, "BPA Warnings", seed="p8-bpa"),
        _card(780, 16, 230, 108, M, "VertiPaq Size MB", seed="p8-vp"),
        _card(1022, 16, 234, 108, M, "BPA Errors", seed="p8-err"),
        _bar(
            24,
            140,
            620,
            280,
            "fact_model_diagnostics",
            "model_name",
            [(M, "Model R2 Log")],
            "Model comparison (log R2)",
            seed="p8-models",
        ),
        _table(
            660,
            140,
            596,
            280,
            [
                ("col", "gold_model_diagnostics", "model_name", "Model"),
                ("col", "gold_model_diagnostics", "group_type", "Group"),
                ("col", "gold_model_diagnostics", "group_value", "Value"),
                ("col", "gold_model_diagnostics", "mae_eur", "MAE"),
                ("col", "gold_model_diagnostics", "calibration_slope", "Slope"),
            ],
            "Residuals by position / age / league",
            seed="p8-resid",
        ),
        _table(
            24,
            440,
            1232,
            260,
            [
                ("col", "gold_model_health", "checked_at", "Checked"),
                ("col", "gold_model_health", "bpa_errors", "BPA errors"),
                ("col", "gold_model_health", "bpa_warnings", "BPA warnings"),
                ("col", "gold_model_health", "direct_lake_fallback_tables", "Fallbacks"),
                ("col", "gold_model_health", "vertipaq_total_size_bytes", "VertiPaq bytes"),
                ("col", "gold_model_health", "status", "Status"),
            ],
            "Direct Lake / BPA / VertiPaq health",
            seed="p8-health",
        ),
    ]

    pages = [
        _section(0, SHOWCASE_REPORT_PAGES[0], p1, test_filter),
        _section(1, SHOWCASE_REPORT_PAGES[1], p2, test_filter),
        _section(2, SHOWCASE_REPORT_PAGES[2], p3, test_filter),
        _section(3, SHOWCASE_REPORT_PAGES[3], p4, []),
        _section(4, SHOWCASE_REPORT_PAGES[4], p5, []),
        _section(5, SHOWCASE_REPORT_PAGES[5], p6, []),
        _section(6, SHOWCASE_REPORT_PAGES[6], p7, []),
        _section(7, SHOWCASE_REPORT_PAGES[7], p8, []),
    ]
    report = {
        "config": json.dumps(
            {
                "version": "5.55",
                "themeCollection": {"baseTheme": {"name": "CY24SU06", "version": "5.55", "type": 2}},
                "activeSectionIndex": 0,
                "defaultDrillFilterOtherVisuals": True,
            }
        ),
        "layoutOptimization": 0,
        "resourcePackages": [
            {
                "resourcePackage": {
                    "disabled": False,
                    "items": [{"name": "CY24SU06", "path": "BaseThemes/CY24SU06.json", "type": 202}],
                    "name": "SharedResources",
                    "type": 2,
                }
            }
        ],
        "sections": pages,
    }
    validate_report_json(report)
    return report


def validate_report_json(report: dict[str, Any]) -> None:
    sections = report.get("sections") or []
    if len(sections) != 8:
        raise AssertionError(f"expected 8 pages, got {len(sections)}")
    names = [s.get("displayName") for s in sections]
    if names != list(SHOWCASE_REPORT_PAGES):
        raise AssertionError(f"unexpected page names: {names}")
    allowed = {"card", "tableEx", "clusteredBarChart", "lineChart", "scatterChart", "slicer"}
    for section in sections:
        for visual in section.get("visualContainers") or []:
            cfg = json.loads(visual["config"])
            json.loads(visual.get("filters") or "[]")
            sv = cfg.get("singleVisual") or {}
            vtype = sv.get("visualType")
            if vtype not in allowed:
                raise AssertionError(f"unsupported visualType {vtype} on {section['displayName']}")
            props = sv.get("columnProperties")
            if props:
                refs = {p["queryRef"] for plist in sv.get("projections", {}).values() for p in plist}
                extra = set(props) - refs
                if extra:
                    raise AssertionError(f"columnProperties not keyed by queryRef: {extra}")
