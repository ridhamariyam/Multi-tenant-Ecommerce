# Two-step login for super admins

`PLATFORM_ADMIN_LOGIN_CODE=false` on the api service switches the code off for every
super admin: email and password are enough. Set it to `true` to bring the code back.

Super admins can require a 6-digit code from an authenticator app (Google
Authenticator, Microsoft Authenticator, 1Password and the like) as well as
the password.

## Turn it on

1. Sign in at `app.ecommee.online/superadmin/login`.
2. Open the **System** tab, then the **Two-step login** card, and choose **Turn on two-step login**.
3. In the app, add an account using the setup key shown, or open the link on your phone.
4. Type the code the app shows, then choose **Confirm and turn on**.

From then on, signing in asks for the code after the password, both at
`/superadmin/login` and at the client console's `/admin/signin`. Each code
works once. A wrong password never reveals that a code is needed.

## Turn it off

On the same card, enter the password and a current code.

## Lost phone

This can only be done with shell access to the API, never from the web:

```bash
railway ssh -s api -- python -m app.commands.platform_admin reset-two-step someone@example.com
```

The person then signs in with the password and turns it on again. The reset
is written to the platform audit log (`two_step.reset`, actor `shell`).

## Details

- Codes follow RFC 6238 (SHA-1, 6 digits, 30 seconds). One step of clock
  drift either way is allowed, and a used code is refused again.
- The secret is stored encrypted with the secrets key
  (`merchant_accounts.totp_secret`, migration `d6f8a0b2c4e7`).
- Turning it on or off is recorded in the platform audit log.
- Code attempts share the login rate limits.
