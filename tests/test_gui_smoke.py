import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

from qt_gui import MailSenderWindow


class DeliveryModeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_gmail_and_custom_smtp_route_to_expected_settings(self):
        window = MailSenderWindow()
        window.manual.setPlainText("recipient@example.com")
        window.subject.setText("Update")
        window.body.setPlainText("Hello")
        window.gmail_address.setText("sender@example.com")
        window.gmail_password.setText("abcd efgh")
        gmail, recipients, *_ = window._prepare()
        self.assertEqual((gmail.host, gmail.port, gmail.security), ("smtp.gmail.com", 465, "SSL"))
        self.assertEqual(len(recipients), 1)

        window.smtp_choice.setChecked(True)
        window.smtp_host.setText("mail.example.com")
        window.smtp_sender.setText("sender@example.com")
        custom, *_ = window._prepare()
        self.assertEqual((custom.host, custom.port, custom.security), ("mail.example.com", 587, "STARTTLS"))
        window.close()


if __name__ == "__main__":
    unittest.main()
