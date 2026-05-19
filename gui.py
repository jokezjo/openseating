import sys
import numpy as np

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QMainWindow,
    QHBoxLayout,
    QWidget,
    QVBoxLayout,
    QLabel,
    QApplication,
    QPushButton,
)


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()

        self.initUI()

    def initUI(self):

        lbl1 = QLabel("ZetCode", self)
        lbl1.move(15, 10)

        self.setGeometry(300, 300, 1600, 900)
        self.setWindowTitle("Stuhl Kreis")
        self.show()


class BasicWindow(QWidget):

    def __init__(self):
        super().__init__()

        self.initUI()

    def initUI(self):

        add_table_button = QPushButton("Add")
        edit_table_button = QPushButton("Edit")
        remove_table_button = QPushButton("Remove")

        hbox = QHBoxLayout()
        hbox.addStretch(1)
        hbox.addWidget(add_table_button)
        hbox.addWidget(edit_table_button)
        hbox.addWidget(remove_table_button)

        vbox = QVBoxLayout()
        vbox.addStretch(1)
        vbox.addLayout(hbox)

        self.setLayout(vbox)

        self.setGeometry(300, 300, 560, 360)
        self.setWindowTitle("Table")
        self.show()


def main():

    app = QApplication(sys.argv)
    ex = BasicWindow()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
