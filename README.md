## Steam Free Games Discord Bot

This is a small Python + Flask app with a web UI that:

- Scrapes Steam for games that are **100% off (temporarily free)**.
- Sends a nicely formatted list to your **Discord channel** using a webhook.
- Lets you start the bot from a simple **HTML/CSS/JS** page.

### 1. Requirements

- Python 3.10+
- A Discord webhook URL (channel → Edit Channel → Integrations → Webhooks).

Install dependencies:

```bash
pip install -r requirements.txt
```

### 2. Configure your webhook

Set your Discord webhook URL in an environment variable called `DISCORD_WEBHOOK_URL`.

On PowerShell:

```powershell
$env:DISCORD_WEBHOOK_URL = "https://discord.com/api/webhooks/XXXX/XXXX"
```

> Do **not** commit or share your real webhook URL publicly. If it has already been shared, delete that webhook in Discord and create a new one.

### 3. Run the web app

From the project folder:

```bash
python bot.py
```

Then open this in your browser:

```text
http://localhost:5000
```

Click **“Check Free Games”**. The backend will:

1. Scrape Steam for 100% off deals.
2. Build a message listing the free games and their links.
3. Send the message to your Discord webhook.

### 4. Notes

- The scraping uses the Steam search page and looks for **`-100%`** discounts.
- To change how many games are posted, edit the limit in `build_discord_message` in `bot.py`.

