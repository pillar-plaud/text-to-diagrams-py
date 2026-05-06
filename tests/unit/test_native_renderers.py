"""离线测试 10 个 native renderer:每个用最小输入跑一遍,
校验产出是合法 SVG + 无 rect 重叠 + 不出 viewBox 边界。
"""

from __future__ import annotations

import re
import sys
from collections import defaultdict
from pathlib import Path
from xml.etree import ElementTree as ET

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

from text_to_diagrams.models import Anchor, AnchorKind, DiagramSpec, DiagramType
from text_to_diagrams.rendering.native import NATIVE_RENDERERS
from text_to_diagrams.style.tokens import Style

STYLE = Style.default()


def _make_spec(type_: DiagramType, content: dict) -> DiagramSpec:
    return DiagramSpec(
        type=type_,
        title=f"{type_.value} 测试",
        caption="测试 caption。",
        focal_element="x",
        content=content,
        anchor=Anchor(kind=AnchorKind.append),
    )


def _validate_svg(svg: str, type_name: str) -> None:
    """校验 SVG XML 合法 + 节点不重叠 + 不出界。"""
    try:
        root = ET.fromstring(svg)
    except ET.ParseError as e:
        raise AssertionError(f"{type_name}: SVG 解析失败 — {e}")

    vb = root.attrib.get("viewBox", "")
    m = re.match(r"0 0 (\d+) (\d+)", vb)
    assert m, f"{type_name}: viewBox 缺失或格式错"
    view_w = int(m.group(1))
    view_h = int(m.group(2))

    # 抓所有 rect (排除全画布背景)
    rects = []
    for r in re.finditer(
        r'<rect x="(-?\d+)" y="(-?\d+)" width="(\d+)" height="(\d+)"', svg
    ):
        x, y, w, h = map(int, r.groups())
        if w == view_w and h == view_h:
            continue  # 背景
        rects.append((x, y, w, h))

    # 同一 y 行(±2 容差)的 rects 不重叠
    by_y = defaultdict(list)
    for r in rects:
        by_y[r[1]].append(r)
    for y, row in by_y.items():
        row.sort(key=lambda r: r[0])
        for a, b in zip(row, row[1:]):
            assert a[0] + a[2] <= b[0], (
                f"{type_name}: y={y} 行 rect 重叠 "
                f"({a[0]}+{a[2]}={a[0]+a[2]}) > {b[0]}"
            )

    # 出界检查
    for x, y, w, h in rects:
        assert x >= 0, f"{type_name}: rect x={x} 出左界"
        assert x + w <= view_w, f"{type_name}: rect x+w={x+w} > viewBox 宽 {view_w}"
        assert y >= 0, f"{type_name}: rect y={y} 出上界"
        assert y + h <= view_h, f"{type_name}: rect y+h={y+h} > viewBox 高 {view_h}"


# ---------- 每种 type 的样例输入 ----------

CASES = {
    DiagramType.tree: {
        "root": {
            "id": "root",
            "label": "项目",
            "type_tag": "ROOT",
            "children": [
                {"id": "a", "label": "A 团队", "sublabel": "前端", "type_tag": "TEAM",
                 "children": [{"id": "a1", "label": "登录"}, {"id": "a2", "label": "首页"}]},
                {"id": "b", "label": "B 团队", "sublabel": "后端", "type_tag": "TEAM",
                 "children": [{"id": "b1", "label": "API"}, {"id": "b2", "label": "DB"}, {"id": "b3", "label": "缓存"}]},
                {"id": "c", "label": "C", "type_tag": "MEMBER",
                 "children": [{"id": "c1", "label": "测试"}]},
            ],
        },
        "focal_id": "a",
    },
    DiagramType.layer_stack: {
        "layers": [
            {"label": "Application", "sublabel": "L7"},
            {"label": "Transport", "sublabel": "L4", "is_focal": True},
            {"label": "Network", "sublabel": "L3"},
            {"label": "Link", "sublabel": "L2"},
        ],
        "axis_label": "ABSTRACTION ↑",
    },
    DiagramType.pyramid: {
        "layers": [
            {"label": "Vision", "is_focal": True},
            {"label": "Strategy"},
            {"label": "Tactics"},
            {"label": "Execution"},
        ],
        "orientation": "pyramid",
    },
    DiagramType.timeline: {
        "events": [
            {"date": "Q1", "label": "立项", "sublabel": "kickoff"},
            {"date": "Q2", "label": "MVP", "is_focal": True, "sublabel": "first ship"},
            {"date": "Q3", "label": "公测"},
            {"date": "Q4", "label": "GA"},
        ],
        "axis_label": "2025",
    },
    DiagramType.swimlane: {
        "column_labels": ["Step 1", "Step 2", "Step 3"],
        "lanes": [
            {"role": "Frontend", "steps": [
                {"label": "submit"}, None, {"label": "render", "is_focal": True}
            ]},
            {"role": "Backend", "steps": [
                None, {"label": "validate"}, None
            ]},
        ],
    },
    DiagramType.bar_chart: {
        "items": [
            {"label": "Q1", "value": 32},
            {"label": "Q2", "value": 48, "is_focal": True},
            {"label": "Q3", "value": 41},
            {"label": "Q4", "value": 56},
        ],
        "y_label": "营收 (万)",
    },
    DiagramType.line_chart: {
        "x_labels": ["Jan", "Feb", "Mar", "Apr"],
        "series": [
            {"label": "A", "values": [10, 20, 15, 30], "is_focal": True},
            {"label": "B", "values": [12, 18, 14, 22]},
        ],
    },
    DiagramType.donut_chart: {
        "slices": [
            {"label": "工程", "percentage": 45, "is_focal": True},
            {"label": "市场", "percentage": 25},
            {"label": "运营", "percentage": 20},
            {"label": "其他", "percentage": 10},
        ],
        "center_label": "100%",
        "center_sublabel": "TOTAL",
    },
    DiagramType.waterfall: {
        "steps": [
            {"label": "起点", "delta": 100},
            {"label": "新增", "delta": 30},
            {"label": "流失", "delta": -20},
            {"label": "扩张", "delta": 40},
            {"label": "终值", "delta": 0, "is_total": True},
        ],
    },
    DiagramType.candlestick: {
        "candles": [
            {"label": "Mon", "open": 100, "high": 110, "low": 95, "close": 105},
            {"label": "Tue", "open": 105, "high": 115, "low": 100, "close": 102},
            {"label": "Wed", "open": 102, "high": 108, "low": 98, "close": 107},
        ],
    },
}


def test_all_native_renderers():
    failures: list[str] = []
    for type_, content in CASES.items():
        spec = _make_spec(type_, content)
        try:
            render_fn, schema_cls = NATIVE_RENDERERS[type_.value]
            schema_cls.model_validate(spec.content)
            svg = render_fn(spec, STYLE)
            _validate_svg(svg, type_.value)
        except Exception as e:
            failures.append(f"  {type_.value}: {type(e).__name__} — {e}")

    if failures:
        raise AssertionError("native renderer 失败:\n" + "\n".join(failures))


if __name__ == "__main__":
    test_all_native_renderers()
    print(f"✓ {len(CASES)} 个 native renderer 全部通过(合法 SVG + 无重叠 + 不出界)")
