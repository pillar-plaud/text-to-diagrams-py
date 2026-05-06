"""离线测试 geometry 校验器:
- 干净 SVG → 0 issue
- viewBox 越界 → oob_*
- 同行重叠 → overlap
- 非 4px 坐标 → grid
- 多余焦点 → focal
- 上次 figure-3-flowchart 的真实 case → oob_bottom 命中
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

from text_to_diagrams.validators.geometry import (
    check_geometry,
    format_geometry_feedback,
)


def _wrap(view_w: int, view_h: int, body: str) -> str:
    return (
        f'<svg viewBox="0 0 {view_w} {view_h}" xmlns="http://www.w3.org/2000/svg">'
        f'<rect width="100%" height="100%" fill="#f5f4ed"/>'
        f"{body}"
        "</svg>"
    )


def test_clean_svg_returns_no_issues():
    svg = _wrap(
        400,
        200,
        '<rect x="40" y="40" width="128" height="64" fill="#ffffff" stroke="#141413"/>'
        '<rect x="200" y="40" width="128" height="64" fill="#ffffff" stroke="#141413"/>',
    )
    report = check_geometry(svg)
    assert report.is_clean, f"应无 issue,实际: {report.issues}"
    assert report.rect_count == 2


def test_oob_right():
    svg = _wrap(
        200,
        100,
        '<rect x="100" y="40" width="160" height="32" fill="#ffffff" stroke="#141413"/>',
    )
    report = check_geometry(svg)
    codes = [i.code for i in report.issues]
    assert "oob_right" in codes


def test_oob_left_with_negative_x():
    svg = _wrap(
        400,
        200,
        '<rect x="-24" y="40" width="128" height="32" fill="#ffffff" stroke="#141413"/>',
    )
    report = check_geometry(svg)
    codes = [i.code for i in report.issues]
    assert "oob_left" in codes


def test_oob_bottom_real_flowchart_case():
    """重现 figure-3-flowchart 的截断:节点 y+h=540 但 viewBox 高 520。"""
    svg = _wrap(
        860,
        520,
        '<rect x="40" y="40" width="128" height="32" fill="#ffffff" stroke="#141413"/>'
        '<rect x="40" y="500" width="128" height="40" fill="#ffffff" stroke="#141413"/>',
        # ↑ y=500 + h=40 = 540 > view_h=520
    )
    report = check_geometry(svg)
    codes = [i.code for i in report.issues]
    assert "oob_bottom" in codes


def test_overlap_same_row():
    svg = _wrap(
        400,
        200,
        '<rect x="40" y="40" width="128" height="32" fill="#ffffff" stroke="#141413"/>'
        '<rect x="100" y="40" width="128" height="32" fill="#ffffff" stroke="#141413"/>',
        # ↑ 第一个右边到 168,第二个左边 100,重叠 68px
    )
    report = check_geometry(svg)
    codes = [i.code for i in report.issues]
    assert "overlap" in codes
    assert any("68" in i.message for i in report.issues if i.code == "overlap")


def test_grid_violation():
    svg = _wrap(
        400,
        200,
        '<rect x="41" y="42" width="128" height="32" fill="#ffffff" stroke="#141413"/>',
        # ↑ x=41 (mod 4 = 1), y=42 (mod 4 = 2),违反 4px
    )
    report = check_geometry(svg)
    codes = [i.code for i in report.issues]
    assert "grid" in codes


def test_too_many_focals():
    svg = _wrap(
        800,
        200,
        '<rect x="40" y="40" width="128" height="32" fill="#EEF2F7" stroke="#1B365D"/>'
        '<rect x="200" y="40" width="128" height="32" fill="#EEF2F7" stroke="#1B365D"/>'
        '<rect x="360" y="40" width="128" height="32" fill="#EEF2F7" stroke="#1B365D"/>',
        # ↑ 3 个焦点,超过 2 个上限
    )
    report = check_geometry(svg)
    codes = [i.code for i in report.issues]
    assert "focal" in codes


def test_two_focals_is_ok():
    svg = _wrap(
        600,
        200,
        '<rect x="40" y="40" width="128" height="32" fill="#EEF2F7" stroke="#1B365D"/>'
        '<rect x="200" y="40" width="128" height="32" fill="#EEF2F7" stroke="#1B365D"/>',
    )
    report = check_geometry(svg)
    codes = [i.code for i in report.issues]
    assert "focal" not in codes  # 2 个焦点是允许的


def test_background_rect_ignored():
    """全画布背景矩形(width=100% 或与 viewBox 同尺寸)不应被算入 rect_count。"""
    svg = _wrap(
        400,
        200,
        '<rect x="40" y="40" width="128" height="32" fill="#ffffff" stroke="#141413"/>',
    )
    report = check_geometry(svg)
    assert report.rect_count == 1  # 不是 2(背景被排除)


def test_format_feedback_includes_actionable_hints():
    svg = _wrap(
        860,
        520,
        '<rect x="40" y="500" width="128" height="40" fill="#ffffff" stroke="#141413"/>',
    )
    report = check_geometry(svg)
    feedback = format_geometry_feedback(report)
    assert "viewBox" in feedback
    assert "扩 viewBox" in feedback  # 提示扩 viewBox 高度
    assert "<svg>" in feedback  # 提示输出 <svg> 块


def test_no_viewbox_returns_no_issues():
    """没 viewBox 的留给 svg_validator 处理,不在这里报。"""
    svg = '<svg xmlns="http://www.w3.org/2000/svg"><rect x="40" y="40" width="128" height="32"/></svg>'
    report = check_geometry(svg)
    assert report.is_clean


if __name__ == "__main__":
    tests = [
        test_clean_svg_returns_no_issues,
        test_oob_right,
        test_oob_left_with_negative_x,
        test_oob_bottom_real_flowchart_case,
        test_overlap_same_row,
        test_grid_violation,
        test_too_many_focals,
        test_two_focals_is_ok,
        test_background_rect_ignored,
        test_format_feedback_includes_actionable_hints,
        test_no_viewbox_returns_no_issues,
    ]
    for t in tests:
        t()
        print(f"✓ {t.__name__}")
    print(f"\n所有 {len(tests)} 个 geometry 校验测试通过")
