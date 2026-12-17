"""Sample inbox for demo mode. Dates are relative to 'now' so the demo always looks current."""
from datetime import datetime, timedelta, timezone

from app.services.email_parser import EmailMessage


def _fmt(d: datetime) -> str:
    return d.strftime("%B %d, %Y")


def demo_emails(now: datetime | None = None) -> list[EmailMessage]:
    now = now or datetime.now(timezone.utc)

    def ago(days: int) -> datetime:
        return now - timedelta(days=days)

    def ahead(days: int) -> datetime:
        return now + timedelta(days=days)

    raw = [
        ("demo-netflix-1", "Netflix <info@account.netflix.com>", "Your Netflix receipt", 40,
         "Thanks for being a member. Your Standard plan subscription: $15.49 per month. "
         "Amount charged: $15.49. Your next billing date is " + _fmt(ago(10)) + "."),
        ("demo-netflix-2", "Netflix <info@account.netflix.com>", "Your Netflix receipt", 10,
         "Thanks for being a member. Your Standard plan subscription: $17.99 per month. "
         "Amount charged: $17.99. Your next billing date is " + _fmt(ahead(20)) + "."),
        ("demo-spotify", "Spotify <no-reply@spotify.com>", "Your Spotify Premium receipt", 6,
         "Spotify Premium Individual. Total $11.99 /month. Your subscription renews on "
         + _fmt(ahead(24)) + ". Questions about billing? Visit support."),
        ("demo-adobe", "Adobe <mail@mail.adobe.com>", "Your Adobe Creative Cloud membership will renew soon", 3,
         "Reminder: your Creative Cloud Photography plan (annual, paid yearly) will renew on "
         + _fmt(ahead(12)) + ". You will be charged US$ 239.88 per year. Total: $239.88."),
        ("demo-notion", "Notion <team@makenotion.com>", "Your free trial of Notion Plus has started", 5,
         "Welcome to Notion Plus! Your free trial ends on " + _fmt(ahead(9))
         + ". After that, your plan is $12.00 per month unless you cancel."),
        ("demo-chatgpt", "OpenAI <noreply@tm.openai.com>", "Your ChatGPT Plus subscription receipt", 15,
         "ChatGPT Plus Subscription. Amount paid $20.00. Billed monthly. Next payment date: "
         + _fmt(ahead(15)) + "."),
        ("demo-nyt", "The New York Times <nytimes@e.newyorktimes.com>",
         "Your subscription has been cancelled", 25,
         "We're sorry to see you go. Your New York Times digital subscription has been cancelled "
         "and you will not be billed again. Previously $4.00 per week."),
        ("demo-dropbox", "Dropbox <no-reply@dropbox.com>", "Upcoming renewal for Dropbox Plus", 2,
         "This is a reminder that your Dropbox Plus subscription will renew on " + _fmt(ahead(5))
         + " for $119.88/year."),
        ("demo-duolingo", "Duolingo <hello@duolingo.com>", "Receipt for Super Duolingo", 50,
         "Thanks for subscribing to Super Duolingo! Total: $83.99 billed yearly. "
         "Your subscription auto-renews on " + _fmt(ahead(315)) + "."),
        # Noise: these must NOT become subscriptions.
        ("demo-amazon-order", "Amazon.com <shipment-tracking@amazon.com>", "Your order has shipped", 4,
         "Your package with Wireless Mouse ($24.99) is on the way. Track your package."),
        ("demo-newsletter", "Morning Brew <crew@morningbrew.com>", "Markets rally on tech earnings", 1,
         "Good morning. Here's what's moving markets today... Unsubscribe anytime."),
        ("demo-one-off", "Etsy <transaction@etsy.com>", "Your Etsy purchase receipt", 20,
         "Receipt for your order. Handmade mug. Total: $32.00. Thanks for shopping small!"),
    ]
    emails = []
    for msg_id, sender, subject, days_ago, body in raw:
        name, addr = sender.split(" <")
        emails.append(EmailMessage(
            id=msg_id, sender=sender, sender_name=name, sender_email=addr.rstrip(">"),
            subject=subject, date=ago(days_ago), body=body,
        ))
    return emails
