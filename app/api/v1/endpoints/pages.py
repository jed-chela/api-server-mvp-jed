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
        "Account info: name, email, phone number.",
        "Family data: roles (Parent, Child, Relative, Guest).",
        "Content: photos, stories, chores, events, chat messages.",
        "Device info: to secure logins and manage access.",
        "Payment details: if you subscribe to Premium.",
    ]),
    ("How We Use Your Data", [
        "To provide family features: calendar, chores, rewards, memories, chat.",
        "To personalize your dashboard (e.g., showing chores first if that’s your priority).",
        "To send notifications and reminders.",
        "To process payments (Premium subscriptions).",
        "To improve the app safely with anonymized analytics.",
    ]),
    ("Who Can See Your Data", [
        "Inside your family space: Parents decide what children, relatives, and guests can access.",
        "Afamilia staff do not view your family content unless you request support.",
        "We do not share your data with advertisers.",
    ]),
    ("Children’s Privacy", [
        "Children’s accounts are protected by default.",
        "No child can sign up without a Parent account.",
        "Parents control visibility of children’s data.",
        "We comply with global child-protection standards (COPPA-style).",
    ]),
    ("Data Storage & Security", [
        "Your data is stored securely in encrypted servers.",
        "Photos and messages are accessible only within your family space.",
        "If you delete your account, your family data is permanently erased.",
    ]),
    ("Your Rights", [
        "Access and download your data.",
        "Correct inaccurate information.",
        "Delete your account and all associated family data.",
        "Opt-out of non-essential notifications or emails.",
    ]),
    ("Sharing & Third Parties", [
        "We never sell your data.",
        "Third parties are only used for secure payments and storage services.",
        "Any third-party provider must meet global data protection standards.",
    ]),
    ("Data Retention", [
        "We keep your data as long as your account is active.",
        "Deleted accounts are erased within 30 days.",
    ]),
    ("Updates to This Policy", [
        "We may update this Privacy Policy from time to time.",
        "Parents will be notified of major changes.",
    ]),
    ("Contact Our Data Protection Officer (DPO)", ["Email: privacy@afamilia.app"]),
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
        "<p>Last Updated: 26th Jan 2025</p><p>Your privacy matters to us. Afamilia is built with "
        "families first, meaning your data stays private and secure.</p>"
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
