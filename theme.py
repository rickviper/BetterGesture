"""Shared styling and pixel artwork for the native Qt interface."""
from PyQt6.QtCore import Qt
from PyQt6.QtGui import QColor, QFont, QPainter, QPixmap
from PyQt6.QtWidgets import QLabel

INK = "#151716"
SURFACE = "#1d201f"
LINE = "#373b38"
TEXT = "#f2eee3"
MUTED = "#a6ada7"
ORANGE = "#ff995c"
MINT = "#95dfb6"


def font(size, bold=False, mono=False):
    face = QFont("Consolas" if mono else "Segoe UI")
    face.setPixelSize(size)
    face.setBold(bold)
    return face


def label(text, style="caption"):
    widget = QLabel(text)
    widget.setObjectName(style)
    return widget


def palm(scale):
    """Draw the app mark at integer pixel sizes."""
    sprite = (
        "        ++        ",
        "     ++ +# ++     ",
        "     +# +# +#     ",
        "     +# +# +# ++  ",
        "     +# +# +# +#  ",
        "     +# +# +# +#  ",
        "     +# +# +# +#  ",
        " ++  +##########  ",
        " +#  +##########  ",
        " +## +##########  ",
        "  +#######::::##  ",
        "  +#####::#####:  ",
        "   +###:#######:  ",
        "    +#########:   ",
        "     +#######:    ",
        "      +#####:     ",
        "      :::::::     ",
    )
    pixmap = QPixmap(18 * scale, 17 * scale)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    colors = {"+": "#ffd19c", "#": ORANGE, ":": "#bd5e38"}
    for y, row in enumerate(sprite):
        for x, pixel in enumerate(row):
            if pixel in colors:
                painter.fillRect(x * scale, y * scale, scale, scale, QColor(colors[pixel]))
    painter.end()
    return pixmap


STYLE = """
QMainWindow, QDialog, QMessageBox, QMenuBar, QStatusBar { background: #151716; }
QWidget { color: #f2eee3; font: 13px "Segoe UI"; selection-background-color: #734126; }
QLabel { background: transparent; }
QLabel#brand { font: bold 24px "Segoe UI"; }
QLabel#caption, QLabel#section, QLabel#metric, QStatusBar {
    font: 12px "Consolas"; color: #a6ada7;
}
QLabel#section { font: bold 13px "Consolas"; color: #f2eee3; }
QLabel#metric { font: bold 18px "Consolas"; color: #f2eee3; }
QLabel#accent { font: bold 12px "Consolas"; color: #ff995c; }
QWidget#readout { background: #1d201f; border: 1px solid #373b38; border-radius: 5px; }
QPushButton {
    background: #242725; border: 1px solid #474d48; border-radius: 4px;
    padding: 7px 14px; font: bold 13px "Segoe UI"; min-height: 17px;
}
QPushButton:hover { background: #323633; border-color: #7e8881; }
QPushButton:pressed { background: #111312; }
QPushButton:focus, QListWidget:focus, QCheckBox:focus { border: 1px solid #ff995c; }
QPushButton:disabled { background: #1a1c1b; color: #828982; border-color: #303430; }
QPushButton#primary, QDialogButtonBox QPushButton:default {
    background: #ff995c; border-color: #ff995c; color: #201911;
}
QPushButton#primary:hover, QDialogButtonBox QPushButton:default:hover { background: #ffb07d; }
QPushButton#primary:pressed { background: #db7b42; }
QPushButton#primary:focus { border-color: #fff2d9; }
QPushButton#primary:disabled { background: #5a402f; border-color: #5a402f; color: #ffdfc5; }
QGroupBox {
    border: 1px solid #373b38; border-radius: 5px; margin-top: 10px;
    padding: 12px 6px 4px; font: bold 13px "Consolas"; color: #ff995c;
}
QGroupBox::title { subcontrol-origin: margin; left: 12px; padding: 0 6px; }
QLineEdit, QTextEdit, QComboBox {
    background: #202321; border: 1px solid #484e49; border-radius: 3px;
    padding: 5px 8px; min-height: 18px; color: #f2eee3;
}
QLineEdit:focus, QTextEdit:focus, QComboBox:focus {
    border-color: #ff995c;
}
QSpinBox, QDoubleSpinBox { min-height: 30px; }
QComboBox QAbstractItemView, QMenu, QToolTip {
    background: #242725; color: #f2eee3; border: 1px solid #474d48;
    selection-background-color: #704028; padding: 4px;
}
QMenu::item { padding: 6px 26px 6px 10px; }
QMenu::item:selected, QMenuBar::item:selected { background: #433126; color: #ffbd93; }
QMenuBar::item { padding: 4px 9px; color: #bfc4bd; }
QListWidget { background: #1d201f; border: 1px solid #373b38; border-radius: 5px; outline: none; }
QTabWidget::pane { border: 1px solid #373b38; padding: 10px; }
QTabBar::tab { padding: 10px 16px; background: #1d201f; color: #c2c7bf; }
QTabBar::tab:hover { background: #303430; }
QTabBar::tab:selected { background: #433126; color: #ffb07d; border-bottom: 2px solid #ff995c; }
QStatusBar { border-top: 1px solid #373b38; }
QStatusBar::item { border: 0; }
QScrollBar:vertical { background: #1d201f; width: 8px; }
QScrollBar::handle:vertical { background: #555c56; min-height: 28px; border-radius: 3px; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
QSplitter::handle { background: transparent; }
"""
