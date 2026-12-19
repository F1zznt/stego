"""Запуск графического интерфейса трёх режимов стеганографии."""

import argparse
import shutil
import sys
from contextlib import chdir
from pathlib import Path
from tempfile import TemporaryDirectory

from PySide6.QtCore import QEvent, QObject, Qt, QThread
from PySide6.QtGui import QImageReader, QPixmap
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
from rezhim2 import (
    ALGORITHMS,
    audio_lsb_extract,
    detect_type,
    extract_image,
)
from rezhim3 import attack_run


UI_DIR = Path(__file__).resolve().parent / "UI"
MEDIA_FILTER = (
    "Медиа (*.png *.bmp *.tif *.tiff *.jpg *.jpeg *.wav);;Все файлы (*)"
)


class UiLoader(QUiLoader):
    """Загрузчик форм Qt Designer с подстановкой обычных кнопок."""

    def createWidget(self, class_name, parent=None, name=""):
        """Создаёт виджет при загрузке формы Qt Designer.

        Args:
            class_name (str): имя класса виджета в файле формы.
            parent (QWidget | None): родительский виджет.
            name (str): имя объекта в форме.

        Returns:
            QWidget | None: виджет или None при ошибке создания.
        """
        # Формы ссылаются на C++-кнопки, оформленные в файлах .ui.
        if class_name in ("CrossButton", "PlayButton"):
            class_name = "QPushButton"
        return super().createWidget(class_name, parent, name)


def load_form(path):
    """Загружает форму Qt и фиксирует размер окна.

    Args:
        path (Path): путь к файлу формы, например UI/mainWindow.ui.

    Returns:
        QWidget: корневой виджет формы.

    Raises:
        RuntimeError: Qt не удалось загрузить форму.
    """
    loader = UiLoader()
    form = loader.load(path.as_posix())
    if form is None:
        raise RuntimeError(loader.errorString())
    form.setFixedSize(form.size())
    return form


def hide_text(path, algorithm, message):
    """Встраивает текст в изображение или WAV-файл.

    Args:
        path (Path): путь к исходному файлу.
        algorithm (str): алгоритм встраивания, например "DCT".
        message (str): текст для встраивания.

    Returns:
        Path: абсолютный путь к готовому файлу в каталоге результатов.

    Raises:
        OSError: исходный файл недоступен.
        ValueError: нет текста для встраивания, файл не подходит или
            встраивание завершилось ошибкой.
    """
    if not message.strip():
        raise ValueError("Введите текст для скрытия")
    filename = path.as_posix()
    result = stego(algorithm, filename, detect_type(filename), message)
    # Режим 1 возвращает строку и при успехе, и при ошибке.
    output = Path(result)
    if output.parent.resolve() == OUTPUT_DIR.resolve() and output.is_file():
        return output.resolve()
    raise ValueError(result)


def find_text(path, algorithm):
    """Извлекает текст из изображения или WAV-файла.

    Args:
        path (Path): путь к файлу со скрытым текстом.
        algorithm (str): алгоритм для изображения. Для WAV берётся ALSB.

    Returns:
        str: непустой извлечённый текст.

    Raises:
        OSError: исходный файл недоступен.
        ValueError: пустой файл, неподдерживаемый формат или нет текста.
        wave.Error: WAV-файл повреждён или не читается модулем wave.
    """
    filename = path.as_posix()
    if detect_type(filename) == "WAV":
        message = audio_lsb_extract(filename)
    else:
        message = extract_image(filename, algorithm)
    if not message:
        raise ValueError("Скрытый текст не найден")
    return message


def recover_text(path):
    """Запускает поиск скрытого сообщения с настройками режима 3.

    Args:
        path (Path): путь к проверяемому файлу.

    Returns:
        str: текст с параметрами или сообщение об отсутствии текста.

    Raises:
        OSError: файл недоступен.
        ValueError: файл пуст или его тип не поддерживается.
    """
    filename = path.as_posix()
    detect_type(filename)
    return attack_run(filename)


def available_algorithms(path):
    """Определяет список алгоритмов для выбранного файла.

    Args:
        path (Path): путь к изображению или WAV-файлу.

    Returns:
        list[str]: обозначения алгоритмов для списка в интерфейсе.

    Raises:
        OSError: файл недоступен.
        ValueError: файл пуст или его тип не поддерживается.
    """
    filename = path.as_posix()
    if detect_type(filename) == "WAV":
        return ["ALSB"]
    if QImageReader.imageFormat(filename) == b"jpeg":
        return ["LSB"]
    return list(ALGORITHMS)


def preview(label, path):
    """Показывает изображение или имя файла и путь в подсказке.

    Args:
        label (QLabel): область предпросмотра.
        path (Path): путь к файлу.
    """
    image = QPixmap()
    if path.suffix.lower() != ".wav":
        image.load(path.as_posix())
    if image.isNull():
        label.setText(path.name)
    else:
        label.setPixmap(image.scaled(
            label.size(), Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        ))
    label.setToolTip(path.as_posix())


class Job(QThread):
    """Выполняет одну операцию вне потока интерфейса.

    Attributes:
        operation (Callable[[], Path | str]): функция обработки файла.
        result (Path | str | None): результат успешной обработки.
        error (Exception | None): исключение, возникшее при обработке.
    """

    def __init__(self, operation, parent):
        """Подготавливает операцию к запуску в фоновом потоке.

        Args:
            operation (Callable[[], Path | str]): фоновая функция.
            parent (QObject): объект Qt, которому принадлежит поток.
        """
        super().__init__(parent)
        self.operation = operation
        self.result = None
        self.error = None

    def run(self):
        """Выполняет операцию и запоминает результат или исключение."""
        try:
            self.result = self.operation()
        except Exception as error:
            self.error = error


class StegoApp(QObject):
    """Управляет главным окном и окном результата.

    Attributes:
        initial_directory (Path): начальная папка выбора входного файла.
        save_path (Path | None): начальный путь в диалоге сохранения.
        path (Path | None): выбранный входной файл.
        job (Job | None): текущая фоновая операция.
        result (Path | str | None): путь к файлу или извлечённый текст.
        window (QMainWindow): главное окно.
        output (QWidget): окно результата.
        media (QLabel): область выбора и предпросмотра входного файла.
        message (QPlainTextEdit): поле ввода текста для встраивания.
        algorithms (QComboBox): список доступных алгоритмов.
        hide_button (QPushButton): кнопка встраивания.
        find_button (QPushButton): кнопка извлечения текста.
        brute_button (QPushButton): кнопка поиска скрытого текста.
        output_media (QLabel): предпросмотр обработанного файла.
        output_text (QPlainTextEdit): текст результата.
        download_button (QPushButton): кнопка сохранения.
        copy_button (QPushButton): кнопка копирования текста.
    """

    def __init__(self, initial_directory, main_ui=None, result_ui=None,
                 save_path=None):
        """Загружает оба окна и связывает кнопки с обработчиками.

        Args:
            initial_directory (Path): папка для первого выбора файла.
            main_ui (Path | None): путь к форме главного окна.
            result_ui (Path | None): путь к форме окна результата.
            save_path (Path | None): путь по умолчанию при сохранении.

        Raises:
            RuntimeError: не удалось загрузить одну из форм Qt.
        """
        super().__init__()
        self.initial_directory = initial_directory
        self.save_path = save_path
        self.path = None
        self.job = None
        self.result = None

        self.window = load_form(main_ui or UI_DIR / "mainWindow.ui")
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
        self.algorithms.clear()
        self.hide_button.clicked.connect(self.hide)
        self.find_button.clicked.connect(self.find)
        self.brute_button.clicked.connect(self.recover)

        self.output = load_form(result_ui or UI_DIR / "outputWindow.ui")
        self.output.setParent(self.window, Qt.WindowType.Window)
        self.output.setWindowModality(Qt.WindowModality.WindowModal)
        self.output_media = self.output.findChild(QLabel, "mediaLabel")
        self.download_button = self.output.findChild(
            QPushButton, "downloadButton",
        )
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
        self.media.installEventFilter(self)
        self.window.installEventFilter(self)
        self.set_actions()

    def eventFilter(self, watched, event):
        """Открывает выбор файла и защищает окно от закрытия в работе.

        Args:
            watched (QObject): объект Qt, получивший событие.
            event (QEvent): событие, переданное фильтру.

        Returns:
            bool: True, если фильтр обработал событие, иначе False.
        """
        event_type = event.type()
        if event_type not in (
            QEvent.Type.Close, QEvent.Type.MouseButtonRelease,
        ):
            return False

        if self.job is not None:
            if watched is self.window and event_type == QEvent.Type.Close:
                event.ignore()
                return True
            return False

        if watched is not self.media:
            return False

        if (
            event_type == QEvent.Type.MouseButtonRelease
            and event.button() == Qt.MouseButton.LeftButton
        ):
            self.open_file()
            return True

        return False

    def open_file(self):
        """Открывает диалог выбора файла и загружает выбранный файл."""
        directory = self.path.parent if self.path else self.initial_directory
        filename, _ = QFileDialog.getOpenFileName(
            self.window, "Открыть файл", directory.as_posix(), MEDIA_FILTER,
        )
        if filename:
            self.select_file(filename)

    def select_file(self, filename):
        """Проверяет файл и обновляет список алгоритмов и предпросмотр.

        Args:
            filename (str): путь к выбранному файлу.
        """
        try:
            path = Path(filename).resolve()
            algorithms = available_algorithms(path)
        except (OSError, ValueError) as error:
            self.show_error(error)
            return

        previous = self.algorithms.currentText()
        self.path = path
        self.algorithms.clear()
        self.algorithms.addItems(algorithms)
        if previous in algorithms:
            self.algorithms.setCurrentText(previous)
        preview(self.media, self.path)
        self.set_actions()

    def set_actions(self):
        """Обновляет доступность кнопок и списка алгоритмов."""
        ready = self.path is not None and self.job is None
        for widget in (
            self.algorithms, self.hide_button, self.find_button,
            self.brute_button,
        ):
            widget.setEnabled(ready)
        self.media.setEnabled(self.job is None)

    def start(self, operation):
        """Запускает фоновую обработку и блокирует выбор файла и режима.

        Args:
            operation (Callable[[], Path | str]): фоновая функция.
        """
        self.job = Job(operation, self)
        self.job.finished.connect(self.finish)
        self.window.setCursor(Qt.CursorShape.WaitCursor)
        self.set_actions()
        self.job.start()

    def hide(self):
        """Запускает встраивание текста выбранным алгоритмом."""
        path, algorithm = self.path, self.algorithms.currentText()
        message = self.message.toPlainText()
        self.start(lambda: hide_text(path, algorithm, message))

    def find(self):
        """Запускает извлечение текста из файла выбранным алгоритмом."""
        path, algorithm = self.path, self.algorithms.currentText()
        self.start(lambda: find_text(path, algorithm))

    def recover(self):
        """Запускает поиск текста с перебором алгоритмов."""
        path = self.path
        self.start(lambda: recover_text(path))

    def finish(self):
        """Разблокирует интерфейс и показывает результат или ошибку."""
        job = self.job
        self.job = None
        self.window.unsetCursor()
        self.set_actions()
        if job.error is not None:
            self.show_error(job.error)
        else:
            self.show_result(job.result)
        job.deleteLater()

    def show_result(self, result):
        """Открывает окно результата с предпросмотром файла или текстом.

        Args:
            result (Path | str): путь к файлу или текст результата.
        """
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
        """Копирует текст из окна результата в буфер обмена."""
        QApplication.clipboard().setText(self.result)

    def download(self):
        """Сохраняет медиафайл или текст в UTF-8 по выбранному пути."""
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

        suggested_path = self.save_path or self.path.with_name(name)
        dialog = QFileDialog(
            self.output, "Сохранить результат",
            suggested_path.parent.as_posix(), file_filter,
        )
        dialog.setAcceptMode(QFileDialog.AcceptMode.AcceptSave)
        dialog.setDefaultSuffix(extension[1:])
        dialog.selectFile(suggested_path.name)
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
        """Показывает сообщение об ошибке в диалоговом окне.

        Args:
            error (Exception): исключение, которое нужно показать.
            parent (QWidget | None): родительское или главное окно.
        """
        QMessageBox.warning(parent or self.window, "Ошибка", str(error))


def parse_args(argv=None):
    """Читает пути, заданные при запуске программы.

    Args:
        argv (Sequence[str] | None): аргументы без имени программы.
            По умолчанию читаются из командной строки.

    Returns:
        argparse.Namespace: пути из аргументов запуска.

    Raises:
        SystemExit: запрошена справка или переданы неверные аргументы.
    """
    parser = argparse.ArgumentParser(description="Графический интерфейс Stego")
    parser.add_argument("--input", type=Path, help="Открыть файл при запуске")
    parser.add_argument("--open-dir", type=Path, help="Начальная папка выбора")
    parser.add_argument("--save-path", type=Path, help="Путь сохранения")
    parser.add_argument("--main-ui", type=Path, help="Форма главного окна")
    parser.add_argument("--result-ui", type=Path, help="Форма результата")
    parser.add_argument("--work-dir", type=Path, help="Папка временной работы")
    return parser.parse_args(argv)


def main(argv=None):
    """Запускает приложение Qt с временной папкой для результатов.

    Args:
        argv (Sequence[str] | None): аргументы без имени программы.

    Returns:
        int: код завершения приложения или 1 при ошибке запуска.
    """
    args = parse_args(argv)
    app = QApplication([sys.argv[0]])
    try:
        initial_directory = Path.cwd()
        for name, path in vars(args).items():
            if path is not None:
                setattr(args, name, path.expanduser().resolve())
        # Режимы используют ./output относительно текущей рабочей папки.
        with TemporaryDirectory(dir=args.work_dir) as directory:
            with chdir(directory):
                OUTPUT_DIR.mkdir()
                controller = StegoApp(
                    args.open_dir or initial_directory,
                    args.main_ui, args.result_ui, args.save_path,
                )
                if args.input is not None:
                    controller.select_file(args.input.as_posix())
                controller.window.show()
                return app.exec()
    except (OSError, RuntimeError) as error:
        if sys.stderr is None:
            QMessageBox.critical(None, "Ошибка запуска", str(error))
        else:
            print(f"Ошибка запуска: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
