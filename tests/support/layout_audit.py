"""Automated layout audit for shown Qt windows.

``audit_window(window)`` inspects every visible descendant of a shown
top-level window and reports layout defects a user would see:

* ``clipped-text`` - button, check box, radio button, label, group-box title
  or tab text that does not fit in the space the widget actually got;
* ``overlap`` - visible, layout-managed sibling widgets whose geometries
  intersect;
* ``squeezed`` - a widget (typically a container whose layout cannot fit)
  that was given less than its minimum size, so its contents are clipped
  or drawn over each other;
* ``truncated-column`` - an item-view column whose text is elided although
  the view has spare room in another column;
* ``horizontal-scroll`` - a central scroll area (see
  ``src.gui.scroll_layout``) needs a horizontal scroll bar: vertical
  scrolling is acceptable, sideways scrolling is not;
* ``empty-window`` - a main window whose central area shows nothing;
* ``window-size`` - the window cannot be resized to the requested size.

Font metrics work on the ``offscreen`` platform, so the audit runs headless.

Widgets that deliberately elide or clip may opt out by setting the dynamic
property ``layoutAuditSkip`` to ``True``.  Labels whose text was elided on
purpose (ends with an ellipsis and carries the full text as a tooltip) and
word-wrapped labels are not reported for width.
"""

from __future__ import annotations

from collections.abc import Iterable, Iterator
from dataclasses import dataclass

from PyQt5.QtCore import QRect, QSize, Qt
from PyQt5.QtGui import QIcon
from PyQt5.QtWidgets import (
    QAbstractButton,
    QAbstractItemView,
    QAbstractScrollArea,
    QApplication,
    QCheckBox,
    QComboBox,
    QFocusFrame,
    QGroupBox,
    QHeaderView,
    QLabel,
    QLayout,
    QMainWindow,
    QMenu,
    QPushButton,
    QRadioButton,
    QRubberBand,
    QScrollArea,
    QScrollBar,
    QSizeGrip,
    QSizePolicy,
    QSplitter,
    QSplitterHandle,
    QStatusBar,
    QStyle,
    QStyleOptionButton,
    QTabBar,
    QTableView,
    QTabWidget,
    QToolButton,
    QTreeView,
    QWidget,
)

#: Pixels of slack before a difference counts as a defect.
TOLERANCE = 1
#: Overlaps smaller than this (in both directions) are frame/margin artefacts.
OVERLAP_TOLERANCE = 3
_ELLIPSIS = ("…", "...")


@dataclass(frozen=True)
class LayoutDefect:
    kind: str
    widget: str
    detail: str

    def __str__(self) -> str:
        return f"[{self.kind}] {self.widget}: {self.detail}"


# --------------------------------------------------------------------------- helpers
def describe(widget: QWidget) -> str:
    """Short, stable description: class, object name and visible text."""

    parts = [type(widget).__name__]
    if widget.objectName():
        parts.append(f"#{widget.objectName()}")
    text = _widget_text(widget)
    if text:
        snippet = " ".join(text.split())
        parts.append(repr(snippet[:40] + ("..." if len(snippet) > 40 else "")))
    owner = widget.parentWidget()
    while owner is not None and not owner.isWindow():
        if isinstance(owner, QGroupBox) and owner.title():
            parts.append(f"in group {owner.title()!r}")
            break
        owner = owner.parentWidget()
    return " ".join(parts)


def _widget_text(widget: QWidget) -> str:
    if isinstance(widget, (QAbstractButton, QLabel)):
        return widget.text()
    if isinstance(widget, QGroupBox):
        return widget.title()
    return ""


def _plain(text: str) -> str:
    """Button text as drawn: mnemonic ampersands removed."""

    return text.replace("&&", "\x00").replace("&", "").replace("\x00", "&")


def _skipped(widget: QWidget) -> bool:
    return bool(widget.property("layoutAuditSkip"))


def _visible_descendants(root: QWidget) -> Iterator[QWidget]:
    for widget in root.findChildren(QWidget):
        if widget.isWindow() or not widget.isVisible():
            continue
        if isinstance(widget, (QMenu, QRubberBand, QFocusFrame, QSizeGrip)):
            continue
        yield widget


def _collapsed_in_splitter(widget: QWidget) -> bool:
    parent = widget.parentWidget()
    return isinstance(parent, QSplitter) and (widget.width() == 0 or widget.height() == 0)


def _smart_min(widget: QWidget) -> QSize:
    """The minimum size a layout honours for *widget* (Qt's qSmartMinSize)."""

    hint = widget.minimumSizeHint()
    size_hint = widget.sizeHint()
    policy = widget.sizePolicy()
    width = height = 0
    if policy.horizontalPolicy() != QSizePolicy.Ignored:
        if policy.horizontalPolicy() & QSizePolicy.ShrinkFlag:
            width = hint.width()
        else:
            width = max(size_hint.width(), hint.width())
    if policy.verticalPolicy() != QSizePolicy.Ignored:
        if policy.verticalPolicy() & QSizePolicy.ShrinkFlag:
            height = hint.height()
        else:
            height = max(size_hint.height(), hint.height())
    if widget.minimumWidth() > 0:
        width = widget.minimumWidth()
    if widget.minimumHeight() > 0:
        height = widget.minimumHeight()
    width = min(width, widget.maximumWidth())
    height = min(height, widget.maximumHeight())
    return QSize(max(width, 0), max(height, 0))


def _height_needed(widget: QWidget) -> int:
    """Minimum height *widget* needs at its current width."""

    needed = _smart_min(widget).height()
    if widget.hasHeightForWidth():
        layout = widget.layout()
        hfw = widget.heightForWidth(widget.width())
        if layout is not None and layout.hasHeightForWidth():
            hfw = max(hfw, layout.totalHeightForWidth(widget.width()))
        if hfw > 0 and widget.sizePolicy().verticalPolicy() != QSizePolicy.Ignored:
            needed = max(needed, min(hfw, widget.maximumHeight()))
    return needed


def _layout_widgets(layout: QLayout | None) -> set[int]:
    managed: set[int] = set()
    if layout is None:
        return managed
    for index in range(layout.count()):
        item = layout.itemAt(index)
        if item is None:
            continue
        if item.widget() is not None:
            managed.add(id(item.widget()))
        elif item.layout() is not None:
            managed |= _layout_widgets(item.layout())
    return managed


# --------------------------------------------------------------------------- checks
def _button_text_overflow(button: QAbstractButton) -> int:
    """Pixels by which a push/tool button's text (+icon) exceeds its room."""

    text = _plain(button.text())
    if not text:
        return 0
    if isinstance(button, QToolButton):
        if button.toolButtonStyle() == Qt.ToolButtonStyle.ToolButtonIconOnly and not button.icon().isNull():
            return 0
        return button.sizeHint().width() - button.width()
    fm = button.fontMetrics()
    content = max(fm.horizontalAdvance(line) for line in text.split("\n"))
    if not button.icon().isNull():
        content += button.iconSize().width() + 4
    needed = button.sizeHint().width()
    if isinstance(button, QPushButton):
        option = QStyleOptionButton()
        try:
            button.initStyleOption(option)
        except (AttributeError, RuntimeError, TypeError):  # pragma: no cover - C++-created button
            return needed - button.width()
        # Size of the contents plus the style's (or style sheet's) padding,
        # border and min-width - but without the style's cosmetic minimum
        # width for text buttons, which does not clip anything.
        option.text = ""
        option.icon = QIcon()
        style = button.style()
        if style is not None:
            needed = style.sizeFromContents(QStyle.ContentsType.CT_PushButton, option,
                                            QSize(content, fm.height()), button).width()
    return needed - button.width()


def _check_text(widget: QWidget) -> Iterator[LayoutDefect]:
    if isinstance(widget, (QCheckBox, QRadioButton)):
        if widget.text() and widget.width() < widget.sizeHint().width() - TOLERANCE:
            yield LayoutDefect("clipped-text", describe(widget),
                               f"width {widget.width()} < needed {widget.sizeHint().width()}")
    elif isinstance(widget, QAbstractButton):
        overflow = _button_text_overflow(widget)
        if overflow > TOLERANCE:
            yield LayoutDefect("clipped-text", describe(widget), f"text exceeds the button by {overflow}px")
    elif isinstance(widget, QLabel):
        if not widget.text() or widget.pixmap() is not None:
            return
        text = widget.text()
        if not widget.wordWrap():
            if text.rstrip().endswith(_ELLIPSIS) and widget.toolTip():
                return  # elided on purpose, full text in the tooltip
            needed = widget.minimumSizeHint().width()
            if widget.width() < needed - TOLERANCE:
                yield LayoutDefect("clipped-text", describe(widget),
                                   f"width {widget.width()} < text width {needed}")
        else:
            needed_w = widget.minimumSizeHint().width()
            if widget.width() < needed_w - TOLERANCE:
                yield LayoutDefect("clipped-text", describe(widget),
                                   f"width {widget.width()} < longest word {needed_w}")
        needed_h = widget.heightForWidth(widget.width()) if widget.wordWrap() else \
            widget.minimumSizeHint().height()
        if needed_h > 0 and widget.height() < needed_h - TOLERANCE:
            yield LayoutDefect("clipped-text", describe(widget),
                               f"height {widget.height()} < text height {needed_h}")
    elif isinstance(widget, QGroupBox) and widget.title():
        fm = widget.fontMetrics()
        needed = fm.horizontalAdvance(_plain(widget.title()))
        style = widget.style()
        if widget.isCheckable() and style is not None:
            needed += style.pixelMetric(QStyle.PixelMetric.PM_IndicatorWidth)
        if widget.width() < needed - TOLERANCE:
            yield LayoutDefect("clipped-text", describe(widget),
                               f"title needs {needed}px, group is {widget.width()}px")


def _check_tabbar(bar: QTabBar) -> Iterator[LayoutDefect]:
    if bar.count() == 0:
        return
    horizontal = bar.shape() in (QTabBar.RoundedNorth, QTabBar.RoundedSouth,
                                 QTabBar.TriangularNorth, QTabBar.TriangularSouth)
    hint = bar.sizeHint()
    have, need = (bar.width(), hint.width()) if horizontal else (bar.height(), hint.height())
    names = ", ".join(repr(bar.tabText(i)) for i in range(bar.count()))
    if need > have + TOLERANCE:
        yield LayoutDefect("clipped-text", f"QTabBar [{names}]",
                           f"tabs need {need}px but the bar is {have}px (tabs scrolled out or elided)")
        return
    fm = bar.fontMetrics()
    for index in range(bar.count()):
        rect = bar.tabRect(index)
        text_w = fm.horizontalAdvance(_plain(bar.tabText(index)))
        if horizontal and rect.width() < text_w:
            yield LayoutDefect("clipped-text", f"tab {bar.tabText(index)!r}",
                               f"tab is {rect.width()}px, text needs {text_w}px")


def _check_status_message(bar: QStatusBar) -> Iterator[LayoutDefect]:
    message = bar.currentMessage()
    if not message:
        return
    needed = bar.fontMetrics().horizontalAdvance(message)
    # QStatusBar draws temporary messages with a few pixels of margin and the
    # size grip on the right.
    grip = 16 if bar.isSizeGripEnabled() else 0
    room = bar.width() - 8 - grip
    if needed > room + TOLERANCE:
        yield LayoutDefect("clipped-text", f"status message {message[:40]!r}",
                           f"message needs {needed}px, status bar has {room}px")


def _check_columns(view: QAbstractItemView) -> Iterator[LayoutDefect]:
    header: QHeaderView | None
    if isinstance(view, QTreeView):
        header = view.header()
    elif isinstance(view, QTableView):
        header = view.horizontalHeader()
    else:
        return
    model = view.model()
    style = header.style() if header is not None else None
    viewport = view.viewport()
    if header is None or header.isHidden() or model is None or style is None or viewport is None:
        return
    columns = [c for c in range(header.count()) if not header.isSectionHidden(c)]
    if len(columns) < 2:
        return
    fm = header.fontMetrics()
    margin = style.pixelMetric(QStyle.PixelMetric.PM_HeaderMargin, None, header)

    def label_of(column: int) -> str:
        return str(model.headerData(column, Qt.Orientation.Horizontal,
                                    Qt.ItemDataRole.DisplayRole) or "")

    def needed(column: int) -> int:
        label = label_of(column)
        return max(view.sizeHintForColumn(column), fm.horizontalAdvance(label) + 2 * margin)

    last = header.logicalIndex(header.count() - 1)
    stretched = header.stretchLastSection() and last in columns
    if stretched:
        spare = header.sectionSize(last) - needed(last)
    else:
        spare = viewport.width() - header.length()
    for column in columns:
        if column == last and stretched:
            continue
        want = needed(column)
        have = header.sectionSize(column)
        if have < want - TOLERANCE and spare >= want - have:
            label = label_of(column)
            yield LayoutDefect("truncated-column", f"{type(view).__name__} column {label!r}",
                               f"column is {have}px, contents need {want}px while {spare}px are unused")


def _check_squeezed(widget: QWidget) -> Iterator[LayoutDefect]:
    if isinstance(widget, (QScrollBar, QSplitterHandle, QTabBar, QHeaderView)) or _collapsed_in_splitter(widget):
        return
    if widget.objectName().startswith("qt_"):
        return
    if isinstance(widget, QScrollArea) and widget.objectName() == "centralScrollArea":
        bar = widget.horizontalScrollBar()
        overflow = bar.maximum() if bar is not None else 0
        if overflow > 0:
            yield LayoutDefect("horizontal-scroll", describe(widget.window() or widget),
                               f"content is {overflow}px wider than the window")
    if isinstance(widget, QLabel):
        return  # judged on its text by _check_text
    minimum = _smart_min(widget)
    need_h = _height_needed(widget)
    if widget.height() < need_h - TOLERANCE:
        yield LayoutDefect("squeezed", describe(widget), f"height {widget.height()} < minimum {need_h}")
    if isinstance(widget, QAbstractButton):
        return  # width is judged on the text, not the style's minimum button width
    if isinstance(widget, QComboBox):
        # The minimum hint of a combo box is its longest item; shorter is fine
        # as long as the current text fits.
        current = widget.fontMetrics().horizontalAdvance(widget.currentText())
        room = widget.width() - (widget.minimumSizeHint().width()
                                 - _longest_combo_item(widget))
        if current > room + TOLERANCE:
            yield LayoutDefect("clipped-text", describe(widget) + f" {widget.currentText()!r}",
                               f"current text needs {current}px, has {room}px")
        return
    if widget.width() < minimum.width() - TOLERANCE:
        yield LayoutDefect("squeezed", describe(widget), f"width {widget.width()} < minimum {minimum.width()}")


def _longest_combo_item(combo: QComboBox) -> int:
    fm = combo.fontMetrics()
    widths = [fm.horizontalAdvance(combo.itemText(i)) for i in range(combo.count())]
    return max(widths, default=0)


def _check_overlaps(widget: QWidget) -> Iterator[LayoutDefect]:
    if isinstance(widget, (QAbstractScrollArea, QSplitter)):
        return  # internal viewport/scroll-bar/handle children
    managed = _layout_widgets(widget.layout())
    if not managed:
        return
    children = [
        child for child in widget.children()
        if isinstance(child, QWidget) and not child.isWindow() and child.isVisible()
        and not isinstance(child, (QRubberBand, QFocusFrame, QSizeGrip))
        and not child.objectName().startswith("qt_") and not _skipped(child)
        and child.width() > 0 and child.height() > 0
    ]
    for index, first in enumerate(children):
        for second in children[index + 1:]:
            if id(first) not in managed and id(second) not in managed:
                continue
            overlap: QRect = first.geometry().intersected(second.geometry())
            if overlap.width() > OVERLAP_TOLERANCE and overlap.height() > OVERLAP_TOLERANCE:
                yield LayoutDefect("overlap", describe(first),
                                   f"overlaps {describe(second)} by {overlap.width()}x{overlap.height()}")


# --------------------------------------------------------------------------- entry points
def audit_widget_tree(root: QWidget) -> list[LayoutDefect]:
    """Audit *root* and its visible descendants as currently laid out."""

    defects: list[LayoutDefect] = []
    widgets: Iterable[QWidget] = [root, *_visible_descendants(root)] if not root.isWindow() \
        else list(_visible_descendants(root))
    for widget in widgets:
        if _skipped(widget) or not widget.isVisible():
            continue
        defects.extend(_check_text(widget))
        defects.extend(_check_squeezed(widget))
        defects.extend(_check_overlaps(widget))
        if isinstance(widget, QTabBar):
            defects.extend(_check_tabbar(widget))
        if isinstance(widget, QStatusBar):
            defects.extend(_check_status_message(widget))
        if isinstance(widget, (QTreeView, QTableView)):
            defects.extend(_check_columns(widget))
    if root.isWindow():
        defects.extend(_check_overlaps(root))
    return defects


def audit_window(window: QWidget, size: tuple[int, int] = (800, 600), *,
                 all_tabs: bool = True) -> list[LayoutDefect]:
    """Resize the shown *window* to *size* and report its layout defects.

    With *all_tabs* every page of every tab widget is visited (and the
    previously current page restored), so hidden pages are audited too.
    """

    window.resize(*size)
    _settle()
    defects: list[LayoutDefect] = []
    width, height = size
    if window.width() > width or window.height() > height:
        defects.append(LayoutDefect("window-size", describe(window),
                                    f"cannot shrink to {width}x{height}: got {window.width()}x{window.height()}"))
    defects.extend(_check_not_empty(window))
    defects.extend(audit_widget_tree(window))
    if all_tabs:
        defects.extend(_audit_tab_pages(window, set()))
    unique: dict[str, LayoutDefect] = {}
    for defect in defects:
        unique.setdefault(str(defect), defect)
    return list(unique.values())


def _check_not_empty(window: QWidget) -> Iterator[LayoutDefect]:
    """A main window whose central area shows nothing at all is broken."""

    if not isinstance(window, QMainWindow):
        return
    central = window.centralWidget()
    if isinstance(central, QScrollArea) and central.widget() is not None:
        central = central.widget()
    if central is None or (type(central) is QWidget
                           and not any(True for _ in _visible_descendants(central))):
        yield LayoutDefect("empty-window", describe(window), "the central area shows no widgets")


def _audit_tab_pages(root: QWidget, seen: set[int]) -> list[LayoutDefect]:
    defects: list[LayoutDefect] = []
    for tabs in root.findChildren(QTabWidget):
        if id(tabs) in seen or not tabs.isVisible():
            continue
        seen.add(id(tabs))
        original = tabs.currentIndex()
        for index in range(tabs.count()):
            if index == original or not tabs.isTabEnabled(index):
                continue
            tabs.setCurrentIndex(index)
            _settle()
            page = tabs.widget(index)
            if page is None:
                continue
            defects.extend(audit_widget_tree(page))
            defects.extend(_audit_tab_pages(page, seen))
        tabs.setCurrentIndex(original)
        _settle()
    return defects


def _settle() -> None:
    for _ in range(3):
        QApplication.processEvents()
