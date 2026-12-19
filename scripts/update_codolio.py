import argparse
import html
import json
import math
import os
from datetime import datetime, timezone
from pathlib import Path

import requests

API_URL = os.environ.get("CODOLIO_URL", "https://api.codolio.com/user")
TOKEN = os.environ.get("CODOLIO_TOKEN", "")
README_PATH = "README.md"
SVG_PATH = "assets/codolio-stats.svg"
SVG_LIGHT_PATH = "assets/codolio-stats-light.svg"

THEMES = {
    "dark": {
        "bg": "#0D1117",
        "surface": "#161B22",
        "accent": "#58A6FF",
        "highlight": "#79C0FF",
        "muted": "#8B949E",
        "text": "#C9D1D9",
        "border": None,
        "row_rule_opacity": "0.18",
        "divider_opacity": "0.7",
        "ring_track_opacity": "0.2",
        "ring_fill_opacity": "0.95",
        "badge_rule_opacity": "0.22",
        "badge_stroke_opacity": "0.4",
    },
    "light": {
        "bg": "#FFFFFF",
        "surface": "#F6F8FA",
        "accent": "#0969DA",
        "highlight": "#0550AE",
        "muted": "#57606A",
        "text": "#1F2328",
        "border": "#D0D7DE",
        "row_rule_opacity": "0.18",
        "divider_opacity": "0.45",
        "ring_track_opacity": "0.18",
        "ring_fill_opacity": "0.95",
        "badge_rule_opacity": "0.2",
        "badge_stroke_opacity": "0.35",
    },
}

START = "<!-- CODOLIO_STATS_START -->"
END = "<!-- CODOLIO_STATS_END -->"

PLATFORM_ORDER = ("leetcode", "codechef", "geeksforgeeks")

PLATFORM_META = {
    "leetcode": {
        "label": "LeetCode",
        "url": "https://leetcode.com/algofire24/",
        "color": "#ffa116",
        "short": "LC",
    },
    "codechef": {
        "label": "CodeChef",
        "url": "https://www.codechef.com/users/algofire24",
        "color": "#512e18",
        "short": "CC",
    },
    "geeksforgeeks": {
        "label": "GeeksforGeeks",
        "url": "https://www.geeksforgeeks.org/user/algofire24/",
        "color": "#2f8d46",
        "short": "GFG",
    },
}

CODECHEF_BADGE_TIERS = ("diamond", "platinum", "gold", "silver", "bronze")
CODECHEF_BADGE_PRIORITY = (
    "problem solver",
    "daily streak",
    "contest contender",
)


def safe_int(value):
    """Convert nullable API values to integers safely."""
    try:
        return int(value or 0)
    except (TypeError, ValueError):
        return 0


def estimate_text_width(text, font_size=11.5):
    """Estimate rendered width in px for Segoe UI / Ubuntu sans-serif text."""
    scale = font_size / 11.5
    width = 0.0
    for ch in text:
        if ch in "ilIjft1|.,:;!'` ":
            width += 3.8
        elif ch in "mwMW@%#":
            width += 9.4
        elif ch.isupper():
            width += 7.6
        elif ch.isdigit():
            width += 6.7
        else:
            width += 6.3
    return width * scale


def get_leetcode_badges(profile, limit=4):
    """Return top notable LeetCode badges."""
    badges = (profile.get("badgeStats") or {}).get("badgeList") or []
    preferred_terms = ("Knight", "365 Days", "200 Days", "SQL 50")
    notable = []

    for badge in badges:
        name = (badge.get("displayName") or badge.get("name") or "").strip()
        if name and any(term.lower() in name.lower() for term in preferred_terms):
            if name not in notable:
                notable.append(name)

    return notable[:limit]


def get_codechef_badges(profile, limit=3):
    """Return top best CodeChef badges ranked by tier (Diamond > Gold > ...)."""
    badges = (profile.get("badgeStats") or {}).get("badgeList") or []
    ranked = []

    for index, badge in enumerate(badges):
        # CodeChef puts the badge title in `name` and description in `displayName`.
        name = (badge.get("name") or badge.get("displayName") or "").strip()
        if not name:
            continue

        lower_name = name.lower()
        lower_icon = (badge.get("icon") or "").lower()

        tier_rank = len(CODECHEF_BADGE_TIERS)
        for idx, tier in enumerate(CODECHEF_BADGE_TIERS):
            if tier in lower_name or f"/{tier}." in lower_icon:
                tier_rank = idx
                break

        category_rank = len(CODECHEF_BADGE_PRIORITY)
        for idx, category in enumerate(CODECHEF_BADGE_PRIORITY):
            if category in lower_name:
                category_rank = idx
                break

        ranked.append((tier_rank, category_rank, index, name))

    ranked.sort(key=lambda item: (item[0], item[1], item[2]))

    # Prefer Gold and above; fall back to highest available badges if none qualify.
    top_tier = [
        item for item in ranked if item[0] <= CODECHEF_BADGE_TIERS.index("gold")
    ]
    selected = top_tier if top_tier else ranked[:2]

    notable = []
    for _, _, _, name in selected:
        if name not in notable:
            notable.append(name)

    return notable[:limit]


def fetch_codolio_data():
    if not TOKEN:
        raise RuntimeError("CODOLIO_TOKEN environment variable is required.")

    headers = {
        "Authorization": f"Bearer {TOKEN}",
        "Accept": "application/json",
    }
    response = requests.get(API_URL, headers=headers, timeout=30)
    response.raise_for_status()

    payload = response.json()
    if not payload.get("status", {}).get("success", False):
        raise RuntimeError(
            "Codolio API returned an unsuccessful response: "
            f"{payload.get('status', {}).get('message', 'unknown error')}"
        )
    return payload


def extract_stats(payload):
    data = payload.get("data") or {}
    first = (data.get("firstName") or "").strip()
    second = (data.get("secondName") or "").strip()
    full_name = " ".join(part for part in (first, second) if part) or "Developer"
    profile_name = (data.get("profileName") or "").strip()

    profiles = (
        data.get("platformProfiles", {}).get("platformProfiles", []) or []
    )
    selected_profiles = {
        (profile.get("platform") or "").lower(): profile
        for profile in profiles
        if (profile.get("platform") or "").lower() in PLATFORM_ORDER
    }

    platforms = []
    combined_solved = 0

    for platform in PLATFORM_ORDER:
        profile = selected_profiles.get(platform)
        if not profile:
            continue

        user = profile.get("userStats") or {}
        questions = profile.get("totalQuestionStats") or {}
        daily = profile.get("dailyActivityStatsResponse") or {}

        solved = safe_int(questions.get("totalQuestionCounts"))
        combined_solved += solved

        rating = user.get("currentRating")
        max_rating = user.get("maxRating")
        stars = safe_int(user.get("stars"))
        dsa_rating = user.get("dsaRating")
        badge = user.get("contestBadgeName")
        max_streak = daily.get("maxStreak")
        active_days = daily.get("totalActiveDays")

        highlights = []
        if platform == "leetcode":
            if badge:
                highlights.append(badge)
            if max_streak is not None:
                highlights.append(f"{max_streak}d max streak")
        elif platform == "codechef":
            if stars:
                highlights.append(f"{stars}★")
            if dsa_rating is not None:
                highlights.append(f"DSA {dsa_rating}")
        elif platform == "geeksforgeeks":
            gfg_coding_score = os.environ.get("GFG_CODING_SCORE", "").strip()
            if gfg_coding_score:
                highlights.append(f"Coding Score {gfg_coding_score}")
            if active_days is not None:
                highlights.append(f"{active_days} active days")

        platforms.append(
            {
                "key": platform,
                "label": PLATFORM_META[platform]["label"],
                "short": PLATFORM_META[platform]["short"],
                "url": PLATFORM_META[platform]["url"],
                "color": PLATFORM_META[platform]["color"],
                "solved": solved,
                "rating": rating,
                "max_rating": max_rating,
                "highlights": " · ".join(highlights) if highlights else "—",
                "handle": user.get("handle") or "",
            }
        )

    badge_groups = []
    if "leetcode" in selected_profiles:
        lc_badges = get_leetcode_badges(selected_profiles["leetcode"])
        if lc_badges:
            badge_groups.append(
                ("LeetCode", PLATFORM_META["leetcode"]["color"], lc_badges)
            )
    if "codechef" in selected_profiles:
        cc_badges = get_codechef_badges(selected_profiles["codechef"])
        if cc_badges:
            badge_groups.append(
                ("CodeChef", PLATFORM_META["codechef"]["color"], cc_badges)
            )

    return {
        "full_name": full_name,
        "profile_name": profile_name,
        "platforms": platforms,
        "combined_solved": combined_solved,
        "badge_groups": badge_groups,
    }


def build_stats_svg(payload, synced_at=None, theme="dark"):
    """Render a blue-accented SVG card matching GitHub dark or light mode."""
    if theme not in THEMES:
        raise ValueError(f"Unsupported theme: {theme}")
    palette = THEMES[theme]

    stats = extract_stats(payload)
    platforms = stats["platforms"]
    combined_solved = stats["combined_solved"]
    badge_groups = stats["badge_groups"]

    if synced_at is None:
        synced_at = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")

    width = 780
    base_height = 224
    badge_section_height = (
        18 + len(badge_groups) * 34 if badge_groups else 0
    )
    footer_height = 24
    height = base_height + badge_section_height + footer_height

    title = html.escape(f"{stats['full_name']}'s Coding Stats")
    subtitle_parts = ["Codolio"]
    if stats["profile_name"]:
        subtitle_parts.append(f"@{stats['profile_name']}")
    header_right = html.escape(" · ".join(subtitle_parts))

    # Segmented horizontal progress bar (matches Most Used Languages card)
    bar_x = 26
    bar_y = 54
    bar_w = 488
    bar_h = 9
    bar_segments = []
    cursor_x = float(bar_x)
    for idx, item in enumerate(platforms):
        if combined_solved <= 0 or item["solved"] <= 0:
            continue
        if idx == len(platforms) - 1:
            seg_w = max(0.0, (bar_x + bar_w) - cursor_x)
        else:
            seg_w = bar_w * (item["solved"] / combined_solved)
        bar_segments.append(
            f'    <rect x="{cursor_x:.2f}" y="{bar_y}" width="{seg_w:.2f}" '
            f'height="{bar_h}" fill="{item["color"]}" />'
        )
        cursor_x += seg_w

    # Platform rows
    row_svg = []
    row_start_y = 118
    row_step_y = 36
    for idx, item in enumerate(platforms):
        y = row_start_y + idx * row_step_y
        rating_text = (
            str(item["rating"]) if item["rating"] is not None else "—"
        )
        rating_class = "val" if item["rating"] is not None else "muted-val"
        row_svg.append(
            f"""  <g>
    <circle cx="33" cy="{y - 5}" r="4.5" fill="{item['color']}" />
    <text x="46" y="{y}" class="stat">{html.escape(item['label'])}</text>
    <text x="232" y="{y}" text-anchor="end" class="val">{item['solved']:,}</text>
    <text x="312" y="{y}" text-anchor="end" class="{rating_class}">{html.escape(rating_text)}</text>
    <text x="334" y="{y}" class="highlight">{html.escape(item['highlights'])}</text>
  </g>"""
        )

    # Progress ring (matches GitHub Stats & Streak ring)
    ring_cx = 656
    ring_cy = 114
    ring_r = 44
    circumference = 2 * math.pi * ring_r
    # Fill ratio scaled smoothly against a 2,000-problem milestone (clamped 15%..95%)
    fill_ratio = (
        min(0.95, max(0.15, combined_solved / 2000.0))
        if combined_solved > 0
        else 0.0
    )
    dash_offset = circumference * (1.0 - fill_ratio)

    share_parts = []
    for item in platforms:
        pct = (
            round(item["solved"] * 100 / combined_solved)
            if combined_solved > 0
            else 0
        )
        share_parts.append(f"{item['short']} {pct}%")
    ring_caption = html.escape(" · ".join(share_parts))

    # Badges strip
    badge_svg = []
    if badge_groups:
        badge_svg.append(
            f'  <line x1="26" y1="{base_height}" x2="{width - 26}" '
            f'y2="{base_height}" stroke="{palette["accent"]}" '
            f'stroke-opacity="{palette["badge_rule_opacity"]}" stroke-width="1" />'
        )
        for g_idx, (group_name, group_color, names) in enumerate(badge_groups):
            pill_y = base_height + 16 + g_idx * 34
            text_y = pill_y + 16
            badge_svg.append(
                f'  <circle cx="33" cy="{pill_y + 12}" r="3.5" fill="{group_color}" />'
            )
            badge_svg.append(
                f'  <text x="44" y="{text_y}" class="badge-group">{html.escape(group_name)}</text>'
            )

            pill_x = 122.0
            max_x = float(width - 26)
            for name in names:
                pill_w = round(estimate_text_width(name, 11.5) + 22.0, 1)
                if pill_x + pill_w > max_x:
                    break
                pill_cx = pill_x + pill_w / 2.0
                badge_svg.append(
                    f'  <rect x="{pill_x:.1f}" y="{pill_y}" width="{pill_w:.1f}" '
                    f'height="24" rx="12" fill="{palette["surface"]}" stroke="{palette["accent"]}" '
                    f'stroke-opacity="{palette["badge_stroke_opacity"]}" stroke-width="1" />'
                )
                badge_svg.append(
                    f'  <text x="{pill_cx:.1f}" y="{text_y}" text-anchor="middle" '
                    f'class="badge-pill">{html.escape(name)}</text>'
                )
                pill_x += pill_w + 8.0

    if palette["border"]:
        bg_rect = (
            f'  <rect x="0.5" y="0.5" width="{width - 1}" height="{height - 1}" '
            f'rx="4.5" fill="{palette["bg"]}" stroke="{palette["border"]}" stroke-width="1" />'
        )
    else:
        bg_rect = (
            f'  <rect width="{width}" height="{height}" rx="4.5" fill="{palette["bg"]}" />'
        )

    footer_y = height - 10
    svg = f"""<svg width="{width}" height="{height}" viewBox="0 0 {width} {height}" fill="none" xmlns="http://www.w3.org/2000/svg" role="img" aria-labelledby="titleId descId">
  <title id="titleId">{title}</title>
  <desc id="descId">Total solved: {combined_solved:,} problems across LeetCode, CodeChef, and GeeksforGeeks.</desc>
  <style>
    .header {{
      font: 600 18px 'Segoe UI', Ubuntu, Sans-Serif;
      fill: {palette['accent']};
    }}
    .sub-header {{
      font: 400 12px 'Segoe UI', Ubuntu, Sans-Serif;
      fill: {palette['muted']};
    }}
    .col-head {{
      font: 600 10.5px 'Segoe UI', Ubuntu, Sans-Serif;
      fill: {palette['muted']};
      letter-spacing: 0.6px;
    }}
    .stat {{
      font: 600 14px 'Segoe UI', Ubuntu, "Helvetica Neue", Sans-Serif;
      fill: {palette['text']};
    }}
    .val {{
      font: 700 14px 'Segoe UI', Ubuntu, "Helvetica Neue", Sans-Serif;
      fill: {palette['accent']};
    }}
    .muted-val {{
      font: 400 14px 'Segoe UI', Ubuntu, "Helvetica Neue", Sans-Serif;
      fill: {palette['muted']};
    }}
    .highlight {{
      font: 400 12.5px 'Segoe UI', Ubuntu, "Helvetica Neue", Sans-Serif;
      fill: {palette['highlight']};
    }}
    .ring-num {{
      font: 800 22px 'Segoe UI', Ubuntu, Sans-Serif;
      fill: {palette['accent']};
    }}
    .ring-sub {{
      font: 600 9.5px 'Segoe UI', Ubuntu, Sans-Serif;
      fill: {palette['highlight']};
      letter-spacing: 1.2px;
    }}
    .ring-label {{
      font: 600 13.5px 'Segoe UI', Ubuntu, Sans-Serif;
      fill: {palette['accent']};
    }}
    .ring-caption {{
      font: 400 11.5px 'Segoe UI', Ubuntu, Sans-Serif;
      fill: {palette['muted']};
    }}
    .badge-group {{
      font: 600 12px 'Segoe UI', Ubuntu, Sans-Serif;
      fill: {palette['muted']};
    }}
    .badge-pill {{
      font: 600 11.5px 'Segoe UI', Ubuntu, Sans-Serif;
      fill: {palette['accent']};
    }}
    .footer {{
      font: 400 10px 'Segoe UI', Ubuntu, Sans-Serif;
      fill: {palette['muted']};
    }}
  </style>

  <defs>
    <clipPath id="progressBarClip">
      <rect x="{bar_x}" y="{bar_y}" width="{bar_w}" height="{bar_h}" rx="4.5" />
    </clipPath>
  </defs>

{bg_rect}

  <text x="26" y="34" class="header">{title}</text>
  <text x="{width - 26}" y="33" text-anchor="end" class="sub-header">{header_right}</text>

  <rect x="{bar_x}" y="{bar_y}" width="{bar_w}" height="{bar_h}" rx="4.5" fill="{palette['surface']}" />
  <g clip-path="url(#progressBarClip)">
{chr(10).join(bar_segments)}
  </g>

  <text x="46" y="84" class="col-head">PLATFORM</text>
  <text x="232" y="84" text-anchor="end" class="col-head">SOLVED</text>
  <text x="312" y="84" text-anchor="end" class="col-head">RATING</text>
  <text x="334" y="84" class="col-head">HIGHLIGHTS</text>
  <line x1="26" y1="92" x2="514" y2="92" stroke="{palette['accent']}" stroke-opacity="{palette['row_rule_opacity']}" stroke-width="1" />

{chr(10).join(row_svg)}

  <line x1="540" y1="54" x2="540" y2="202" stroke="{palette['accent']}" stroke-opacity="{palette['divider_opacity']}" stroke-width="1" />

  <circle cx="{ring_cx}" cy="{ring_cy}" r="{ring_r}" stroke="{palette['accent']}" stroke-opacity="{palette['ring_track_opacity']}" stroke-width="6" fill="none" />
  <circle cx="{ring_cx}" cy="{ring_cy}" r="{ring_r}" stroke="{palette['accent']}" stroke-opacity="{palette['ring_fill_opacity']}" stroke-width="6" stroke-linecap="round" stroke-dasharray="{circumference:.2f}" stroke-dashoffset="{dash_offset:.2f}" transform="rotate(-90 {ring_cx} {ring_cy})" fill="none" />
  <text x="{ring_cx}" y="{ring_cy + 3}" text-anchor="middle" class="ring-num">{combined_solved:,}</text>
  <text x="{ring_cx}" y="{ring_cy + 20}" text-anchor="middle" class="ring-sub">SOLVED</text>
  <text x="{ring_cx}" y="182" text-anchor="middle" class="ring-label">Total Problems Solved</text>
  <text x="{ring_cx}" y="200" text-anchor="middle" class="ring-caption">{ring_caption}</text>

{chr(10).join(badge_svg)}

  <text x="{width - 26}" y="{footer_y}" text-anchor="end" class="footer">Last synced: {html.escape(synced_at)} · Source: Codolio API</text>
</svg>
"""
    return svg


def build_stats_markdown(payload):
    """Build README snippet referencing the generated Codolio SVG card."""
    stats = extract_stats(payload)
    profile_name = stats["profile_name"]
    codolio_url = (
        f"https://codolio.com/profile/{profile_name}"
        if profile_name
        else "https://codolio.com/"
    )

    platform_links = " · ".join(
        f'<a href="{item["url"]}" target="_blank">{item["label"]}</a>'
        for item in stats["platforms"]
    )

    lines = [
        '<p align="center">',
        f'  <a href="{codolio_url}" target="_blank">',
        "    <picture>",
        f'      <source media="(prefers-color-scheme: dark)" srcset="./{SVG_PATH}" />',
        f'      <source media="(prefers-color-scheme: light)" srcset="./{SVG_LIGHT_PATH}" />',
        f'      <img src="./{SVG_PATH}" alt="{stats["full_name"]}\'s Coding Stats" />',
        "    </picture>",
        "  </a>",
        "</p>",
    ]
    if platform_links:
        lines.append(
            f'<p align="center"><sub>{platform_links}</sub></p>'
        )

    return "\n".join(lines)


def write_svg(svg_content, path=SVG_PATH):
    svg_file = Path(path)
    svg_file.parent.mkdir(parents=True, exist_ok=True)

    existing = (
        svg_file.read_text(encoding="utf-8") if svg_file.exists() else None
    )
    if existing != svg_content:
        svg_file.write_text(svg_content, encoding="utf-8")
        print(f"{path} updated.")
    else:
        print(f"{path} is already up to date.")


def update_readme(markdown):
    with open(README_PATH, "r", encoding="utf-8") as file:
        readme = file.read()

    if START not in readme or END not in readme:
        raise RuntimeError(
            f"Could not find {START} and {END} markers in {README_PATH}"
        )

    start_index = readme.index(START) + len(START)
    end_index = readme.index(END, start_index)

    updated = (
        readme[:start_index]
        + "\n"
        + markdown
        + "\n"
        + readme[end_index:]
    )

    if updated != readme:
        with open(README_PATH, "w", encoding="utf-8") as file:
            file.write(updated)
        print("README.md updated.")
    else:
        print("README.md is already up to date.")


def parse_args():
    parser = argparse.ArgumentParser(
        description="Sync Codolio coding stats SVG card and README block."
    )
    parser.add_argument(
        "--from-file",
        help="Optional path to a local Codolio JSON payload instead of fetching live.",
    )
    return parser.parse_args()


if __name__ == "__main__":
    args = parse_args()
    if args.from_file:
        with open(args.from_file, "r", encoding="utf-8") as file:
            api_data = json.load(file)
    else:
        api_data = fetch_codolio_data()

    svg_dark = build_stats_svg(api_data, theme="dark")
    write_svg(svg_dark, SVG_PATH)

    svg_light = build_stats_svg(api_data, theme="light")
    write_svg(svg_light, SVG_LIGHT_PATH)

    stats_markdown = build_stats_markdown(api_data)
    update_readme(stats_markdown)
