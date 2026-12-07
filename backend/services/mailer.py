import smtplib
from email.message import EmailMessage
from backend.core.config import settings

def send_password_reset(email: str, token: str):
    message = EmailMessage()
    message['From'] = settings.smtp_from
    message['To'] = email
    message['Subject'] = 'Онлайн-бібліотека: відновлення пароля'
    # Fragments are not sent in HTTP requests or recorded in server access logs.
    url = f'{settings.public_url.rstrip("/")}/account#reset={token}'
    message.set_content(f'Для встановлення нового пароля відкрийте посилання:\n{url}\n\n'
                        f'Посилання дійсне {settings.reset_minutes} хвилин і працює один раз.\n'
                        'Якщо ви не надсилали запит, проігноруйте цей лист.')
    with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=10) as smtp:
        if settings.smtp_starttls:
            smtp.starttls()
        if settings.smtp_user:
            smtp.login(settings.smtp_user, settings.smtp_password)
        smtp.send_message(message)
