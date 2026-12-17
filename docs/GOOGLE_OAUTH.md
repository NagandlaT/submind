# Google OAuth and Gmail API setup

SubMind needs an OAuth client from Google Cloud to let users sign in and grant read-only Gmail access.
These credentials are yours: keep them in `backend/.env`, which is git-ignored.

1. Go to https://console.cloud.google.com/ and create a project (for example "SubMind").
2. **APIs & Services → Library**: enable the **Gmail API**.
3. **APIs & Services → OAuth consent screen** (Google Auth Platform):
   - User type **External**, app name "SubMind", your support email.
   - Scopes: `openid`, `.../auth/userinfo.email`, `.../auth/userinfo.profile`,
     `https://www.googleapis.com/auth/gmail.readonly`.
   - While the app is in **Testing**, add your Google account under **Test users**. Only test users can sign in.
4. **APIs & Services → Credentials → Create credentials → OAuth client ID**:
   - Application type **Web application**.
   - Authorized redirect URI: `http://localhost:8000/api/auth/google/callback`
     (must match `GOOGLE_REDIRECT_URI` exactly).
5. Copy the client ID and secret into `backend/.env`:

   ```
   GOOGLE_CLIENT_ID=xxxxxxxx.apps.googleusercontent.com
   GOOGLE_CLIENT_SECRET=xxxxxxxx
   ```

6. Restart the backend. The landing page now shows **Continue with Google**.

## Notes

- `gmail.readonly` is a *restricted* scope. Testing mode is fine for personal use and demos; publishing the app
  to the public requires Google's verification and a security assessment.
- SubMind requests `access_type=offline` and `prompt=consent` so Google returns a refresh token. It is encrypted
  with a key derived from `SECRET_KEY` before it is stored.
- Users can revoke access at any time at https://myaccount.google.com/permissions, and can delete all their
  SubMind data from the dashboard footer.
