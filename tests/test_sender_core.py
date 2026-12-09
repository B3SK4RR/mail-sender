import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

from sender_core import (
    Recipient,
    SMTPSettings,
    build_message,
    collect_recipients,
    gmail_settings,
    send_batch,
    validate_settings,
)


class RecipientTests(unittest.TestCase):
    def test_csv_text_and_duplicate_manual_address(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "recipients.csv"
            path.write_text(
                "email,note\nalpha@example.com,Hello Alpha\nbeta@example.com,Hello Beta\n",
                encoding="utf-8",
            )
            result = collect_recipients(
                "ALPHA@example.com; gamma@example.com", path, text_column="note"
            )
        self.assertEqual(
            result,
            [
                Recipient("alpha@example.com", "Hello Alpha"),
                Recipient("beta@example.com", "Hello Beta"),
                Recipient("gamma@example.com"),
            ],
        )

    def test_invalid_csv_address_reports_row(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "recipients.csv"
            path.write_text("email\nnot-an-address\n", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "row 2"):
                collect_recipients("", path)

    def test_missing_recipient_text_column_has_clear_error(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "recipients.csv"
            path.write_text("email\nalpha@example.com\n", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "Recipient text column 'note' was not found"):
                collect_recipients("", path, text_column="note")

    def test_xlsx_import_reads_personal_text(self):
        from openpyxl import Workbook

        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "recipients.xlsx"
            workbook = Workbook()
            sheet = workbook.active
            sheet.append(["email", "note"])
            sheet.append(["alpha@example.com", "Your update"])
            workbook.save(path)
            recipients = collect_recipients("", path, text_column="note")
        self.assertEqual(recipients, [Recipient("alpha@example.com", "Your update")])


class MessageTests(unittest.TestCase):
    def test_gmail_preset_uses_encrypted_connection_and_sender_login(self):
        settings = gmail_settings("sender@example.com", "abcd efgh")
        self.assertEqual((settings.host, settings.port, settings.security), ("smtp.gmail.com", 465, "SSL"))
        self.assertEqual((settings.sender, settings.username, settings.password),
                         ("sender@example.com", "sender@example.com", "abcdefgh"))

    def test_personal_text_and_multiple_attachment_types(self):
        with tempfile.TemporaryDirectory() as directory:
            text = Path(directory) / "note.txt"
            data = Path(directory) / "data.bin"
            text.write_text("Example", encoding="utf-8")
            data.write_bytes(b"\x00\x01")
            settings = SMTPSettings("smtp.example.com", 465, "SSL", "sender@example.com")
            message = build_message(
                settings,
                Recipient("recipient@example.com", "Your update"),
                "Test message",
                "Hello\n{recipient_text}",
                [text, data],
            )
        self.assertIn("Your update", message.get_body(preferencelist=("plain",)).get_content())
        self.assertEqual(
            [part.get_filename() for part in message.iter_attachments()],
            ["note.txt", "data.bin"],
        )

    def test_plaintext_authentication_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "requires SSL or STARTTLS"):
            validate_settings(
                SMTPSettings("smtp.example.com", 25, "None", "sender@example.com", "user", "value")
            )

    @patch("sender_core.ssl.create_default_context")
    @patch("sender_core.smtplib.SMTP")
    def test_starttls_and_separate_delivery(self, smtp_factory, context_factory):
        server = MagicMock()
        smtp_factory.return_value = server
        server.__enter__.return_value = server
        settings = SMTPSettings("smtp.example.com", 587, "STARTTLS", "sender@example.com")
        result = send_batch(
            settings,
            [Recipient("a@example.com", "A"), Recipient("b@example.com", "B")],
            "Update", "Hello {recipient_text}", [],
        )
        self.assertEqual(result, (2, 0))
        server.starttls.assert_called_once_with(context=context_factory.return_value)
        self.assertEqual(server.send_message.call_count, 2)
        first = server.send_message.call_args_list[0].args[0]
        second = server.send_message.call_args_list[1].args[0]
        self.assertEqual(first["To"], "a@example.com")
        self.assertEqual(second["To"], "b@example.com")
        self.assertIn("Hello B", second.get_content())


if __name__ == "__main__":
    unittest.main()
