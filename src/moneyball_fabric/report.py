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


def _lit_color(hex_color: str) -> dict[str, Any]:
    return {"solid": {"color": {"expr": {"Literal": {"Value": f"'{hex_color}'"}}}}}


def _lit_true() -> dict[str, Any]:
    return {"expr": {"Literal": {"Value": "true"}}}


def _lit_zero() -> dict[str, Any]:
    return {"expr": {"Literal": {"Value": "0D"}}}


def _section_dark_config() -> dict[str, Any]:
    return {
        "objects": {
            "background": [
                {
                    "properties": {
                        "color": _lit_color(BRAND["background"]),
                        "transparency": _lit_zero(),
                    }
                }
            ],
            "wallpaper": [
                {
                    "properties": {
                        "color": _lit_color(BRAND["surface_0"]),
                        "transparency": _lit_zero(),
                    }
                }
            ],
        }
    }


def _dark_vc_objects(title: str | None = None) -> dict[str, Any]:
    objects: dict[str, Any] = {
        "background": [
            {
                "properties": {
                    "show": _lit_true(),
                    "color": _lit_color(BRAND["surface_0"]),
                    "transparency": _lit_zero(),
                }
            }
        ],
        "border": [
            {
                "properties": {
                    "show": _lit_true(),
                    "color": _lit_color(BRAND["surface_2"]),
                }
            }
        ],
        "visualHeader": [
            {
                "properties": {
                    "foreground": _lit_color(BRAND["text"]),
                    "background": _lit_color(BRAND["surface_1"]),
                    "border": _lit_color(BRAND["surface_2"]),
                }
            }
        ],
    }
    title_props: dict[str, Any] = {
        "show": _lit_true(),
        "fontColor": _lit_color(BRAND["text"]),
    }
    if title:
        title_props["text"] = {"expr": {"Literal": {"Value": f"'{title}'"}}}
    objects["title"] = [{"properties": title_props}]
    return objects


def _dark_visual_objects(visual_type: str) -> dict[str, Any]:
    label = _lit_color(BRAND["muted"])
    text = _lit_color(BRAND["text"])
    white = _lit_color(BRAND["white"])
    header_bg = _lit_color(BRAND["surface_1"])
    cell_bg = _lit_color(BRAND["surface_0"])
    if visual_type == "card":
        return {
            "labels": [{"properties": {"color": label}}],
            "calloutValue": [{"properties": {"color": white}}],
        }
    if visual_type == "slicer":
        return {
            "data": [{"properties": {"mode": {"expr": {"Literal": {"Value": "'Dropdown'"}}}}}],
            "items": [
                {
                    "properties": {
                        "fontColor": text,
                        "background": header_bg,
                    }
                }
            ],
            "header": [{"properties": {"fontColor": _lit_color(BRAND["gold"])}}],
        }
    if visual_type == "tableEx":
        return {
            "columnHeaders": [{"properties": {"fontColor": text, "backColor": header_bg}}],
            "values": [{"properties": {"fontColor": text, "backColor": cell_bg}}],
        }
    if visual_type in {"clusteredBarChart", "lineChart", "scatterChart"}:
        return {
            "categoryAxis": [{"properties": {"labelColor": label}}],
            "valueAxis": [{"properties": {"labelColor": label}}],
            "legend": [{"properties": {"labelColor": text}}],
            "labels": [{"properties": {"color": text}}],
        }
    return {}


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
            "objects": _dark_visual_objects("card"),
            "vcObjects": _dark_vc_objects(),
        },
    }
    return {"x": x, "y": y, "z": 1000, "width": w, "height": h, "config": json.dumps(cfg), "filters": "[]"}


def _value_fields(fields: list[tuple]) -> list[tuple[str, str, str]]:
    out: list[tuple[str, str, str]] = []
    for item in fields:
        if len(item) == 2:
            out.append(("meas", item[0], item[1]))
        else:
            out.append((str(item[0]), str(item[1]), str(item[2])))
    return out


def _bar(
    x: int,
    y: int,
    w: int,
    h: int,
    cat_entity: str,
    cat_col: str,
    measures: list[tuple],
    title: str,
    *,
    seed: str,
    filters: list | None = None,
    cat_label: str | None = None,
    series_entity: str | None = None,
    series_col: str | None = None,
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
    values = _value_fields(measures)
    for kind, me, mn in values:
        ma = alias(me)
        mq = f"{me}.{mn}"
        y_proj.append({"queryRef": mq})
        if kind == "col":
            selects.append(
                {
                    "Aggregation": {
                        "Expression": {
                            "Column": {"Expression": {"SourceRef": {"Source": ma}}, "Property": mn}
                        },
                        "Function": 0,
                    },
                    "Name": mq,
                }
            )
        else:
            selects.append({"Measure": {"Expression": {"SourceRef": {"Source": ma}}, "Property": mn}, "Name": mq})
    projections: dict[str, Any] = {"Category": [{"queryRef": cat_qref, "active": True}], "Y": y_proj}
    if series_entity and series_col:
        sa = alias(series_entity)
        sq = f"{series_entity}.{series_col}"
        selects.append({"Column": {"Expression": {"SourceRef": {"Source": sa}}, "Property": series_col}, "Name": sq})
        projections["Series"] = [{"queryRef": sq, "active": True}]
    sort_kind, sort_e, sort_m = values[0]
    sort_expr = (
        {
            "Aggregation": {
                "Expression": {
                    "Column": {"Expression": {"SourceRef": {"Source": aliases[sort_e]}}, "Property": sort_m}
                },
                "Function": 0,
            }
        }
        if sort_kind == "col"
        else {"Measure": {"Expression": {"SourceRef": {"Source": aliases[sort_e]}}, "Property": sort_m}}
    )
    cfg = {
        "name": _uid(f"bar:{seed}"),
        "layouts": [{"id": 0, "position": {"x": x, "y": y, "z": 2000, "width": w, "height": h, "tabOrder": 2000}}],
        "singleVisual": {
            "visualType": "clusteredBarChart",
            "projections": projections,
            "prototypeQuery": {
                "Version": 2,
                "From": from_list,
                "Select": selects,
                "OrderBy": [{"Direction": 2, "Expression": sort_expr}],
            },
            "drillFilterOtherVisuals": True,
            "objects": _dark_visual_objects("clusteredBarChart"),
            "vcObjects": _dark_vc_objects(title),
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
    measures: list[tuple],
    title: str,
    *,
    seed: str,
    series_entity: str | None = None,
    series_col: str | None = None,
) -> dict[str, Any]:
    visual = _bar(
        x,
        y,
        w,
        h,
        cat_entity,
        cat_col,
        measures,
        title,
        seed=seed,
        series_entity=series_entity,
        series_col=series_col,
    )
    cfg = json.loads(visual["config"])
    cfg["singleVisual"]["visualType"] = "lineChart"
    cfg["singleVisual"]["objects"] = _dark_visual_objects("lineChart")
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
            "objects": _dark_visual_objects("scatterChart"),
            "vcObjects": _dark_vc_objects(title),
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
            "objects": _dark_visual_objects("tableEx"),
            "vcObjects": _dark_vc_objects(title),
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
            "objects": _dark_visual_objects("slicer"),
            "vcObjects": _dark_vc_objects(title),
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
        "config": json.dumps(_section_dark_config()),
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


def _theme_blob_in_parts(parts: list[dict[str, Any]], theme: dict[str, Any]) -> bool:
    marker = str(theme.get("background") or "#112A46").lower()
    name = str(theme.get("name") or "")
    for part in parts:
        path = str(part.get("path") or "").replace("\\", "/")
        if "RegisteredResources/RegisteredResources" in path:
            continue
        if CUSTOM_THEME_FILE not in path:
            continue
        blob = _decode_part_payload(part.get("payload")).lower()
        if marker in blob or (name and name.lower() in blob):
            return True
    return False


def _reportjson_has_custom_theme(report_json: dict[str, Any] | None) -> bool:
    if not isinstance(report_json, dict):
        return False
    try:
        cfg = json.loads(report_json.get("config") or "{}")
    except json.JSONDecodeError:
        return False
    custom = (cfg.get("themeCollection") or {}).get("customTheme") or {}
    return str(custom.get("name") or "") == CUSTOM_THEME_FILE


def _definition_has_landed_theme(
    parts: list[dict[str, Any]] | None, theme: dict[str, Any]
) -> bool:
    if not parts or not _theme_blob_in_parts(parts, theme):
        return False
    report_ok: bool | None = None
    for part in parts:
        if not str(part.get("path") or "").endswith("report.json"):
            continue
        try:
            payload = json.loads(_decode_part_payload(part.get("payload")))
        except Exception:
            report_ok = False
            continue
        report_ok = _reportjson_has_custom_theme(payload)
    if report_ok is False:
        return False
    return True


def _iter_id_like(row: Any, keys: tuple[str, ...]) -> str | None:
    mapping = row
    if hasattr(row, "to_dict"):
        try:
            mapping = row.to_dict()
        except Exception:
            mapping = row
    if isinstance(mapping, dict):
        lower = {str(k).lower(): v for k, v in mapping.items()}
        for key in keys:
            value = lower.get(key.lower())
            if value is not None and str(value) not in {"", "nan", "None"}:
                return str(value)
        return None
    for key in keys:
        try:
            value = mapping[key]
        except Exception:
            value = getattr(mapping, key, None)
        if value is not None and str(value) not in {"", "nan", "None"}:
            return str(value)
    return None


def _resolve_workspace_report_ids(
    fabric: Any, workspace: str, report: str, notes: list[str]
) -> tuple[str | None, str | None]:
    ws_id = None
    report_id = None
    if fabric is None:
        return None, None
    resolve_ws = getattr(fabric, "resolve_workspace_id", None)
    if callable(resolve_ws):
        try:
            ws_id = str(resolve_ws(workspace))
        except Exception as exc:
            notes.append(f"resolve_workspace_id: {type(exc).__name__}: {exc}")
    if ws_id is None:
        lister = getattr(fabric, "list_workspaces", None)
        if callable(lister):
            try:
                workspaces = lister()
                for _, row in getattr(workspaces, "iterrows", lambda: [])():
                    name = _iter_id_like(row, ("Name", "name", "DisplayName"))
                    if name == workspace:
                        ws_id = _iter_id_like(row, ("Id", "id", "WorkspaceId", "objectId"))
                        break
            except Exception as exc:
                notes.append(f"list_workspaces: {type(exc).__name__}: {exc}")
    lister = getattr(fabric, "list_reports", None)
    if callable(lister):
        try:
            try:
                reports = lister(workspace=workspace)
            except TypeError:
                reports = lister(workspace)
            for _, row in getattr(reports, "iterrows", lambda: [])():
                name = _iter_id_like(row, ("Name", "name", "DisplayName"))
                if name == report:
                    report_id = _iter_id_like(row, ("Id", "id", "ItemId", "ReportId"))
                    if ws_id is None:
                        ws_id = _iter_id_like(row, ("WorkspaceId", "workspaceId"))
                    break
        except Exception as exc:
            notes.append(f"list_reports: {type(exc).__name__}: {exc}")
    return ws_id, report_id


def _fabric_rest_client(fabric: Any) -> Any | None:
    if fabric is None:
        return None
    for name in ("FabricRestClient", "PowerBIRestClient"):
        cls = getattr(fabric, name, None)
        if inspect.isclass(cls):
            try:
                return cls()
            except TypeError:
                continue
            except Exception:
                continue
    client = getattr(fabric, "rest_client", None) or getattr(fabric, "client", None)
    return client if client is not None else None


def _rest_json(client: Any, method: str, url: str, payload: dict[str, Any] | None, notes: list[str]) -> Any:
    fn = getattr(client, method.lower(), None)
    if not callable(fn):
        notes.append(f"REST {method} not on client")
        return None
    attempts: list[tuple[tuple, dict]] = []
    if payload is None:
        attempts.append(((url,), {"lro_wait": True}))
        attempts.append(((url,), {"json": {}, "lro_wait": True}))
        attempts.append(((url,), {}))
        attempts.append(((url,), {"json": {}}))
    else:
        attempts.append(((url,), {"json": payload, "lro_wait": True}))
        attempts.append(((url,), {"json": payload}))
        attempts.append(((url, payload), {}))
        attempts.append(((url,), {"lro_wait": True, "json": payload}))
    for args, kwargs in attempts:
        try:
            resp = fn(*args, **kwargs)
        except TypeError as exc:
            notes.append(f"REST {method} {url} signature: {exc}")
            continue
        except Exception as exc:
            notes.append(f"REST {method} {url} {type(exc).__name__}: {exc}")
            return None
        status = getattr(resp, "status_code", None)
        if status is not None and int(status) >= 400:
            notes.append(f"REST {method} {url} HTTP {status}")
            continue
        if hasattr(resp, "ok") and resp.ok is False:
            notes.append(f"REST {method} {url} not ok")
            continue
        payload_out = resp
        if hasattr(resp, "json") and callable(resp.json):
            try:
                payload_out = resp.json()
            except Exception:
                payload_out = resp
        if isinstance(payload_out, dict) and (payload_out.get("error") or payload_out.get("errorCode")):
            notes.append(f"REST {method} {url} error {payload_out.get('error') or payload_out.get('errorCode')}")
            continue
        return payload_out
    return None


def _rest_get_definition(
    fabric: Any, workspace: str, report: str, notes: list[str]
) -> list[dict[str, Any]] | None:
    client = _fabric_rest_client(fabric)
    ws_id, report_id = _resolve_workspace_report_ids(fabric, workspace, report, notes)
    if client is None or not ws_id or not report_id:
        return None
    urls = [
        f"/v1/workspaces/{ws_id}/items/{report_id}/getDefinition",
        f"/v1/workspaces/{ws_id}/reports/{report_id}/getDefinition",
    ]
    for url in urls:
        payload = _rest_json(client, "post", url, None, notes)
        parts = _definition_parts(payload)
        if parts:
            notes.append(f"REST GET {url} returned {len(parts)} parts")
            return parts
    return None


def _rest_update_definition(
    fabric: Any,
    workspace: str,
    report: str,
    parts: list[dict[str, Any]],
    notes: list[str],
) -> bool:
    client = _fabric_rest_client(fabric)
    ws_id, report_id = _resolve_workspace_report_ids(fabric, workspace, report, notes)
    if client is None or not ws_id or not report_id:
        return False
    body = {"definition": {"parts": parts}}
    urls = [
        f"/v1/workspaces/{ws_id}/items/{report_id}/updateDefinition",
        f"/v1/workspaces/{ws_id}/items/{report_id}/updateDefinition?updateMetadata=true",
        f"/v1/workspaces/{ws_id}/reports/{report_id}/updateDefinition",
    ]
    for url in urls:
        result = _rest_json(client, "post", url, body, notes)
        if result is not None:
            notes.append(f"REST POST {url} accepted definition")
            return True
    return False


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
    fabric: Any | None = None,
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
    parts = _rest_get_definition(fabric, workspace, report, notes)
    if not parts:
        for label, fn in getters:
            defn = _try_get_definition(fn, report, workspace, notes, label)
            parts = _definition_parts(defn)
            if parts:
                notes.append(f"{label} returned {len(parts)} parts")
                break
    if not parts:
        if report_json is None:
            notes.append("definition parts unavailable")
            return False
        notes.append("building definition from report_json because GET returned no parts")
        parts = [{"path": "report.json", "payload": _b64_json(report_json), "payloadType": "InlineBase64"}]
    updated = _upsert_theme_parts(parts, theme, report_json)
    if not _theme_blob_in_parts(updated, theme):
        notes.append("upserted parts are missing the Dark-First theme blob")
        return False
    uploaded = False
    if _rest_update_definition(fabric, workspace, report, updated, notes):
        uploaded = True
    if not uploaded:
        for label, fn in setters:
            if _try_update_definition(
                fn, report=report, workspace=workspace, parts=updated, notes=notes, label=label
            ):
                uploaded = True
                break
    if not uploaded:
        return False
    verified = _rest_get_definition(fabric, workspace, report, notes)
    if verified is None:
        for label, fn in getters:
            defn = _try_get_definition(fn, report, workspace, notes, label)
            verified = _definition_parts(defn)
            if verified:
                break
    if verified is not None:
        if _definition_has_landed_theme(verified, theme):
            notes.append("definition GET confirmed theme blob and customTheme")
            return True
        notes.append("definition GET after update did not contain the theme blob")
        return False
    notes.append("definition update accepted theme parts; GET not available to re-read")
    return True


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
    """Upload Dark-First as a report definition part and verify it landed.

    ``update_report_from_reportjson`` / ``create_report_from_reportjson`` are not
    treated as success unless a following definition GET contains the theme blob
    at ``StaticResources/RegisteredResources/emil-dark-first-theme.json``.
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
    if dataset and report_json is not None:
        exists = False
        lister = getattr(fabric, "list_reports", None) if fabric is not None else None
        if callable(lister):
            try:
                names = lister(workspace=workspace)["Name"].tolist()
                exists = report in names
            except Exception as exc:
                notes.append(f"list_reports: {type(exc).__name__}: {exc}")
        if not exists:
            create = getattr(sl_report, "create_report_from_reportjson", None)
            if callable(create):
                _call_theme_fn(
                    create,
                    [
                        {
                            "report": report,
                            "dataset": dataset,
                            "report_json": report_json,
                            "workspace": workspace,
                        }
                    ],
                    notes,
                    "create_report_from_reportjson",
                )
                notes.append("created report layout; theme file still needs a definition part")

    def _verified(method: str) -> dict[str, Any] | None:
        parts = _rest_get_definition(fabric, workspace, report, notes)
        if parts is None:
            for mod in modules:
                if mod is None:
                    continue
                for name in dir(mod):
                    lname = name.lower()
                    if "definition" not in lname or not lname.startswith("get"):
                        continue
                    fn = getattr(mod, name, None)
                    if not callable(fn):
                        continue
                    defn = _try_get_definition(fn, report, workspace, notes, name)
                    parts = _definition_parts(defn)
                    if parts:
                        break
                if parts:
                    break
        if parts is None:
            return None
        if _definition_has_landed_theme(parts, theme):
            notes.append(f"{method} verified via definition GET")
            return _theme_success(notes, theme, theme_path, method)
        notes.append(f"{method} did not leave the theme blob in the report definition")
        return None

    apply_fn = getattr(sl_report, "apply_report_theme", None)
    if callable(apply_fn):
        attempts = _theme_kw_attempts(
            report=report,
            workspace=workspace,
            theme=theme,
            theme_path=theme_path,
            report_json=stamped,
        )
        if _call_theme_fn(apply_fn, attempts, notes, "apply_report_theme"):
            verified = _verified("apply_report_theme")
            if verified is not None:
                return verified
            if any("did not leave the theme blob" in note for note in notes):
                notes.append("apply_report_theme ran but the definition is still unthemed")
            else:
                return _theme_success(notes, theme, theme_path, "apply_report_theme")
    else:
        notes.append("apply_report_theme is not available")

    if _patch_report_definition_theme(
        modules,
        report=report,
        workspace=workspace,
        theme=theme,
        report_json=stamped or report_json,
        notes=notes,
        fabric=fabric,
    ):
        return _theme_success(notes, theme, theme_path, "report_definition")

    wrapper_cls = getattr(sl_report, "ReportWrapper", None)
    wrapper = None
    if inspect.isclass(wrapper_cls):
        for kwargs in (
            {"report": report, "workspace": workspace},
            {"report": report},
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
        wrapper_attempts: list[dict[str, Any]] = []
        if theme_path is not None:
            wrapper_attempts.append({"theme_file_path": str(theme_path)})
            wrapper_attempts.append({"file_path": str(theme_path)})
        wrapper_attempts.append({"theme_json": theme})
        wrapper_attempts.append({"theme": theme})
        for name in dir(wrapper):
            if "theme" not in name.lower() or name.startswith("_"):
                continue
            fn = getattr(wrapper, name, None)
            if not callable(fn):
                continue
            if _call_theme_fn(fn, wrapper_attempts, notes, f"ReportWrapper.{name}"):
                verified = _verified(f"ReportWrapper.{name}")
                if verified is not None:
                    return verified
                notes.append(f"ReportWrapper.{name} ran but definition still lacks the theme blob")

    notes.append("create/update reportjson is not treated as theme success without a definition GET")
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
            ],
            "Top undervalued (latest snapshot)",
            seed="p1-table",
            sort_idx=6,
            filters=latest,
        ),
    ]

    p2 = [
        _slicer(24, 16, 220, 108, "dim_competition", "league_name", "League", seed="p2-league"),
        _slicer(256, 16, 220, 108, "dim_player", "position", "Position", seed="p2-pos"),
        _slicer(488, 16, 220, 108, "dim_player", "sub_position", "Sub-position", seed="p2-sub"),
        _card(720, 16, 260, 108, M, "Players Evaluated", seed="p2-n"),
        _card(996, 16, 260, 108, M, "Undervalued Score", seed="p2-z"),
        _table(
            24,
            140,
            820,
            560,
            [
                ("col", "dim_player", "name", "Player"),
                ("col", "dim_player", "position", "Position"),
                ("meas", M, "Market Value EUR", "Market Value"),
                ("meas", M, "Fair Value EUR", "Fair Value"),
                ("meas", M, "Age-Adjusted Fair Value", "Age-Adj Fair"),
                ("meas", M, "Valuation Gap EUR", "Gap"),
                ("meas", M, "Undervalued Score", "Score"),
                ("col", "fact_player_fair_value", "shap_driver_1", "Primary Driver"),
            ],
            "Scouting shortlist",
            seed="p2-table",
            sort_idx=6,
            filters=latest,
        ),
        _bar(
            860,
            140,
            396,
            560,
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
            [("col", "fact_age_curve_point", "predicted_mv_eur")],
            "Position age curves",
            seed="p5-line",
            series_entity="fact_age_curve_point",
            series_col="position",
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
                ("col", "dim_player", "name", "Target"),
                ("col", "fact_player_similarity", "similar_name", "Replacement"),
                ("col", "fact_player_similarity", "target_name", "Target name"),
                ("col", "fact_player_similarity", "rank", "Rank"),
                ("col", "fact_player_similarity", "similarity_score", "Similarity"),
                ("col", "fact_player_similarity", "market_value_gap_eur", "Cheaper by"),
                ("col", "fact_player_similarity", "fair_value_gap_eur", "Fair-value gap"),
            ],
            "Replacement finder",
            seed="p6-table",
            sort_idx=4,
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
            [("col", "fact_transfers_roi", "roi_12m_pct")],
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
                ("col", "fact_transfers_roi", "transfer_fee", "Fees"),
                ("col", "fact_transfers_roi", "roi_12m_pct", "ROI 12m"),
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
