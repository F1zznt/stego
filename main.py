"""Запуск графического интерфейса трёх режимов стеганографии."""

import shutil
import sys
from contextlib import chdir
from pathlib import Path
from tempfile import TemporaryDirectory

from PySide6.QtCore import QEvent, QObject, Qt, QThread
from PySide6.QtGui import QPixmap
from PySide6.QtUiTools import QUiLoader
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QFileDialog,
    QLabel,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
)
from rezhim1 import OUTPUT_DIR, stego
from rezhim2 import ALGORITHMS, audio_lsb_extract, detect_image_format, detect_type, extract_image
from rezhim3 import attack_run


UI_DIR = Path(__file__).resolve().parent / "UI"
MEDIA_FILTER = "Медиа (*.png *.bmp *.tif *.tiff *.jpg *.jpeg *.wav);;Все файлы (*)"


class UiLoader(QUiLoader):
    def createWidget(self, class_name, parent=None, name=""):
        # По факту отличается только оформление, поэтому обычного QPushButton достаточно. Лень менять ахахах
        if class_name in ("CrossButton", "PlayButton"):
            class_name = "QPushButton"
        return super().createWidget(class_name, parent, name)


# подгружаем форму
def load_form(name):
    loader = UiLoader()
    form = loader.load(str(UI_DIR / name))
    if form is None:
        raise RuntimeError(loader.errorString())
    form.setFixedSize(form.size())
    return form


# скрываем текст
def hide_text(path, algorithm, message):
    filename = str(path)
    result = stego(algorithm, filename, detect_type(filename), message)
    output = Path(result).resolve()
    if output.parent != OUTPUT_DIR.resolve() or not output.is_file():
        raise ValueError(result)
    return output


# достаём скрытый текст
def find_text(path, algorithm):
    filename = str(path)
    if detect_type(filename) == "WAV":
        message = audio_lsb_extract(filename)
    else:
        message = extract_image(filename, algorithm)
    if not message:
        raise ValueError("Скрытый текст не найден")
    return message


# предпросмотр медиа
def preview(label, path):
    image = QPixmap(str(path)) if path.suffix.lower() != ".wav" else QPixmap()
    if image.isNull():
        label.setText(path.name)
    else:
        label.setPixmap(image.scaled(
            label.size(), Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        ))
    label.setToolTip(str(path))


# мммм потоки (чтобы приложение не зависало)
class Job(QThread):
    def __init__(self, operation, parent):
        super().__init__(parent)
        self.operation = operation
        self.result = None
        self.error = None

    def run(self):
        try:
            self.result = self.operation()
        except Exception as error:
            self.error = error


# собственно создание объекта приложения
class StegoApp(QObject):
    def __init__(self, initial_directory):
        super().__init__()
        self.initial_directory = initial_directory
        self.path = None
        self.job = None
        self.result = None

        self.window = load_form("mainWindow.ui")
        self.media = self.window.findChild(QLabel, "mediaLabel")
        self.message = self.window.findChild(QPlainTextEdit, "textInput")
        self.algorithms = self.window.findChild(QComboBox, "algosCombo")
        self.hide_button = self.window.findChild(QPushButton, "hideButton")
        self.find_button = self.window.findChild(QPushButton, "findButton")
        self.brute_button = self.window.findChild(QPushButton, "bruteButton")

        self.media.setText("Выбрать файл")
        self.media.setTextFormat(Qt.TextFormat.PlainText)
        self.media.setCursor(Qt.CursorShape.PointingHandCursor)
        self.media.setAcceptDrops(False)
        self.media.installEventFilter(self)
        self.window.installEventFilter(self)
        self.algorithms.clear()
        self.hide_button.clicked.connect(self.hide)
        self.find_button.clicked.connect(self.find)
        self.brute_button.clicked.connect(self.recover)

        self.output = load_form("outputWindow.ui")
        self.output.setParent(self.window, Qt.WindowType.Window)
        self.output.setWindowModality(Qt.WindowModality.WindowModal)
        self.output_media = self.output.findChild(QLabel, "mediaLabel")
        self.download_button = self.output.findChild(QPushButton, "downloadButton")
        self.copy_button = self.output.findChild(QPushButton, "copyButton")

        self.output_text = QPlainTextEdit(self.output_media.parentWidget())
        self.output_text.setGeometry(self.output_media.geometry())
        self.output_text.setReadOnly(True)
        self.output_text.setStyleSheet(self.output_media.styleSheet())
        self.output_media.setAcceptDrops(False)
        self.output_media.setTextFormat(Qt.TextFormat.PlainText)
        self.download_button.setToolTip("Сохранить результат")
        self.copy_button.setToolTip("Скопировать результат")
        self.download_button.clicked.connect(self.download)
        self.copy_button.clicked.connect(self.copy)
        self.set_actions()

    # открытие окна выбора файла при нажатии на область предпросмотра
    def eventFilter(self, watched, event):
        event_type = event.type()
        if self.job is not None:
            if watched is self.window and event_type == QEvent.Type.Close:
                event.ignore()
                return True
            return False

        if watched is not self.media:
            return False

        if event_type == QEvent.Type.MouseButtonRelease and event.button() == Qt.MouseButton.LeftButton:
            self.open_file()
            return True

        return False

    def open_file(self):
        directory = self.path.parent if self.path else self.initial_directory
        filename, _ = QFileDialog.getOpenFileName(
            self.window, "Открыть файл", str(directory), MEDIA_FILTER,
        )
        if filename:
            self.select_file(filename)

    def select_file(self, filename):
        try:
            kind = detect_type(filename)
            if kind == "WAV":
                algorithms = ["ALSB"]
            elif detect_image_format(filename) == "JPEG":
                algorithms = ["LSB"]
            else:
                algorithms = list(ALGORITHMS)
        except (OSError, ValueError) as error:
            self.show_error(error)
            return

        previous = self.algorithms.currentText()
        self.path = Path(filename).resolve()
        self.algorithms.clear()
        self.algorithms.addItems(algorithms)
        if previous in algorithms:
            self.algorithms.setCurrentText(previous)
        preview(self.media, self.path)
        self.set_actions()

    # переключение доступности кнопочек
    def set_actions(self):
        ready = self.path is not None and self.job is None
        for widget in (self.algorithms, self.hide_button, self.find_button, self.brute_button):
            widget.setEnabled(ready)
        self.media.setEnabled(self.job is None)

    # начало операции
    def start(self, operation):
        self.job = Job(operation, self)
        self.job.finished.connect(self.finish)
        self.window.setCursor(Qt.CursorShape.WaitCursor)
        self.set_actions()
        self.job.start()

    def hide(self):
        path, algorithm = self.path, self.algorithms.currentText()
        message = self.message.toPlainText()
        if not message.strip():
            self.show_error("Введите текст для скрытия")
            return

        self.start(lambda: hide_text(path, algorithm, message))

    def find(self):
        path, algorithm = self.path, self.algorithms.currentText()
        self.start(lambda: find_text(path, algorithm))

    def recover(self):
        path = self.path
        self.start(lambda: attack_run(str(path)))

    def finish(self):
        job = self.job
        self.job = None
        self.window.unsetCursor()
        self.set_actions()
        if job.error is not None:
            self.show_error(job.error)
        else:
            self.show_result(job.result)
        job.deleteLater()

    # показываем пользователю результат
    def show_result(self, result):
        self.result = result
        is_file = isinstance(result, Path)
        self.output_media.setVisible(is_file)
        self.output_text.setVisible(not is_file)
        self.copy_button.setVisible(not is_file)
        if is_file:
            preview(self.output_media, result)
        else:
            self.output_text.setPlainText(result)
        self.output.show()

    def copy(self):
        QApplication.clipboard().setText(self.result)

    # скачивание готового файла
    def download(self):
        result = self.result
        is_file = isinstance(result, Path)
        if is_file:
            extension = result.suffix
            name = self.path.stem + "_stego" + extension
            file_filter = f"Медиа (*{extension})"
        else:
            extension = ".txt"
            name = self.path.stem + ".txt"
            file_filter = "Текст (*.txt)"

        dialog = QFileDialog(self.output, "Сохранить результат", str(self.path.parent), file_filter)
        dialog.setAcceptMode(QFileDialog.AcceptMode.AcceptSave)
        dialog.setDefaultSuffix(extension[1:])
        dialog.selectFile(name)
        if not dialog.exec():
            return

        destination = Path(dialog.selectedFiles()[0])
        try:
            if is_file:
                shutil.copyfile(result, destination)
            else:
                destination.write_text(result, encoding="utf-8")
        except OSError as error:
            self.show_error(error, self.output)

    def show_error(self, error, parent=None):
        QMessageBox.warning(parent or self.window, "Ошибка", str(error))


def main():
    initial_directory = Path.cwd()
    app = QApplication(sys.argv)
    # Оба режима используют относительный каталог output.
    with TemporaryDirectory() as directory, chdir(directory):
        OUTPUT_DIR.mkdir()
        controller = StegoApp(initial_directory)
        controller.window.show()
        return app.exec()


if __name__ == "__main__":
    sys.exit(main())
