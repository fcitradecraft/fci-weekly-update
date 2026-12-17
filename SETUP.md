# One-time setup

Do these in order. GitHub steps are in the repository `fcitradecraft/fci-weekly-update`.

## 1. Google: allow the tool to make Gmail drafts

In [Google Cloud Console](https://console.cloud.google.com), using your fcitradecraft.com account:

1. Pick (or create) the project for the newsletter.
2. **APIs & Services > Library**: search for **Gmail API** and click **Enable**.
3. **Google Auth Platform > Audience**: set the user type to **Internal**.
   (With "External" in testing, the sign-in stops working after 7 days.)
4. **Google Auth Platform > Clients > Create client**: type **Desktop app**. Download the
   file and keep it outside this folder, because this repository is public.

## 2. Get the Gmail token

In Terminal, from this folder:

```bash
venv/bin/python -m pip install -r requirements.txt
venv/bin/python get_token.py "/path/to/the/downloaded/credentials file"
```

Your browser opens. Sign in with the account that should hold the drafts and click Allow.
The token is printed in Terminal and saved nowhere else. Google's permission covers sending
as well as drafting, so treat the token like a password. This project has no sending code,
and a check on every push fails if any is added.

## 3. Add six secrets on GitHub

**Settings > Secrets and variables > Actions > New repository secret**. Use these exact names:

| Name | Value |
|---|---|
| `ANTHROPIC_API_KEY` | Your Claude API key |
| `GOOGLE_CLIENT_ID` | `client_id` in the downloaded file |
| `GOOGLE_CLIENT_SECRET` | `client_secret` in the same file |
| `GMAIL_REFRESH_TOKEN` | The token from step 2 |
| `POSTAL_ADDRESS` | Mailing address for the email footer |
| `REPLY_TO` | Address that replies should go to; also shown in the footer |

## 4. Merge to `main`

Schedules and the manual buttons only work once the workflows are on `main`.

## 5. Point news.fcitradecraft.com at the site

1. GitHub, **Settings > Pages**: Source is **GitHub Actions**. Under **Custom domain**, enter
   `news.fcitradecraft.com` and save. (The `CNAME` file alone does not set this.)
2. GoDaddy, **DNS for fcitradecraft.com > Add record**: type `CNAME`, name `news`,
   value `fcitradecraft.github.io`.
3. Back in GitHub Pages, once the domain check passes (minutes to a day), tick **Enforce HTTPS**.

## 6. Run each workflow once

**Actions** tab, choose the workflow, **Run workflow**:

- **Weekly issue**: the new issue should appear at https://news.fcitradecraft.com.
- **Monthly newsletter draft**: covers *last* month, so it needs at least one issue from last
  month in `issues/`. Until then it stops and says so.

## 7. Retire the GoDaddy paste

In GoDaddy, replace the pasted page in the fincrime-news widget one last time with:

```html
<iframe src="https://news.fcitradecraft.com" title="FCI Weekly Update" style="width:100%;height:2400px;border:0"></iframe>
```

Or use a button linking to the new address. Keep the "Articles by Rio Miner" list on that
page: the newsletter's reading room is chosen from it.

## What may go wrong on GitHub

GitHub's computers use shared addresses that some sites block. You will see it like this:

| Problem | What you see |
|---|---|
| Bing News blocks GitHub (41 of the 63 sources) | Nothing published; an Issue showing "Sources reached" as FAIL, with the sources listed |
| Agency sites refuse the collector | Each is listed as not reached; more than 13 in total stops publishing |
| Sites refuse the link checker | Listed as "refused", not counted as broken |
| A script crashes | Nothing published; an Issue linking to the log |
| The Gmail sign-in is revoked | An Issue from the monthly run; repeat step 2 |

Limits are in `gate_config.json`. GitHub emails you about new Issues if you watch the
repository. It may also start a scheduled run late, and it switches schedules off after
60 days without activity in a public repository (the weekly commit normally prevents that).
