"""5-metric summary card strip for the AI panel header."""
from __future__ import annotations

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QFrame, QHBoxLayout, QLabel, QVBoxLayout, QWidget

_DEFAULT_METRICS = [
    ("最终动作", "—"),
    ("方向概率", "—"),
    ("关键上破", "—"),
    ("支撑区", "—"),
    ("耗时", "—"),
]

_FONT_MONO = '"Cascadia Mono", "Consolas", "Microsoft YaHei UI", monospace'


class _MetricCard(QFrame):
    """Single metric card with a label and a value."""

    def __init__(
        self,
        title: str,
        value: str = "—",
        *,
        primary: bool = False,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setStyleSheet(
            "background-color: #1c2128; "
            "border: 1px solid #30363d; "
            "border-radius: 6px;"
        )

        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 8, 10, 8)
        layout.setSpacing(4)
        layout.setAlignment(Qt.AlignmentFlag.AlignTop)

        self._title = QLabel(title)
        self._title.setStyleSheet("font-size: 11px; color: #8b949e;")
        layout.addWidget(self._title)

        self._value = QLabel(value)
        if primary:
            self._value.setStyleSheet(
                f"font-size: 14px; font-weight: bold; color: #86efac; font-family: {_FONT_MONO};"
            )
        else:
            self._value.setStyleSheet(
                f"font-size: 13px; font-weight: bold; color: #e6edf3; font-family: {_FONT_MONO};"
            )
        layout.addWidget(self._value)

    def set_value(self, text: str) -> None:
        """Update the displayed value."""
        self._value.setText(text)


class SummaryStrip(QWidget):
    """Horizontal strip of five metric cards.

    Parameters
    ----------
    parent:
        Optional parent widget.
    """

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("summaryStrip")
        self.setStyleSheet(
            "background-color: #161b22; border-bottom: 1px solid #30363d;"
        )

        layout = QHBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(8)
        layout.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)

        self._cards: list[_MetricCard] = []
        for idx, (title, value) in enumerate(_DEFAULT_METRICS):
            card = _MetricCard(title, value, primary=(idx == 0))
            layout.addWidget(card, stretch=1)
            self._cards.append(card)

    def set_metrics(self, metrics: dict[str, str]) -> None:
        """Update card values from a mapping.

        Parameters
        ----------
        metrics:
            Dict of ``{title: value}``. Only keys that match a card title are
            applied.
        """
        for card in self._cards:
            title = card._title.text()
            if title in metrics:
                card.set_value(metrics[title])

    def reset(self) -> None:
        """Reset every card value to the default em-dash."""
        for card in self._cards:
            card.set_value("—")
