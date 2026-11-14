"""Keep tool windows usable at small sizes.

Tool windows get a manifest minimum size (often 400x300) that is smaller than
their layout's minimum.  Qt then squeezes the layout below its minimum, so
group boxes collapse, labels draw over buttons and button text is clipped.
Wrapping the central widget in a resizable scroll area keeps every control at
its real minimum size and scrolls instead.
"""

from __future__ import annotations

from PyQt5.QtWidgets import QFrame, QMainWindow, QScrollArea


def make_central_widget_scrollable(window: QMainWindow) -> QScrollArea | None:
    """Wrap *window*'s central widget in a resizable, frameless scroll area.

    Idempotent: returns the existing scroll area when already wrapped, and
    ``None`` when the window has no central widget.
    """
    central = window.centralWidget()
    if central is None:
        return None
    if isinstance(central, QScrollArea) and central.objectName() == "centralScrollArea":
        return central
    window.takeCentralWidget()
    scroll = QScrollArea(window)
    scroll.setObjectName("centralScrollArea")
    scroll.setWidgetResizable(True)
    scroll.setFrameShape(QFrame.NoFrame)
    scroll.setWidget(central)
    window.setCentralWidget(scroll)
    return scroll
