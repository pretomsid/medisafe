"""Email templates. Plain-text and HTML versions of each message; inline styles only (email clients ignore CSS files).
MediSafe colours: brand indigo #4F46E5, ink #0F172A, slate #64748B."""
from html import escape


def otp_email(code, name, minutes):
    """(subject, text, html) for the email verification code."""
    first = (name or "").split()[0] if (name or "").strip() else "there"
    subject = f"{code} is your MediSafe verification code"
    text = (f"Hello {first},\n\n"
            f"Your MediSafe verification code is: {code}\n\n"
            f"Enter it on the registration page within {minutes} minutes to finish creating your account.\n"
            "Never share this code with anyone. MediSafe staff will never ask for it.\n\n"
            "If you didn't try to create a MediSafe account, you can ignore this email; no account is created "
            "without the code.\n\n- The MediSafe team")
    digits = "".join(
        f'<span style="display:inline-block;min-width:40px;padding:10px 0;margin:0 3px;border-radius:10px;'
        f'background:#EEF2FF;color:#3730A3;font:700 28px/1.2 Arial,Helvetica,sans-serif;text-align:center">{d}</span>'
        for d in code)
    html = f"""<!DOCTYPE html>
<html lang="en"><body style="margin:0;padding:0;background:#F1F5F9">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background:#F1F5F9;padding:32px 12px">
<tr><td align="center">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0"
       style="max-width:520px;background:#FFFFFF;border-radius:20px;overflow:hidden;font-family:Arial,Helvetica,sans-serif">
  <tr><td style="background:#4F46E5;padding:22px 28px;color:#FFFFFF;font:700 22px Arial,Helvetica,sans-serif">
    MediSafe
    <div style="font:400 13px Arial,Helvetica,sans-serif;opacity:.85;margin-top:2px">Your medicines, safer</div>
  </td></tr>
  <tr><td style="padding:28px;color:#0F172A;font-size:15px;line-height:1.6">
    <p style="margin:0 0 12px">Hello {escape(first)},</p>
    <p style="margin:0 0 20px">Use this code to verify your email address and finish creating your MediSafe account:</p>
    <div style="text-align:center;margin:0 0 20px">{digits}</div>
    <p style="margin:0 0 8px;color:#475569;font-size:14px">The code expires in <b>{minutes} minutes</b>.
       Never share it with anyone; MediSafe staff will never ask for it.</p>
    <p style="margin:16px 0 0;color:#64748B;font-size:13px">If you didn't try to create a MediSafe account, ignore this
       email. No account is created without the code.</p>
  </td></tr>
  <tr><td style="padding:16px 28px;background:#F8FAFC;color:#94A3B8;font-size:12px">
    MediSafe is for information only and doesn't replace your doctor or pharmacist.
  </td></tr>
</table>
</td></tr></table>
</body></html>"""
    return subject, text, html
