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

The timer and the manual buttons only work once the workflows are on `main`.

## 5. Run each workflow once

**Actions** tab, choose the workflow, **Run workflow**:

- **Weekly issue**: the new issue should appear at https://fcitradecraft.github.io/fci-weekly-update/.
- **Monthly newsletter draft**: covers *last* month, so it needs at least one issue from last
  month in `issues/`. Until then it stops and says so.

## 6. Make the website update itself

Visitors keep using https://fcitradecraft.com/fincrime-news. Do this once, after the weekly
workflow has published its first issue:

1. In GoDaddy, open the fincrime-news page and the widget that holds the pasted update.
2. Replace all of its code with the code below.
3. Publish, then check the page on a computer and a phone.

```html
<script>
try {
  var page = new XMLHttpRequest();
  page.open("GET", "https://fcitradecraft.github.io/fci-weekly-update/", false);
  page.send();
  if (page.status !== 200) throw page.status;
  document.write(page.responseText);
} catch (error) {
  document.write('<p><a href="https://fcitradecraft.github.io/fci-weekly-update/" target="_blank">Read this week\'s update</a></p>');
}
</script>
```

(`page.send()` here asks for the web page. It has nothing to do with email.)

From then on the page loads the latest issue each time someone opens it.

## 7. Show the reading room on the website

The reading room (Rio's writing, quotes, podcasts and talks) is its own page at
https://fcitradecraft.github.io/fci-weekly-update/reading-room/. It is built from
`reading_room.json`, which the newsletter also reads. Do this once:

1. In GoDaddy, on the fincrime-news page, delete the "Articles by Rio Miner" section. The
   newsletter no longer reads it.
2. Add an HTML widget where it was, and paste the code below.
3. Publish, then check the page on a computer and a phone.

```html
<script>
try {
  var page = new XMLHttpRequest();
  page.open("GET", "https://fcitradecraft.github.io/fci-weekly-update/reading-room/", false);
  page.send();
  if (page.status !== 200) throw page.status;
  document.write(page.responseText);
} catch (error) {
  document.write('<p><a href="https://fcitradecraft.github.io/fci-weekly-update/reading-room/" target="_blank">Visit the FCIT Reading Room</a></p>');
}
</script>
```

## 8. Set the timer

Google starts both workflows: the weekly issue on Mondays and the newsletter on the 1st,
between 5 and 6 am Pacific.

1. On GitHub, open your profile picture > **Settings > Developer settings > Personal access
   tokens > Fine-grained tokens > Generate new token**:
   - Resource owner: **fcitradecraft**
   - Expiration: the longest offered (up to a year)
   - Repository access: **Only select repositories**, `fci-weekly-update`
   - Permissions > Repository > **Actions: Read and write**

   Copy the key. Treat it like a password.
2. At [script.google.com](https://script.google.com), click **New project**. Replace the code
   with everything in `timer.gs` and save.
3. **Project Settings** (gear) > **Script Properties > Add script property**: name
   `GITHUB_KEY`, value the key. Save.
4. Back in the editor, choose **setUp** in the menu next to Run and click **Run** once. Allow
   the permissions. **Triggers** (clock) should now list `weekly` and `monthly`.
5. To test, choose **weekly** and click **Run**. A new run should appear on GitHub's
   **Actions** tab. This publishes a fresh issue.

When the key expires, make a new one and replace the value in step 3.

## What may go wrong on GitHub

GitHub's computers use shared addresses that some sites block. You will see it like this:

| Problem | What you see |
|---|---|
| Bing News blocks GitHub (64 of the 86 sources) | Nothing published; an Issue showing "Sources reached" as FAIL, with the sources listed |
| Agency sites refuse the collector | Each is listed as not reached; more than 13 in total stops publishing |
| Sites refuse the link checker | Listed as "refused", not counted as broken |
| The timer's key expired | No new run on the Actions tab, and a failure email from Google; replace the key (step 8) |
| A script crashes | Nothing published; an Issue linking to the log |
| The Gmail sign-in is revoked | An Issue from the monthly run; repeat step 2 |

Limits are in `gate_config.json`. GitHub emails you about new Issues if you watch the
repository.
