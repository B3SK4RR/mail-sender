# Mail Sender

Mail Sender sends a separate plain-text email to each recipient. Add recipient-specific details, attach files, and send through Gmail or your email provider.

![Compose page](screenshots/compose.png)

## Install

Requires Python 3.10 or newer.

```bash
python -m pip install -r requirements.txt
python mail_sender.py
```

## Send an email

1. **Compose:** Write a subject and message. Add any files you want attached to each email.
2. **Recipients:** Enter addresses, import a UTF-8 CSV or XLSX file, or combine both. Select **Review list** to check the recipients before sending.
3. **Delivery:** Choose **Gmail** and enter your Gmail address and app password, or choose **Custom SMTP** and enter your provider's server details.
4. Select **Preview** to inspect the first email. Select **Send emails** and confirm the recipient count to start sending.

Each recipient gets a separate message. You can set a delay between messages on the Compose page.

## Recipient files

The file needs a header row. Mail Sender recognizes `email`, `e-mail`, `email address`, `mail`, and `mail address`. If your header is different, enter its name in **Email column**.

For personal text, choose a **Recipient text column** and put `{recipient_text}` in the message body. Each recipient's value from that column is inserted into their own email.

```csv
email,recipient_text
alex@example.com,Your report is ready.
sam@example.com,Your files are attached.
```

Duplicate addresses receive one email. File rows take precedence over manually entered duplicates. Empty rows are skipped; invalid addresses are reported before connecting to the mail server.

## Delivery options

**Gmail** fills in the outgoing server settings automatically. It uses a [Gmail app password](https://support.google.com/accounts/answer/185833), which requires two-step verification on the account. **Custom SMTP** supports SSL, STARTTLS, and an unauthenticated relay. Authentication requires SSL or STARTTLS.

## Screenshots

| Compose | Recipients | Gmail delivery | Custom SMTP |
| --- | --- | --- | --- |
| ![Compose](screenshots/compose.png) | ![Recipients](screenshots/recipients.png) | ![Gmail](screenshots/gmail.png) | ![Custom SMTP](screenshots/custom-smtp.png) |

## License

Licensed under the [MIT License](LICENSE).
