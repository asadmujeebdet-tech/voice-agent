# Google access

Use a dedicated Google Cloud project for this app. Google service permissions are separate from OAuth consent. Configure accounts with read access wherever possible.

## Cloud project and consent

1. Open [Cloud Console](https://console.cloud.google.com/), select or create the dedicated project, and open APIs & Services → Library. Enable **Google Analytics Data API**, **Google Analytics Admin API**, **AdMob API** and **Google Ads API**. The service hosts are analyticsdata.googleapis.com, analyticsadmin.googleapis.com, admob.googleapis.com and googleads.googleapis.com.
2. Under Google Auth Platform configure Branding, Audience and Data Access. Provide a support email and contact details. Use Internal only when all identities are in your eligible Workspace organization. Otherwise choose External. While in Testing add every target Google email as a test user. External Testing refresh tokens for these scopes generally expire after seven days. Follow Google's verification requirements if moving to production.
3. Add the scopes below. In Clients create a **Desktop app** OAuth client and download its JSON outside the app folder. Use the installed-app type. The development redirect is the IPv4 loopback root `http://127.0.0.1:8765/`. The running backend handles this address directly. Desktop clients use loopback redirects without a web-client redirect whitelist. Keep the port free. Start sign-in from the application.
4. Give the identity access inside each product. In Analytics use property or account access management, at least Viewer, and allow the requested revenue data. In AdMob use a publisher identity that can view reports. In Ads grant read-only access to the customer or a linked manager.
5. Run Start.cmd and open Google Accounts. On the first sign-in, choose your Desktop OAuth JSON in the Windows picker. If that picker is unavailable, close the app and run Credentials.cmd with the path to the JSON. Protect the original file outside the source folder.
6. Finish browser consent, close the success tab and return to the original tab. Reporting resources appear automatically after discovery. Use Add or reconnect Google account for each additional email. Check permissions beneath each email. Refresh runs discovery across all identities.

| Scope | Use |
| --- | --- |
| openid and email | Verify the signed-in Google identity and display the email |
| https://www.googleapis.com/auth/analytics.readonly | GA4 account summaries, property metadata, historical and realtime reports |
| https://www.googleapis.com/auth/admob.report | AdMob publisher list, account lookup and Network reports |
| https://www.googleapis.com/auth/adwords | Google Ads reporting and discovery. The Google scope also permits changes for sufficiently privileged users. Assign read-only Ads roles. |

## Google Ads API project access

This client uses Google Cloud project access for the Ads API. The Google Ads API access level is now assigned to the Google Cloud project that owns the OAuth client ID used by this app. The application does not ask for, store, or send a developer token.

1. Enable **Google Ads API** in the same Cloud project used for the Desktop OAuth client.
2. Open **Google Ads API** in the Cloud Console and check the project's access level.
3. Enabling the API grants Test access. Test access works only with test accounts. Apply for **Explorer** access to report on production accounts. Explorer currently allows up to 2,880 production operations per rolling 24-hour period. Apply for Basic or Standard only when the expected workload requires it.
4. Ensure the connected Google identity has read-only access to each Ads customer or manager hierarchy. The app sends `login-customer-id` only when reporting through a manager account.
5. If production requests fail with `CLOUD_PROJECT_NOT_APPROVED_FOR_PRODUCTION`, check the API access level on the OAuth client's Cloud project. Reconnecting OAuth does not grant a higher project access level.

The app requests the Google Ads OAuth scope (`https://www.googleapis.com/auth/adwords`) on every sign-in. This OAuth scope is broader than read-only, so grant users read-only roles in Google Ads. The application exposes reporting and discovery only; it has no campaign, budget, ad, or ad-unit mutation tools.

See Google's [developer token sunset and migration guide](https://developers.google.com/google-ads/api/docs/api-policy/developer-token), [project access levels and operation quotas](https://developers.google.com/google-ads/api/docs/api-policy/access-levels), and [OAuth setup](https://developers.google.com/google-ads/api/docs/oauth/overview).

## Multiple publishers and properties

The [AdMob accounts list](https://developers.google.com/admob/api/reference/rest/v1/accounts/list) can return only the publisher most recently accessed in the AdMob UI. Connect each identity and, where needed, add known publisher IDs to the publishers array in config.json. Use the pub- prefix with the actual 16 digits, not an app or ad unit ID. On Refresh each ID is checked with [accounts.get](https://developers.google.com/admob/api/reference/rest/v1/accounts/get). A denied lookup never creates a selectable resource. A configured ID may generate an expected permission warning under other identities.

GA4 uses [accountSummaries.list](https://developers.google.com/analytics/devguides/config/admin/v1/rest/v1beta/accountSummaries/list) and a property lookup for time zone and currency. Look for the numeric property ID, not a G- measurement ID. If two users have access to the same property, choose the exact identity in the picker.

## OAuth lifecycle

The app uses the system browser, a single-use ten-minute state, PKCE S256, offline access and a verified userinfo response. Each pending browser login has an independent single-use state. Up to ten can be outstanding. The callback redirects away from the code URL before showing a status page. Access tokens are refreshed in RAM. **Forget locally** removes the saved grant on this computer. **Revoke & disconnect** also requests Google revocation, which can invalidate all grants for that identity in the same Cloud project. If revocation fails, use [Google Account connections](https://myaccount.google.com/connections) and then forget locally.

See [Google Desktop OAuth](https://developers.google.com/identity/protocols/oauth2/native-app), [refresh token expiration](https://developers.google.com/identity/protocols/oauth2#expiration) and [Ads authentication](https://developers.google.com/google-ads/api/docs/oauth/internals).
