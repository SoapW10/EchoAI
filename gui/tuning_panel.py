from PyQt6.QtCore import pyqtSignal, Qt
from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout,
    QLabel, QSlider, QPushButton,
)

from i18n import tr


class _SliderRow(QWidget):
    value_changed = pyqtSignal(int)

    def __init__(self, label: str, default: int, min_val: int, max_val: int, parent=None):
        super().__init__(parent)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)

        name_label = QLabel(label)
        name_label.setFixedWidth(80)
        layout.addWidget(name_label)

        self._slider = QSlider(Qt.Orientation.Horizontal)
        self._slider.setRange(min_val, max_val)
        self._slider.setValue(default)
        layout.addWidget(self._slider, stretch=1)

        self._value_label = QLabel(str(default))
        self._value_label.setFixedWidth(36)
        self._value_label.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        layout.addWidget(self._value_label)

        self._slider.valueChanged.connect(self._on_change)

    def _on_change(self, v: int):
        self._value_label.setText(str(v))
        self.value_changed.emit(v)

    def set_value(self, v: int):
        self._slider.setValue(v)

    def value(self) -> int:
        return self._slider.value()


class TuningPanel(QWidget):
    # brightness, contrast, black_level, gamma (as float)
    tuning_changed = pyqtSignal(int, int, int, float)

    def __init__(self, parent=None):
        super().__init__(parent)

        self._factory = {
            "brightness": 0,
            "contrast": 10,
            "black_level": -5,
            "gamma": 1.0,
        }

        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(8)

        self._brightness = _SliderRow(tr("Brightness"), 0, -100, 100)
        layout.addWidget(self._brightness)

        self._contrast = _SliderRow(tr("Contrast"), 10, -100, 100)
        layout.addWidget(self._contrast)

        self._black_level = _SliderRow(tr("Black Level"), -5, -100, 100)
        layout.addWidget(self._black_level)

        # Gamma row (separate because display format differs: show as float)
        gamma_row = QHBoxLayout()
        gamma_row.setContentsMargins(0, 0, 0, 0)
        gamma_row.setSpacing(6)

        gamma_name_label = QLabel(tr("Gamma"))
        gamma_name_label.setFixedWidth(80)
        gamma_row.addWidget(gamma_name_label)

        self._gamma_slider = QSlider(Qt.Orientation.Horizontal)
        self._gamma_slider.setRange(10, 300)
        self._gamma_slider.setValue(100)
        gamma_row.addWidget(self._gamma_slider, stretch=1)

        self._gamma_label = QLabel("1.00")
        self._gamma_label.setFixedWidth(36)
        self._gamma_label.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        gamma_row.addWidget(self._gamma_label)

        gamma_widget = QWidget()
        gamma_widget.setLayout(gamma_row)
        layout.addWidget(gamma_widget)

        self._brightness.value_changed.connect(lambda _: self._emit())
        self._contrast.value_changed.connect(lambda _: self._emit())
        self._black_level.value_changed.connect(lambda _: self._emit())
        self._gamma_slider.valueChanged.connect(self._on_gamma_change)

        reset_btn = QPushButton(tr("↺  Reset to Original"))
        reset_btn.clicked.connect(self.reset_to_factory)
        layout.addWidget(reset_btn)

        layout.addStretch()

    def set_factory_defaults(self, brightness: int, contrast: int, black_level: int, gamma: float):
        self._factory = {
            "brightness": brightness,
            "contrast": contrast,
            "black_level": black_level,
            "gamma": gamma,
        }

    def reset_to_factory(self):
        self._brightness.blockSignals(True)
        self._contrast.blockSignals(True)
        self._black_level.blockSignals(True)
        self._gamma_slider.blockSignals(True)

        self._brightness.set_value(self._factory["brightness"])
        self._contrast.set_value(self._factory["contrast"])
        self._black_level.set_value(self._factory["black_level"])

        gamma_int = round(self._factory["gamma"] * 100)
        self._gamma_slider.setValue(gamma_int)
        self._gamma_label.setText(f"{gamma_int / 100:.2f}")

        self._brightness.blockSignals(False)
        self._contrast.blockSignals(False)
        self._black_level.blockSignals(False)
        self._gamma_slider.blockSignals(False)

        self._emit()

    def get_current(self) -> tuple:
        b = self._brightness.value()
        c = self._contrast.value()
        bl = self._black_level.value()
        gamma = self._gamma_slider.value() / 100.0
        return b, c, bl, gamma

    def set_current(self, brightness: int, contrast: int, black_level: int, gamma: float):
        self._brightness.blockSignals(True)
        self._contrast.blockSignals(True)
        self._black_level.blockSignals(True)
        self._gamma_slider.blockSignals(True)

        self._brightness.set_value(brightness)
        self._contrast.set_value(contrast)
        self._black_level.set_value(black_level)

        gamma_int = round(gamma * 100)
        self._gamma_slider.setValue(gamma_int)
        self._gamma_label.setText(f"{gamma_int / 100:.2f}")

        self._brightness.blockSignals(False)
        self._contrast.blockSignals(False)
        self._black_level.blockSignals(False)
        self._gamma_slider.blockSignals(False)

        self._emit()

    def _emit(self):
        b = self._brightness.value()
        c = self._contrast.value()
        bl = self._black_level.value()
        gamma = self._gamma_slider.value() / 100.0
        self.tuning_changed.emit(b, c, bl, gamma)

    def _on_gamma_change(self, v: int):
        self._gamma_label.setText(f"{v / 100:.2f}")
        self._emit()
