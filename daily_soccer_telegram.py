
"""Daily soccer fixtures on Telegram using ESPN."""

import os
import sys
from collections import defaultdict
from datetime import datetime, timedelta
from html import escape
from zoneinfo import ZoneInfo

import requests

BOT_TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN")
CHAT_ID = os.environ.get("TELEGRAM_CHAT_ID")

TIMEZONE = "America/New_York"
TZ = ZoneInfo(TIMEZONE)
TZ_LABEL = "Boston time"

ESPN_URL = (
    "https://site.api.espn.com/apis/site/v2/sports/soccer"
)

# League code: (name, emoji, national teams only)
LEAGUES = {
    "eng.1": ("Premier League", "🇬🇧", False),
    "esp.1": ("La Liga", "🇪🇸", False),
    "tur.1": ("Süper Lig", "🇹🇷", False),
    "uefa.champions": ("Champions League", "🏆", False),
    "uefa.europa": ("Europa League", "🏆", False),
    "uefa.europa.conf": ("Conference League", "🏆", False),
    "fifa.world": ("World Cup", "🏆", False),
    "uefa.euro": ("Euros", "🏆", False),
    "uefa.nations": ("Nations League", "🌍", False),
    "fifa.friendly": ("International Friendly", "🇹🇷", True),
    "uefa.worldq": ("World Cup Qualifying", "🇹🇷", True),
    "uefa.euroq": ("Euro Qualifying", "🇹🇷", True),
}

NATIONAL_TEAMS = {"turkey", "türkiye", "turkiye"}


def get_fixtures(day):
    fixtures = []
    errors = []
    seen = set()

    start = datetime.strptime(day, "%Y-%m-%d")
    end = start + timedelta(days=1)

    date_range = (
        start.strftime("%Y%m%d")
        + "-"
        + end.strftime("%Y%m%d")
    )

    with requests.Session() as session:
        for league, (name, emoji, national_only) in LEAGUES.items():
            try:
                response = session.get(
                    f"{ESPN_URL}/{league}/scoreboard",
                    params={"dates": date_range, "limit": 1000},
                    timeout=20,
                )
                response.raise_for_status()

                data = response.json()
                events = data["events"]

                for event in events:
                    kickoff = datetime.fromisoformat(
                        event["date"].replace("Z", "+00:00")
                    ).astimezone(TZ)

                    if kickoff.strftime("%Y-%m-%d") != day:
                        continue

                    competition = event["competitions"][0]
                    competitors = competition["competitors"]

                    teams = {
                        c["homeAway"]: c["team"]["displayName"]
                        for c in competitors
                    }

                    home = teams["home"]
                    away = teams["away"]

                    if national_only:
                        if not {
                            home.casefold(),
                            away.casefold()
                        } & NATIONAL_TEAMS:
                            continue

                    event_id = event["id"]

                    if event_id in seen:
                        continue

                    seen.add(event_id)

                    fixtures.append({
                        "league": league,
                        "home": home,
                        "away": away,
                        "kickoff": kickoff.strftime("%H:%M"),
                    })

                print(f"OK: {name}")

            except (
                requests.RequestException,
                ValueError,
                KeyError,
                IndexError,
                TypeError,
            ) as error:
                print(f"ERROR: {name}: {type(error).__name__}")
                errors.append(name)

    return fixtures, errors


def build_message(fixtures, day, errors):
    pretty_day = datetime.strptime(
        day, "%Y-%m-%d"
    ).strftime("%A, %B %d")

    header = (
        "⚽ <b>Today's Matches</b>\n"
        f"📅 {pretty_day} · 🕒 {TZ_LABEL}"
    )

    groups = defaultdict(list)

    for fixture in fixtures:
        groups[fixture["league"]].append(fixture)

    blocks = [header]

    for league, (name, emoji, _) in LEAGUES.items():
        matches = groups.get(league, [])

        if not matches:
            continue

        lines = []

        for match in sorted(
            matches, key=lambda m: m["kickoff"]
        ):
            kickoff = match["kickoff"]
            home = escape(match["home"])
            away = escape(match["away"])

            lines.append(
                f"<code>{kickoff}</code>  {home} 🆚 {away}"
            )

        blocks.append(
            f"{emoji} <b>{escape(name)}</b>\n"
            + "\n".join(lines)
        )

    if not fixtures:
        if errors:
            blocks.append("⚠️ No matches retrieved.")
        else:
            blocks.append("😴 No matches today.")

    if errors:
        blocks.append(
            "⚠️ <b>Unavailable competitions:</b>\n"
            + "\n".join(escape(name) for name in errors)
        )

    return "\n\n".join(blocks)


def send_telegram(text):
    if not BOT_TOKEN or not CHAT_ID:
        raise RuntimeError(
            "Missing Telegram environment variables."
        )

    url = (
        f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage"
    )

    try:
        response = requests.post(
            url,
            json={
                "chat_id": CHAT_ID,
                "text": text,
                "parse_mode": "HTML",
            },
            timeout=15,
        )

        if not response.ok:
            raise RuntimeError(
                f"Telegram HTTP error: {response.status_code}"
            )

        if not response.json().get("ok"):
            raise RuntimeError("Telegram rejected the message.")

    except requests.RequestException:
        raise RuntimeError(
            "Telegram connection failed."
        ) from None


if __name__ == "__main__":
    today = datetime.now(TZ).strftime("%Y-%m-%d")

    fixtures, errors = get_fixtures(today)
    message = build_message(fixtures, today, errors)

    print(message)

    if "--dry-run" not in sys.argv:
        send_telegram(message)
        print("Telegram message sent successfully.")

    if errors:
        sys.exit(1)
