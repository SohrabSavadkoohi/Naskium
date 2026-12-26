from PyQt6.QtWidgets import QFrame, QScrollArea, QWidget


def make_scrollable(content_widget: QWidget) -> QScrollArea:
    """Wrap any QWidget inside a scroll area so the page is smoothly scrollable."""
    scroll = QScrollArea()
    scroll.setWidgetResizable(True)
    scroll.setFrameShape(QFrame.Shape.NoFrame)
    scroll.setWidget(content_widget)
    return scroll
