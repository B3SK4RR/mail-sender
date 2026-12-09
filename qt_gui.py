"""Qt desktop interface for Mail Sender."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt, QThread, Signal
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (
    QApplication, QDialog, QFileDialog, QFrame, QHBoxLayout,
    QLabel, QLineEdit, QListWidget, QMainWindow, QMessageBox, QPlainTextEdit,
    QProgressBar, QPushButton, QRadioButton, QScrollArea, QSpinBox,
    QStackedWidget, QVBoxLayout, QWidget,
)

from sender_core import (
    Recipient, SMTPSettings, collect_recipients, gmail_settings, send_batch,
    validate_settings,
)


STYLE = """
QWidget { background: #0a1119; color: #eef3f8; font-family: 'Segoe UI'; font-size: 13px; }
QLabel { background: transparent; }
QMainWindow { background: #0a1119; }
QFrame#Sidebar { background: #0d1722; border-right: 1px solid #243342; }
QFrame#Card { background: #14202d; border: 1px solid #2a3a4b; border-radius: 15px; }
QFrame#Hero { background: #111d29; border: 1px solid #344657; border-radius: 17px; }
QFrame#Topbar { background: #0d1722; border-bottom: 1px solid #243342; }
QLabel#Eyebrow { color: #e85a68; font-size: 11px; font-weight: 700; letter-spacing: 2px; }
QLabel#PageTitle { font-size: 29px; font-weight: 700; }
QLabel#CardTitle { font-size: 18px; font-weight: 650; }
QLabel#Muted { color: #9fb0c1; }
QLabel#BigNumber { color: #f5f8fb; font-size: 26px; font-weight: 700; }
QLineEdit, QPlainTextEdit, QListWidget, QComboBox, QSpinBox {
    background: #0d1823; color: #f4f7fa; border: 1px solid #344758;
    border-radius: 8px; padding: 9px; selection-background-color: #b4404d;
}
QLineEdit { min-height: 20px; }
QLineEdit:focus, QPlainTextEdit:focus, QListWidget:focus, QComboBox:focus, QSpinBox:focus {
    border: 1px solid #e85a68;
}
QLineEdit[readOnly="true"] { color: #9fb0c1; }
QPushButton { border: 0; border-radius: 8px; padding: 11px 17px; font-weight: 650; }
QPushButton#Primary { background: #dc4656; color: white; }
QPushButton#Primary:hover { background: #ee5969; }
QPushButton#Primary:disabled { background: #633743; color: #b9a2a7; }
QPushButton#Secondary { background: #223343; color: #eef3f8; }
QPushButton#Secondary:hover { background: #30465b; }
QPushButton#Nav { text-align: left; background: transparent; color: #9fb0c1; padding: 13px 18px; }
QPushButton#Nav:hover { background: #192938; color: #f5f8fb; }
QPushButton#Nav[active="true"] { background: #203245; color: white; border-left: 3px solid #e85a68; }
QRadioButton { background: transparent; spacing: 10px; font-size: 14px; font-weight: 650; }
QRadioButton::indicator { width: 18px; height: 18px; }
QProgressBar { background: #1b2c3b; border: 0; border-radius: 4px; height: 7px; text-align: center; }
QProgressBar::chunk { background: #e85a68; border-radius: 4px; }
QScrollArea { border: 0; background: transparent; }
QScrollBar:vertical { background: #0d1722; width: 10px; border: 0; }
QScrollBar::handle:vertical { background: #3b5064; border-radius: 4px; min-height: 30px; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
"""


def label(text: str, kind: str = "Muted") -> QLabel:
    item = QLabel(text)
    item.setObjectName(kind)
    item.setWordWrap(True)
    return item


def card(title: str, subtitle: str = "") -> tuple[QFrame, QVBoxLayout]:
    frame = QFrame()
    frame.setObjectName("Card")
    layout = QVBoxLayout(frame)
    layout.setContentsMargins(23, 21, 23, 21)
    layout.setSpacing(12)
    layout.addWidget(label(title, "CardTitle"))
    if subtitle:
        layout.addWidget(label(subtitle))
    return frame, layout


def field(layout: QVBoxLayout, caption: str, widget: QWidget) -> None:
    layout.addWidget(label(caption))
    layout.addWidget(widget)


def styled_button(text: str, primary: bool = False) -> QPushButton:
    button = QPushButton(text)
    button.setObjectName("Primary" if primary else "Secondary")
    button.setCursor(Qt.CursorShape.PointingHandCursor)
    return button


class SendWorker(QThread):
    progress = Signal(int, int, bool, str)
    completed = Signal(int, int)
    failed = Signal(str)

    def __init__(self, job: tuple) -> None:
        super().__init__()
        self.job = job

    def run(self) -> None:
        try:
            sent, failed = send_batch(*self.job, progress=self.progress.emit)
            self.completed.emit(sent, failed)
        except Exception as exc:
            self.failed.emit(f"{type(exc).__name__}: {exc}")


class MailSenderWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("Mail Sender")
        self.resize(1320, 980)
        self.setMinimumSize(1080, 720)
        self.attachments: list[Path] = []
        self.recipient_file: Path | None = None
        self.recipient_count = 0
        self.worker: SendWorker | None = None
        self.setStyleSheet(STYLE)
        self._build_ui()
        self._go_to(0)

    def _build_ui(self) -> None:
        logo_path = Path(__file__).parent / "assets" / "b3sk4r-logo.png"
        self.logo_pixmap = QPixmap(str(logo_path))
        root = QWidget()
        self.setCentralWidget(root)
        shell = QHBoxLayout(root)
        shell.setContentsMargins(0, 0, 0, 0)
        shell.setSpacing(0)

        sidebar = QFrame()
        sidebar.setObjectName("Sidebar")
        sidebar.setFixedWidth(220)
        shell.addWidget(sidebar)
        side = QVBoxLayout(sidebar)
        side.setContentsMargins(18, 30, 18, 24)
        side.setSpacing(10)
        brand = QLabel()
        brand.setPixmap(
            self.logo_pixmap.scaledToWidth(
                184, Qt.TransformationMode.FastTransformation
            )
        )
        brand.setFixedHeight(62)
        brand.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        side.addWidget(brand)
        side.addWidget(label("MAIL SENDER", "Eyebrow"))
        side.addSpacing(36)
        self.nav_buttons = []
        for index, name in enumerate(("01   Compose", "02   Recipients", "03   Delivery")):
            button = styled_button(name)
            button.setObjectName("Nav")
            button.clicked.connect(lambda _checked=False, page=index: self._go_to(page))
            side.addWidget(button)
            self.nav_buttons.append(button)
        side.addStretch()

        main = QWidget()
        shell.addWidget(main, 1)
        main_layout = QVBoxLayout(main)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)
        topbar = QFrame()
        topbar.setObjectName("Topbar")
        topbar.setFixedHeight(64)
        main_layout.addWidget(topbar)
        top = QHBoxLayout(topbar)
        top.setContentsMargins(30, 0, 30, 0)
        self.top_title = label("Compose", "CardTitle")
        top.addWidget(self.top_title)
        top.addStretch()

        self.pages = QStackedWidget()
        main_layout.addWidget(self.pages, 1)
        self.pages.addWidget(self._scroll_page(self._compose_page(), 830))
        self.pages.addWidget(self._scroll_page(self._recipients_page(), 700))
        self.pages.addWidget(self._scroll_page(self._delivery_page(), 820))

        footer = QFrame()
        footer.setObjectName("Topbar")
        footer.setFixedHeight(66)
        main_layout.addWidget(footer)
        bar = QHBoxLayout(footer)
        bar.setContentsMargins(30, 10, 30, 10)
        self.status = label("Ready to compose")
        bar.addWidget(self.status, 1)
        self.progress = QProgressBar()
        self.progress.setFixedWidth(145)
        self.progress.setTextVisible(False)
        self.progress.hide()
        bar.addWidget(self.progress)
        preview = styled_button("Preview")
        preview.clicked.connect(self._preview)
        bar.addWidget(preview)
        self.send_button = styled_button("Send emails", primary=True)
        self.send_button.clicked.connect(self._send)
        bar.addWidget(self.send_button)

    def _page(self, eyebrow: str, title: str, subtitle: str) -> tuple[QWidget, QVBoxLayout]:
        page = QWidget()
        outer = QVBoxLayout(page)
        outer.setContentsMargins(30, 26, 30, 28)
        outer.setSpacing(17)
        outer.addWidget(label(eyebrow, "Eyebrow"))
        outer.addWidget(label(title, "PageTitle"))
        outer.addWidget(label(subtitle))
        return page, outer

    @staticmethod
    def _scroll_page(page: QWidget, minimum_height: int) -> QScrollArea:
        page.setMinimumHeight(minimum_height)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setWidget(page)
        return scroll

    def _compose_page(self) -> QWidget:
        page, outer = self._page("YOUR MESSAGE", "Compose", "Write once. Mail Sender creates a separate message for every recipient.")
        hero = QFrame()
        hero.setObjectName("Hero")
        hero_layout = QHBoxLayout(hero)
        hero_layout.setContentsMargins(24, 15, 24, 15)
        hero_layout.setSpacing(20)
        art = QLabel()
        art.setObjectName("BrandArt")
        self.logo_label = art
        art.setPixmap(self.logo_pixmap)
        art.setMinimumWidth(0)
        art.setAlignment(Qt.AlignmentFlag.AlignCenter)
        hero_layout.addWidget(art)
        hero_copy = QVBoxLayout()
        hero_copy.addStretch()
        hero_copy.addWidget(label("Mail Sender", "PageTitle"))
        hero_copy.addWidget(label("Personal messages, files, and flexible delivery."))
        hero_copy.addStretch()
        hero_layout.addLayout(hero_copy, 1)
        outer.addWidget(hero)

        columns = QHBoxLayout()
        columns.setSpacing(17)
        outer.addLayout(columns, 1)
        draft, draft_layout = card("Message", "The text below is sent as plain text.")
        columns.addWidget(draft, 3)
        self.subject = QLineEdit()
        self.subject.setPlaceholderText("Subject")
        field(draft_layout, "Subject", self.subject)
        self.body = QPlainTextEdit()
        self.body.setPlaceholderText("Write your message here. Use {recipient_text} for a line from your recipient file.")
        field(draft_layout, "Body", self.body)
        draft_layout.addStretch()

        utility = QVBoxLayout()
        utility.setSpacing(17)
        columns.addLayout(utility, 2)
        files, file_layout = card("Attachments", "Files are included with every message.")
        utility.addWidget(files, 2)
        self.attachment_list = QListWidget()
        self.attachment_list.setFixedHeight(120)
        file_layout.addWidget(self.attachment_list, 1)
        file_actions = QHBoxLayout()
        add = styled_button("+ Add files")
        add.clicked.connect(self._add_attachments)
        remove = styled_button("Remove selected")
        remove.clicked.connect(self._remove_attachment)
        file_actions.addWidget(add)
        file_actions.addWidget(remove)
        file_layout.addLayout(file_actions)

        options, option_layout = card("Send options")
        utility.addWidget(options, 1)
        row = QHBoxLayout()
        row.addWidget(label("Delay between messages"), 1)
        self.delay = QSpinBox()
        self.delay.setRange(0, 3600)
        self.delay.setSuffix(" sec")
        row.addWidget(self.delay)
        option_layout.addLayout(row)
        option_layout.addWidget(label("Each address receives its own email."))
        return page

    def _recipients_page(self) -> QWidget:
        page, outer = self._page("AUDIENCE", "Recipients", "Add addresses manually, import a file, or combine both.")
        columns = QHBoxLayout()
        columns.setSpacing(17)
        outer.addLayout(columns, 1)
        input_card, input_layout = card("Recipient list", "Duplicate addresses are sent once.")
        columns.addWidget(input_card, 3)
        self.manual = QPlainTextEdit()
        self.manual.setPlaceholderText("name@example.com\nsecond@example.com")
        field(input_layout, "Addresses", self.manual)
        self.file_path = QLineEdit()
        self.file_path.setReadOnly(True)
        self.file_path.setPlaceholderText("No CSV or XLSX file selected")
        input_layout.addWidget(label("Recipient file"))
        file_row = QHBoxLayout()
        file_row.addWidget(self.file_path, 1)
        import_button = styled_button("Import CSV / XLSX")
        import_button.clicked.connect(self._choose_recipients)
        file_row.addWidget(import_button)
        input_layout.addLayout(file_row)
        column_row = QHBoxLayout()
        email_wrap = QVBoxLayout()
        self.email_column = QLineEdit()
        self.email_column.setPlaceholderText("Auto detect")
        field(email_wrap, "Email column", self.email_column)
        column_row.addLayout(email_wrap, 1)
        text_wrap = QVBoxLayout()
        self.text_column = QLineEdit()
        self.text_column.setPlaceholderText("Optional")
        field(text_wrap, "Recipient text column", self.text_column)
        column_row.addLayout(text_wrap, 1)
        input_layout.addLayout(column_row)
        input_layout.addStretch()

        review, review_layout = card("List check", "Review addresses before sending.")
        columns.addWidget(review, 2)
        self.recipient_total = label("0", "BigNumber")
        review_layout.addWidget(self.recipient_total)
        review_layout.addWidget(label("recipients ready"))
        self.recipient_preview = QListWidget()
        review_layout.addWidget(self.recipient_preview, 1)
        check = styled_button("Review list")
        check.clicked.connect(self._review_recipients)
        review_layout.addWidget(check)
        return page

    def _delivery_page(self) -> QWidget:
        page, outer = self._page("SEND WITH", "Delivery", "Choose Gmail for a simpler setup or enter another provider's SMTP settings.")
        choices, choice_layout = card("Email account")
        outer.addWidget(choices)
        radio_row = QHBoxLayout()
        self.gmail_choice = QRadioButton("Gmail")
        self.gmail_choice.setChecked(True)
        self.smtp_choice = QRadioButton("Custom SMTP")
        radio_row.addWidget(self.gmail_choice)
        radio_row.addSpacing(28)
        radio_row.addWidget(self.smtp_choice)
        radio_row.addStretch()
        choice_layout.addLayout(radio_row)
        self.gmail_choice.toggled.connect(self._delivery_changed)

        self.delivery_stack = QStackedWidget()
        outer.addWidget(self.delivery_stack, 1)
        gmail, gmail_layout = card("Gmail", "Enter your Gmail address and an app password. Server settings are filled in automatically.")
        self.delivery_stack.addWidget(gmail)
        self.gmail_address = QLineEdit()
        self.gmail_address.setPlaceholderText("you@gmail.com")
        field(gmail_layout, "Gmail address", self.gmail_address)
        self.gmail_password = QLineEdit()
        self.gmail_password.setEchoMode(QLineEdit.EchoMode.Password)
        self.gmail_password.setPlaceholderText("App password")
        field(gmail_layout, "App password", self.gmail_password)
        gmail_layout.addWidget(label("A Gmail app password requires two-step verification. It is not your normal account password."))
        gmail_layout.addStretch()

        smtp, smtp_layout = card("Custom SMTP", "Use your mail provider's outgoing server settings.")
        self.delivery_stack.addWidget(smtp)
        smtp_layout.setContentsMargins(23, 16, 23, 16)
        smtp_layout.setSpacing(7)
        self.smtp_host = QLineEdit()
        self.smtp_host.setPlaceholderText("smtp.example.com")
        field(smtp_layout, "SMTP host", self.smtp_host)
        pair = QHBoxLayout()
        port_wrap = QVBoxLayout()
        self.smtp_port = QLineEdit("587")
        field(port_wrap, "Port", self.smtp_port)
        pair.addLayout(port_wrap, 1)
        smtp_layout.addLayout(pair)
        smtp_layout.addWidget(label("Connection"))
        security_row = QHBoxLayout()
        self.security_starttls = QRadioButton("STARTTLS")
        self.security_starttls.setChecked(True)
        self.security_ssl = QRadioButton("SSL")
        self.security_none = QRadioButton("None")
        for choice in (self.security_starttls, self.security_ssl, self.security_none):
            security_row.addWidget(choice)
        security_row.addStretch()
        smtp_layout.addLayout(security_row)
        self.smtp_sender = QLineEdit()
        field(smtp_layout, "From address", self.smtp_sender)
        self.smtp_username = QLineEdit()
        field(smtp_layout, "Username (optional)", self.smtp_username)
        self.smtp_password = QLineEdit()
        self.smtp_password.setEchoMode(QLineEdit.EchoMode.Password)
        field(smtp_layout, "Password (optional)", self.smtp_password)
        return page

    def _go_to(self, index: int) -> None:
        names = ("Compose", "Recipients", "Delivery")
        self.pages.setCurrentIndex(index)
        self.top_title.setText(names[index])
        for number, button in enumerate(self.nav_buttons):
            button.setProperty("active", "true" if number == index else "false")
            button.style().unpolish(button)
            button.style().polish(button)

    def _delivery_changed(self, checked: bool) -> None:
        self.delivery_stack.setCurrentIndex(0 if checked else 1)

    def _choose_recipients(self) -> None:
        selected, _ = QFileDialog.getOpenFileName(
            self, "Import recipients", "", "Recipient files (*.csv *.xlsx)"
        )
        if selected:
            self.recipient_file = Path(selected)
            self.file_path.setText(selected)
            self._review_recipients()

    def _add_attachments(self) -> None:
        selected, _ = QFileDialog.getOpenFileNames(self, "Add attachments")
        for name in selected:
            path = Path(name)
            if path not in self.attachments:
                self.attachments.append(path)
                self.attachment_list.addItem(path.name)

    def _remove_attachment(self) -> None:
        for item in self.attachment_list.selectedItems():
            index = self.attachment_list.row(item)
            self.attachments.pop(index)
            self.attachment_list.takeItem(index)

    def _recipients(self) -> list[Recipient]:
        return collect_recipients(
            self.manual.toPlainText(), self.recipient_file,
            self.email_column.text(), self.text_column.text(),
        )

    def _review_recipients(self) -> None:
        try:
            recipients = self._recipients()
        except (ValueError, OSError, RuntimeError) as exc:
            self._error(str(exc))
            return
        self.recipient_preview.clear()
        self.recipient_preview.addItems([recipient.email for recipient in recipients])
        self.recipient_count = len(recipients)
        self.recipient_total.setText(str(len(recipients)))
        self.status.setText(f"{len(recipients)} recipients ready")

    def _prepare(self) -> tuple[SMTPSettings, list[Recipient], str, str, list[Path], float]:
        if self.gmail_choice.isChecked():
            settings = gmail_settings(self.gmail_address.text(), self.gmail_password.text())
        else:
            try:
                port = int(self.smtp_port.text())
            except ValueError as exc:
                raise ValueError("Enter a valid SMTP port") from exc
            security = "STARTTLS" if self.security_starttls.isChecked() else "SSL" if self.security_ssl.isChecked() else "None"
            settings = SMTPSettings(
                self.smtp_host.text().strip(), port,
                security, self.smtp_sender.text().strip(),
                self.smtp_username.text().strip(), self.smtp_password.text(),
            )
        validate_settings(settings)
        recipients = self._recipients()
        subject = self.subject.text().strip()
        body = self.body.toPlainText().strip()
        if not subject or not body:
            raise ValueError("Enter both a subject and a message body")
        if "\n" in subject or "\r" in subject:
            raise ValueError("Subject must be one line")
        if self.text_column.text().strip() and not self.recipient_file:
            raise ValueError("Choose a recipient file for the recipient text column")
        if self.text_column.text().strip() and "{recipient_text}" not in body:
            raise ValueError("Add {recipient_text} to the body when using a recipient text column")
        for path in self.attachments:
            if not path.is_file():
                raise FileNotFoundError(f"Attachment missing: {path.name}")
        return settings, recipients, subject, body, list(self.attachments), float(self.delay.value())

    def _preview(self) -> None:
        try:
            settings, recipients, subject, body, attachments, delay = self._prepare()
        except (ValueError, FileNotFoundError, OSError, RuntimeError) as exc:
            self._error(str(exc))
            return
        dialog = QDialog(self)
        dialog.setWindowTitle("Message preview")
        dialog.resize(640, 510)
        layout = QVBoxLayout(dialog)
        layout.setContentsMargins(25, 25, 25, 25)
        layout.setSpacing(12)
        layout.addWidget(label("FIRST MESSAGE PREVIEW", "Eyebrow"))
        layout.addWidget(label(subject, "PageTitle"))
        mode = "Gmail" if self.gmail_choice.isChecked() else "Custom SMTP"
        layout.addWidget(label(f"From: {settings.sender}   ·   To: {recipients[0].email}"))
        layout.addWidget(label(f"{len(recipients)} separate messages  ·  {len(attachments)} attachments  ·  {mode}  ·  {delay:g}s delay"))
        preview_body = QPlainTextEdit()
        preview_body.setReadOnly(True)
        preview_body.setPlainText(body.replace("{recipient_text}", recipients[0].text))
        layout.addWidget(preview_body, 1)
        close = styled_button("Close")
        close.clicked.connect(dialog.accept)
        layout.addWidget(close, alignment=Qt.AlignmentFlag.AlignRight)
        dialog.setStyleSheet(STYLE)
        dialog.exec()

    def _send(self) -> None:
        if self.worker and self.worker.isRunning():
            return
        try:
            job = self._prepare()
        except (ValueError, FileNotFoundError, OSError, RuntimeError) as exc:
            self._error(str(exc))
            return
        answer = QMessageBox.question(
            self, "Confirm sending", f"Send {len(job[1])} separate emails now?"
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        self.send_button.setEnabled(False)
        self.progress.setRange(0, len(job[1]))
        self.progress.setValue(0)
        self.progress.show()
        self.status.setText("Connecting to email server…")
        self.worker = SendWorker(job)
        self.worker.progress.connect(self._on_progress)
        self.worker.completed.connect(self._on_complete)
        self.worker.failed.connect(self._on_failure)
        self.worker.start()

    def _on_progress(self, index: int, total: int, success: bool, error: str) -> None:
        self.progress.setValue(index)
        result = "sent" if success else f"failed ({error})"
        self.status.setText(f"Message {index}/{total}: {result}")

    def _on_complete(self, sent: int, failed: int) -> None:
        self.status.setText(f"Finished: {sent} sent, {failed} failed")
        self._clear_passwords()
        self.send_button.setEnabled(True)
        QMessageBox.information(self, "Finished", self.status.text())

    def _on_failure(self, error: str) -> None:
        self.status.setText("Sending stopped")
        self._clear_passwords()
        self.send_button.setEnabled(True)
        self._error(error)

    def _clear_passwords(self) -> None:
        self.gmail_password.clear()
        self.smtp_password.clear()

    def _error(self, message: str) -> None:
        QMessageBox.warning(self, "Check input", message)

    def resizeEvent(self, event) -> None:
        if hasattr(self, "logo_label") and not self.logo_pixmap.isNull():
            target_width = 560 if self.width() >= 1250 else 450
            self.logo_label.setPixmap(
                self.logo_pixmap.scaledToWidth(
                    target_width, Qt.TransformationMode.FastTransformation
                )
            )
        super().resizeEvent(event)

    def closeEvent(self, event) -> None:
        if self.worker and self.worker.isRunning():
            QMessageBox.warning(self, "Sending in progress", "Wait for the current batch to finish before closing.")
            event.ignore()
        else:
            event.accept()


def main() -> None:
    app = QApplication.instance() or QApplication([])
    window = MailSenderWindow()
    window.show()
    app.exec()
