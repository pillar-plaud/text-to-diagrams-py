"""Tree native renderer。

布局算法:简化版 Reingold-Tilford(适合层数浅、节点少的场景)。

核心思路:
1. 后序遍历,先给每棵子树算出"宽度需求"
2. 父节点位置 = 它所有子节点的中位数
3. 兄弟之间永远保留 SIBLING_GAP 的最小间距
4. 最后做一次 shift,把整棵树对齐到画布中心

最终保证:
- 同一 y 行的任意两节点 x 范围不重叠
- 所有节点都在 viewBox 内(viewBox 由树自适应)
"""

from __future__ import annotations

from dataclasses import dataclass, field

from text_to_diagrams.content_schemas import TreeContent, TreeNode
from text_to_diagrams.models import DiagramSpec
from text_to_diagrams.rendering.native._svg import (
    NODE_HEIGHT_STD,
    NODE_HEIGHTS_PILL,
    NodeBox,
    align4,
    background_block,
    caption_text,
    chevron,
    line_segment,
    node_rect,
    round4,
    svg_envelope,
    title_text,
)
from text_to_diagrams.style.tokens import Style

# 布局参数
NODE_WIDTH = 144
NODE_HEIGHT_LEVEL_0 = 48  # root
NODE_HEIGHT_LEVEL_1 = 64  # 中间层
NODE_HEIGHT_LEAF = 32  # 叶子(无 sublabel)/ 64(有 sublabel)
LEVEL_VGAP = 60  # 层间垂直距离(节点底→下一节点顶)
SIBLING_HGAP = 20  # 兄弟节点之间最小水平间距
SUBTREE_HGAP = 36  # 不同子树之间最小水平间距
LEFT_PAD = 40
RIGHT_PAD = 40
TOP_PAD = 56  # 留给标题
BOTTOM_PAD = 64  # 留给 caption


@dataclass
class _LayoutNode:
    src: TreeNode
    depth: int
    width: int
    height: int
    children: list[_LayoutNode] = field(default_factory=list)
    x: int = 0  # 左上角
    y: int = 0
    # 用于 layout
    subtree_width: int = 0
    is_focal: bool = False


def _node_height(node: TreeNode, depth: int) -> int:
    """根据是否有 sublabel + 层级决定高度。"""
    if depth == 0:
        return NODE_HEIGHT_LEVEL_0
    if node.sublabel or node.type_tag:
        return NODE_HEIGHT_LEVEL_1
    return NODE_HEIGHT_LEAF


def _build(node: TreeNode, depth: int, focal_id: str | None) -> _LayoutNode:
    height = _node_height(node, depth)
    ln = _LayoutNode(
        src=node,
        depth=depth,
        width=NODE_WIDTH,
        height=height,
        is_focal=(focal_id is not None and node.id == focal_id),
    )
    ln.children = [_build(c, depth + 1, focal_id) for c in node.children]
    return ln


def _measure(ln: _LayoutNode) -> int:
    """后序计算每棵子树的宽度。"""
    if not ln.children:
        ln.subtree_width = ln.width
        return ln.subtree_width

    children_widths = [_measure(c) for c in ln.children]
    # 子树之间需要 SUBTREE_HGAP
    total = sum(children_widths) + SUBTREE_HGAP * (len(ln.children) - 1)
    ln.subtree_width = max(ln.width, total)
    return ln.subtree_width


def _position(ln: _LayoutNode, x_left: int, y_top: int) -> None:
    """前序定位:把以 ln 为根的子树左对齐到 (x_left, y_top)。

    ln.x = 子树水平居中 - 节点宽度/2。
    children 从 x_left 开始,按 subtree_width 累加铺开。
    """
    # 自身水平居中
    ln.x = x_left + (ln.subtree_width - ln.width) // 2
    ln.x = round4(ln.x)
    ln.y = y_top

    if not ln.children:
        return

    # 给每个子树分配横向区间
    cur_x = x_left
    child_y = y_top + ln.height + LEVEL_VGAP
    for child in ln.children:
        _position(child, cur_x, child_y)
        cur_x += child.subtree_width + SUBTREE_HGAP


def _collect(ln: _LayoutNode, acc: list[_LayoutNode]) -> None:
    acc.append(ln)
    for c in ln.children:
        _collect(c, acc)


def _max_depth(ln: _LayoutNode) -> int:
    if not ln.children:
        return ln.depth
    return max(_max_depth(c) for c in ln.children)


def _heights_at_depth(ln: _LayoutNode) -> dict[int, int]:
    """每层的最大节点高度,用于算下一层 y。"""
    out: dict[int, int] = {}
    nodes: list[_LayoutNode] = []
    _collect(ln, nodes)
    for n in nodes:
        out[n.depth] = max(out.get(n.depth, 0), n.height)
    return out


def _propagate_focal_to_branch(ln: _LayoutNode, focal_id: str | None) -> set[int]:
    """返回经过焦点节点的所有 (parent.depth, child_index) 路径,用于把对应连线染成 brand 色。

    简化:返回从 root 到 focal 节点路径上所有节点的 id 集合;后面画线时如果父子都在
    集合内,这条线就是 focal 色。
    """
    focal_ids: set[int] = set()
    if focal_id is None:
        return focal_ids

    def find_path(n: _LayoutNode, path: list[_LayoutNode]) -> bool:
        path.append(n)
        if n.src.id == focal_id:
            for p in path:
                focal_ids.add(id(p))
            return True
        for c in n.children:
            if find_path(c, path + []):
                return True
        return False

    find_path(ln, [])
    return focal_ids


def render(spec: DiagramSpec, style: Style) -> str:
    content = TreeContent.model_validate(spec.content)
    root_layout = _build(content.root, depth=0, focal_id=content.focal_id)

    # 1. 算各子树宽度
    _measure(root_layout)

    # 2. 定位:根放在 (LEFT_PAD, TOP_PAD)
    _position(root_layout, LEFT_PAD, TOP_PAD)

    # 3. 重新算 y(每层用该层最大高度,统一 baseline)
    layer_h = _heights_at_depth(root_layout)
    layer_y: dict[int, int] = {}
    cur_y = TOP_PAD
    for d in sorted(layer_h.keys()):
        layer_y[d] = cur_y
        cur_y += layer_h[d] + LEVEL_VGAP
    # 写回
    nodes: list[_LayoutNode] = []
    _collect(root_layout, nodes)
    for n in nodes:
        n.y = layer_y[n.depth]

    # 4. viewBox
    max_x = max(n.x + n.width for n in nodes)
    view_w = align4(max_x + RIGHT_PAD)
    max_y = max(n.y + n.height for n in nodes)
    view_h = align4(max_y + BOTTOM_PAD)
    # 兜底最小尺寸
    view_w = max(view_w, 720)
    view_h = max(view_h, 320)

    # 5. focal 路径
    focal_set = _propagate_focal_to_branch(root_layout, content.focal_id)

    # ---------- 拼 SVG ----------
    parts: list[str] = []
    parts.append(background_block(style, view_w, view_h, with_dots=True))
    parts.append(title_text(spec.title, view_w, style))

    # 连线:对每个有子节点的节点画 parent→junction→children
    for n in nodes:
        if not n.children:
            continue
        parent_bottom_x = n.x + n.width // 2
        parent_bottom_y = n.y + n.height
        # 子节点 y(都一样,因为同层)
        child_top_y = n.children[0].y
        junction_y = (parent_bottom_y + child_top_y) // 2
        # 父→junction
        is_parent_focal_link = id(n) in focal_set
        parts.append(
            line_segment(
                parent_bottom_x, parent_bottom_y, parent_bottom_x, junction_y,
                style, focal=is_parent_focal_link
            )
        )
        if len(n.children) > 1:
            # 横向连线
            xs = [c.x + c.width // 2 for c in n.children]
            parts.append(
                line_segment(min(xs), junction_y, max(xs), junction_y, style, focal=is_parent_focal_link)
            )
        # junction→各子节点 + 箭头尖
        for c in n.children:
            cx = c.x + c.width // 2
            is_focal_link = id(n) in focal_set and id(c) in focal_set
            parts.append(
                line_segment(cx, junction_y, cx, child_top_y, style, focal=is_focal_link)
            )
            parts.append(chevron(cx, child_top_y, style, focal=is_focal_link))

    # 节点
    for n in nodes:
        box = NodeBox(
            x=n.x,
            y=n.y,
            width=n.width,
            height=n.height,
            label=n.src.label,
            sublabel=n.src.sublabel,
            type_tag=n.src.type_tag,
            is_focal=n.is_focal,
            is_external=False,
        )
        parts.extend(node_rect(box, style))

    # caption
    if spec.caption:
        parts.append(caption_text(spec.caption, view_w, view_h, style))

    body = "\n".join(parts)
    return svg_envelope(view_w=view_w, view_h=view_h, body=body)


# 暴露给 dispatcher
CONTENT_SCHEMA = TreeContent
