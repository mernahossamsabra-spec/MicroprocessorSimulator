
import sys

from PySide6.QtWidgets import QApplication

from gui.main_window import MainWindow
from gui.styles import STYLE_SHEET


def main():

    app = QApplication(sys.argv)

    app.setStyle("Fusion")

    app.setStyleSheet(STYLE_SHEET)

    window = MainWindow()

    window.showMaximized()

    sys.exit(app.exec())


if __name__ == "__main__":

    main()
