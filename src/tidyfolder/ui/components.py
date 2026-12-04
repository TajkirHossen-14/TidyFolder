"""Small, reusable presentation widgets."""

from __future__ import annotations

from PySide6.QtCore import QEasingCurve, QPropertyAnimation, Qt, QTimer, Signal
from PySide6.QtWidgets import (
    QFrame,
    QGraphicsOpacityEffect,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from tidyfolder.ui.icons import notice_icon


class NoticeCard(QFrame):
    """An inline, dismissible notification with an optional action."""

    action_clicked = Signal()
    dismissed = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("NoticeCard")
        self.setProperty("tone", "info")
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Maximum)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self._colors: object | None = None
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self.dismiss)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(14, 12, 10, 12)
        layout.setSpacing(11)
        self.icon_label = QLabel()
        self.icon_label.setFixedSize(28, 28)
        self.icon_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.icon_label, 0, Qt.AlignmentFlag.AlignTop)

        text_column = QVBoxLayout()
        text_column.setSpacing(2)
        self.title_label = QLabel()
        self.title_label.setObjectName("NoticeTitle")
        self.title_label.setWordWrap(True)
        self.title_label.setTextFormat(Qt.TextFormat.PlainText)
        self.body_label = QLabel()
        self.body_label.setObjectName("NoticeBody")
        self.body_label.setWordWrap(True)
        self.body_label.setTextFormat(Qt.TextFormat.PlainText)
        text_column.addWidget(self.title_label)
        text_column.addWidget(self.body_label)
        layout.addLayout(text_column, 1)

        self.action_button = QPushButton()
        self.action_button.setProperty("role", "notice")
        self.action_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.action_button.clicked.connect(self.action_clicked)
        layout.addWidget(self.action_button, 0, Qt.AlignmentFlag.AlignVCenter)

        self.close_button = QPushButton("×")
        self.close_button.setObjectName("NoticeClose")
        self.close_button.setAccessibleName("Dismiss")
        self.close_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.close_button.setFixedSize(28, 28)
        self.close_button.clicked.connect(self.dismiss)
        layout.addWidget(self.close_button, 0, Qt.AlignmentFlag.AlignTop)

        self.action_button.hide()
        self.title_label.hide()
        self.hide()

    def apply_colors(self, colors: object) -> None:
        """Remember the active palette so the badge follows the theme."""
        self._colors = colors
        if self.isVisible():
            self._paint_icon()

    def show_notice(
        self,
        tone: str,
        title: str,
        body: str,
        action_text: str = "",
        timeout_ms: int = 0,
    ) -> None:
        """Populate and reveal the card, keeping all text plain and selectable."""
        self._timer.stop()
        self.setProperty("tone", tone)
        self.style().unpolish(self)
        self.style().polish(self)
        self.title_label.setText(title)
        self.title_label.setVisible(bool(title))
        self.body_label.setText(body)
        self.body_label.setVisible(bool(body))
        self.action_button.setText(action_text)
        self.action_button.setVisible(bool(action_text))
        self._paint_icon()
        self.show()
        self.raise_()
        if timeout_ms > 0:
            self._timer.start(timeout_ms)

    def dismiss(self) -> None:
        self._timer.stop()
        self.hide()
        self.dismissed.emit()

    def text(self) -> str:
        return self.body_label.text()

    def setText(self, text: str) -> None:
        self.title_label.hide()
        self.body_label.setText(text)

    def _paint_icon(self) -> None:
        tone = str(self.property("tone") or "info")
        color = {
            "success": getattr(self._colors, "success", "#047857"),
            "warning": getattr(self._colors, "warning", "#B54708"),
            "danger": getattr(self._colors, "danger", "#B42318"),
        }.get(tone, getattr(self._colors, "accent", "#1E3A8A"))
        self.icon_label.setPixmap(notice_icon(tone, color, 28))


class FadeStackedWidget(QStackedWidget):
    """A stacked widget that gently fades the incoming page in."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._animation: QPropertyAnimation | None = None
        self._effect: QGraphicsOpacityEffect | None = None
        self._target: QWidget | None = None

    def setCurrentIndex(self, index: int) -> None:  # noqa: N802
        changed = index != self.currentIndex()
        super().setCurrentIndex(index)
        if changed:
            self._fade_in(self.currentWidget())

    def _fade_in(self, page: QWidget | None) -> None:
        if page is None:
            return
        self._clear_effect()
        effect = QGraphicsOpacityEffect(page)
        effect.setOpacity(0.0)
        page.setGraphicsEffect(effect)
        animation = QPropertyAnimation(effect, b"opacity", self)
        animation.setDuration(150)
        animation.setStartValue(0.0)
        animation.setEndValue(1.0)
        animation.setEasingCurve(QEasingCurve.Type.OutCubic)
        animation.finished.connect(self._finish_fade)
        self._animation = animation
        self._effect = effect
        self._target = page
        animation.start()

    def _clear_effect(self) -> None:
        if self._animation is not None:
            self._animation.stop()
        target = self._target
        effect = self._effect
        self._animation = None
        self._effect = None
        self._target = None
        if target is not None and effect is not None and target.graphicsEffect() is effect:
            # Qt accepts None to detach the effect even though the stub only names an effect.
            target.setGraphicsEffect(None)  # type: ignore[arg-type]

    def _finish_fade(self) -> None:
        self._clear_effect()

