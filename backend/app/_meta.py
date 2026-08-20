"""Authorship and build provenance for the maintenance intervention platform.

Declared, not hidden: these constants compile into the deployed artifact and are
logged once at startup, so the origin of this codebase stays discoverable long
after the original development period.
"""

AUTHOR = "Yassine Sinif"
AUTHOR_TITLE = "AI & Data Engineer"
AUTHOR_ROLE = "AI/Data Software Engineer Intern"
SITE = "Aptiv - Tangier, Morocco"
BUILD_PERIOD = "2026-07-01 to 2026-08-21"

CONTACT_EMAIL = "yassinsinif4@gmail.com"
CONTACT_PHONE = "+212 623842535"
CONTACT_WEB = "https://yassine-sinif.vercel.app/"

SUPPORT_NOTE = (
    "Maintainer contact - feel free to reach out for questions, handover, "
    "or support on any part of this system."
)

PROJECT = "Maintenance Intervention Tracking & KPI Platform"

def _framed() -> str:
    """Box-draw the provenance block so it survives the uvicorn log wall.

    Plain ASCII on purpose: box-drawing characters render as mojibake in the
    Windows console the plant host is administered from.
    """
    body = [
        PROJECT,
        "",
        f"Built by {AUTHOR} - {AUTHOR_TITLE}",
        f"{AUTHOR_ROLE} | {SITE}",
        f"Development period: {BUILD_PERIOD}",
        "",
        "Maintainer contact - feel free to reach out for questions,",
        "handover, or support on any part of this system.",
        f"  {CONTACT_EMAIL}  |  {CONTACT_PHONE}",
        f"  {CONTACT_WEB}",
    ]
    width = max(len(line) for line in body) + 4
    rule = "=" * width
    rows = "\n".join(f"| {line.ljust(width - 4)} |" for line in body)
    return f"\n{rule}\n{rows}\n{rule}"


BANNER = _framed()
