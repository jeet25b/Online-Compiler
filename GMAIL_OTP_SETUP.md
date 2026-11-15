# Gmail SMTP OTP setup (current default)

The Online Compiler now defaults to the same delivery method as New project: smtp.gmail.com, port 587, STARTTLS, Gmail login and Google App Password. The mandatory email OTP flow is retained. No Gmail credentials have been configured by this code change.

1. Enable 2-Step Verification for the sender's Google account and create an App Password if available for that account. Use the App Password, not the regular account password.
2. Add the following private environment variables to the hosting service (or .env locally):

```
ACCOUNT_EMAIL_PROVIDER=gmail_smtp
EMAIL_VERIFICATION_MODE=otp
GMAIL_LOGIN_EMAIL=your-sender@gmail.com
GMAIL_APP_PASSWORD=your-google-app-password
DEFAULT_FROM_EMAIL=Online Compiler <your-sender@gmail.com>
```

3. If ACCOUNT_EMAIL_PROVIDER was previously set to gmail, replace it with gmail_smtp. OAuth credentials are not needed for SMTP. Existing environment settings take priority over defaults.
4. Restart/redeploy after applying the OTP migration. Test with a real registration inbox. Codes expire in ten minutes, allow five attempts, and require a one-minute resend cooldown. Password recovery uses the same sender.

**Render Free blocks outbound ports 25, 465 and 587. Gmail SMTP cannot deliver on that plan.** Use hosting that permits port 587 or select the retained Gmail API option below. Changing passwords cannot fix a blocked network port. No live delivery has been tested.

Google App Password instructions: https://support.google.com/mail/answer/185833
Render hosting restrictions: https://render.com/docs/free

---

# Gmail OTP on Render

The Gmail API sends through HTTPS port 443, so Render Free SMTP restrictions do not affect this backend. Registration email remains required. Gmail mode uses a six-digit verification code by default; password recovery continues to use a single-use link delivered through the same Gmail backend. Existing accounts and passwords are not changed.

## Authorize one sender mailbox

1. Create or select a project in Google Cloud Console and enable the Gmail API.
2. Configure Google Auth Platform branding, audience, and data access. Request only `https://www.googleapis.com/auth/gmail.send` for sending email. Only the administrator's sender mailbox needs to authorize the application; students do not grant access to their Gmail accounts and may register with any email provider.
3. Create an OAuth client of type Web application. For the one-time setup below, add `https://developers.google.com/oauthplayground` as an authorized redirect URI.
4. Open Google's OAuth 2.0 Playground at https://developers.google.com/oauthplayground/ . In its settings, select Use your own OAuth credentials and enter that client's ID and secret. Use offline access and consent so Google issues a refresh token for YOUR client, not the Playground's shared client.
5. Authorize only the gmail.send scope while signed in to the Gmail account you want to use as sender. Exchange the authorization code for tokens. Copy the refresh token privately into Render's environment settings; do not place it in source code, screenshots, chat or logs.
6. External OAuth applications in Testing have refresh tokens that typically expire after seven days for this scope. Complete the appropriate production publishing/verification requirements for your Google application before relying on it for ongoing registration. Publishing status does not mean a token can never be revoked. Follow Google's current OAuth consent and Gmail policies.

Use these Render environment variables:

```
ACCOUNT_EMAIL_PROVIDER=gmail
EMAIL_VERIFICATION_MODE=otp
GMAIL_CLIENT_ID=your-client-id
GMAIL_CLIENT_SECRET=your-client-secret
GMAIL_REFRESH_TOKEN=your-offline-refresh-token
DEFAULT_FROM_EMAIL=Online Compiler <your-authorized-sender@gmail.com>
```

The From address must be the authorized mailbox or an alias configured for that Gmail account. An API key or Gmail App Password cannot replace the OAuth refresh token. Keep existing DATABASE_URL, DJANGO_SECRET_KEY, and DB_CREDENTIALS_ENCRYPTION_KEY unchanged.

## Deploy and verify

Deploy the updated source to Render. The existing start.py startup runs migrations, including compiler_portal 0003_accountemail_otp. For other startup commands, run `python manage.py migrate` before accepting registrations. The migration adds OTP fields without changing existing account data.

Register using a real recipient inbox. The application creates an inactive account and sends a code, then shows the Verify email form. Enter the code within ten minutes to activate the account. The code is stored as a keyed digest, is single-use, and allows at most five guesses. Resends require a one-minute cooldown and share existing per-address and global mail budgets. A new code invalidates the previous one. A failed first email rolls back account creation. Check the Gmail sender's Sent folder and recipient spam folder when diagnosing delivery.

Users who leave the verification screen can open `/accounts/verify-email/` or use Resend verification email / code from the registration page. Administrator password reset never activates an unverified account. Codes and OAuth secrets must not be logged. Google mailbox sending limits still apply; review them for your expected signup volume.

No Gmail authorization, real email sending, live account creation, or Render deployment is performed by the implementation tests.

## References

- https://developers.google.com/workspace/gmail/api/guides/sending
- https://developers.google.com/workspace/gmail/api/auth/scopes
- https://developers.google.com/identity/protocols/oauth2/web-server
- https://developers.google.com/identity/protocols/oauth2#expiration
- https://render.com/docs/free
