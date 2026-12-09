import socketserver
import tempfile
import threading
import unittest
from pathlib import Path

from sender_core import Recipient, SMTPSettings, send_batch


class LocalSMTPHandler(socketserver.StreamRequestHandler):
    def handle(self):
        self.wfile.write(b"220 localhost ESMTP\r\n")
        while line := self.rfile.readline():
            command = line.upper()
            if command.startswith(b"EHLO"):
                self.wfile.write(b"250-localhost\r\n250 SIZE 10000000\r\n")
            elif command.startswith(b"DATA"):
                self.wfile.write(b"354 End with <CRLF>.<CRLF>\r\n")
                data = bytearray()
                while (part := self.rfile.readline()) != b".\r\n":
                    data.extend(part)
                self.server.messages.append(bytes(data))
                self.wfile.write(b"250 Accepted\r\n")
            elif command.startswith(b"QUIT"):
                self.wfile.write(b"221 Bye\r\n")
                break
            else:
                self.wfile.write(b"250 OK\r\n")


class SMTPIntegrationTests(unittest.TestCase):
    def test_separate_messages_with_personal_text_and_attachment(self):
        with socketserver.TCPServer(("127.0.0.1", 0), LocalSMTPHandler) as server:
            server.messages = []
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                with tempfile.TemporaryDirectory() as directory:
                    attachment = Path(directory) / "notes.txt"
                    attachment.write_text("Attachment content", encoding="utf-8")
                    result = send_batch(
                        SMTPSettings("127.0.0.1", server.server_address[1], "None", "sender@example.com"),
                        [Recipient("a@example.com", "A"), Recipient("b@example.com", "B")],
                        "Update", "Hello {recipient_text}", [attachment],
                    )
            finally:
                server.shutdown()
                thread.join(timeout=3)

        self.assertEqual(result, (2, 0))
        self.assertEqual(len(server.messages), 2)
        self.assertIn(b"Hello A", server.messages[0])
        self.assertIn(b"Hello B", server.messages[1])
        self.assertTrue(all(b'filename="notes.txt"' in message for message in server.messages))


if __name__ == "__main__":
    unittest.main()
