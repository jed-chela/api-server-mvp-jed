"""Public web pages that the app stores ask for. They load nothing from elsewhere."""

from html import escape

from fastapi import APIRouter
from fastapi.responses import HTMLResponse

router = APIRouter(include_in_schema=False)

SUPPORT_EMAIL = "support@afamilia.app"

STYLE = """
body{font:16px/1.6 system-ui,sans-serif;color:#1B1C1E;max-width:640px;margin:0 auto;padding:32px 20px}
h1{font-size:28px}h2{font-size:18px;margin-top:28px}a{color:#2C247A}
label{display:block;margin:16px 0 4px;font-weight:600}
input[type=email],input[type=password]{width:100%;box-sizing:border-box;padding:12px;border:1px solid #C5CAE9;border-radius:10px;font:inherit}
button{margin-top:20px;padding:14px 24px;border:0;border-radius:10px;background:#C40B0B;color:#fff;font:inherit;font-weight:600}
button:disabled{opacity:.6}#result{margin-top:16px;font-weight:600}
"""

# The same text as the Privacy Policy tab in the app (screens/Legal.tsx).
PRIVACY = [
    ("What We Collect", [
        "Account info: name, username, email, phone number, date of birth, language, profile photo and password. We store the password only in scrambled (hashed) form.",
        "Family info: your family space, each member’s role, display name and birthday, and the invitations you send.",
        "What you add: photos, messages, chores, points, events, meals, budgets, expenses and receipts.",
        "Support messages you send us.",
        "Payments: if paid plans are available and you buy one, we keep the plan, amount, date and payment reference. The payment provider handles your card details. We do not store them.",
        "We do not collect your location or contacts, and the app has no advertising or analytics tracking.",
    ]),
    ("How We Use Your Data", [
        "To run the family features: calendar, chores, rewards, photos, chat, meals and budgets.",
        "To sign you in and keep accounts safe.",
        "To send sign-in codes, notifications in the app and, if you turn them on, email notifications.",
        "To answer your support messages.",
        "To process payments, if you buy a paid plan.",
    ]),
    ("Who Can See Your Data", [
        "Members of your family space can see what is shared there. Private and group chats are shown only to the people in them.",
        "Family managers can limit some things, such as whether children see budgets and whether guests see photos.",
        "Photos and receipts have long, random web addresses. Anyone who has the exact address can open the file without signing in, so share these addresses with care.",
        "Our team looks at family content only when it is needed to help you, keep the service safe or follow the law.",
        "We do not share your data with advertisers.",
    ]),
    ("Children’s Privacy", [
        "Accounts are for people aged 13 and over. Please do not create an account for a younger child.",
        "Parents can limit what children see and do in the family space.",
        "If you believe a child under 13 has an account, write to us and we will delete it.",
    ]),
    ("Data Storage & Security", [
        "Data is encrypted while it travels between the app and our servers.",
        "Our servers are run by a hosting company and may be outside your country.",
        "No service can be completely secure. Use a strong password and do not share it.",
    ]),
    ("Your Rights", [
        "See and correct your information in the app.",
        "Ask us for a copy of your data by email.",
        "Delete your account in the app or on our website.",
        "Turn email notifications on or off in Settings.",
    ]),
    ("Sharing & Third Parties", [
        "We never sell your data.",
        "We use other companies only to run Afamilia: Railway for hosting and storage, Brevo for email and, for paid plans, Paystack for payments.",
        "We may share data when the law requires it.",
    ]),
    ("Deleting Your Data", [
        "We keep your data while your account is active.",
        "When you delete your account, your profile, settings, notifications, points and support messages are deleted right away.",
        "If you are the only member, your family space and everything in it is deleted too.",
        "If other people are in your family space, the messages, photos, events and expenses you added stay there for them, without your name. You can delete album photos, events and expenses first. Chat messages cannot be deleted in the app, so write to us if you want them removed.",
        "Copies may remain in server backups until those backups expire.",
    ]),
    ("Updates to This Policy", [
        "We may update this Privacy Policy from time to time. The date at the top shows the last change.",
        "We will tell you about major changes.",
    ]),
    ("Contact Us", [
        "Email: support@afamilia.app",
    ]),
]


def _page(title: str, body: str) -> HTMLResponse:
    return HTMLResponse(
        '<!doctype html><html lang="en"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        f"<title>{title} - Afamilia</title><style>{STYLE}</style></head>"
        f"<body><h1>{title}</h1>{body}</body></html>"
    )


@router.get("/privacy")
def privacy_page() -> HTMLResponse:
    sections = "".join(
        f"<h2>{number}. {escape(title)}</h2><ul>"
        + "".join(f"<li>{escape(point)}</li>" for point in points)
        + "</ul>"
        for number, (title, points) in enumerate(PRIVACY, 1)
    )
    return _page(
        "Privacy Policy",
        "<p>Last Updated: 1st Jan 2027</p><p>Your privacy matters to us. This page explains what "
        "Afamilia collects, why, and the choices you have.</p>"
        f'{sections}<p><a href="/delete-account">Delete your account</a></p>',
    )


@router.get("/delete-account")
def delete_account_page() -> HTMLResponse:
    return _page(
        "Delete your Afamilia account",
        f"""
<p>You can delete your account in the app under Profile, Settings, Delete your Account, or here.</p>
<h2>What is deleted</h2>
<ul>
<li>Your account, profile photo, settings, notifications, points and support messages.</li>
<li>If you are the only member, your family space with everything in it.</li>
</ul>
<h2>What stays</h2>
<ul>
<li>If other people are in your family space, the messages, photos, events and expenses you added
stay there for them, without your name.</li>
<li>If you are the only manager, make another member a manager in the app first.</li>
</ul>
<form id="form">
<label for="email">Email</label>
<input id="email" type="email" autocomplete="username" required>
<label for="password">Password</label>
<input id="password" type="password" autocomplete="current-password" required>
<p><label><input id="sure" type="checkbox" required> I want to permanently delete my account</label></p>
<button id="button">Delete my account</button>
</form>
<p id="result" role="status"></p>
<p>Can't sign in? Write to <a href="mailto:{SUPPORT_EMAIL}">{SUPPORT_EMAIL}</a> from the email
address of your account.</p>
<script>
const byId = id => document.getElementById(id);
async function send(path, method, body, token) {{
  const headers = {{'Content-Type': 'application/json'}};
  if (token) headers.Authorization = 'Bearer ' + token;
  const res = await fetch(path, {{method, headers, body: JSON.stringify(body)}});
  const data = res.status === 204 ? null : await res.json().catch(() => null);
  if (!res.ok) {{
    const detail = data && data.detail;
    throw new Error(typeof detail === 'string' ? detail : 'Something went wrong. Please try again.');
  }}
  return data;
}}
byId('form').addEventListener('submit', async event => {{
  event.preventDefault();
  const password = byId('password').value;
  byId('button').disabled = true;
  byId('result').textContent = '';
  try {{
    const login = await send('/auth/login', 'POST', {{email: byId('email').value, password}});
    await send('/users/me', 'DELETE', {{password}}, login.access_token);
    byId('form').remove();
    byId('result').textContent = 'Your account has been deleted.';
  }} catch (error) {{
    byId('result').textContent = error.message;
    byId('button').disabled = false;
  }}
}});
</script>
""",
    )
