#!/usr/bin/env python3
"""Render the integrated final Round 3 submission using the BriefReady logo and genuine captures.

Run at the repository root with Python plus reportlab and Pillow.
"""
from pathlib import Path
from xml.sax.saxutils import escape

from PIL import Image
from reportlab.lib.colors import HexColor, white
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas
from reportlab.platypus import Paragraph

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "output" / "round3-final"
CAPTURES = OUT / "screenshots"
LIVE = OUT / "live-verification"
GUIDE = OUT / "feature-guide"
LOGO = ROOT / "frontend" / "public" / "briefready-logo.png"
SITE = "https://briefready-workspace.vercel.app/"
REPO = "https://github.com/karthik-kavuri/BriefReady"
W, H = 720, 900
M, CW = 52, 616
INK, MID, MUTED = map(HexColor, ("#202338", "#3B4059", "#525973"))
BRAND, DEEP, SOFT, PAPER, LINE = map(
    HexColor, ("#5356D7", "#252653", "#EAEAFE", "#F7F7FC", "#DCDFF0")
)
MINT = HexColor("#DFF1EB")

font_root = OUT / "fonts"
for name, file, default in (
    ("Text", "DejaVuSans.ttf", "Helvetica"),
    ("Label", "DejaVuSans-Bold.ttf", "Helvetica-Bold"),
):
    if (font_root / file).exists():
        pdfmetrics.registerFont(TTFont(name, str(font_root / file)))
    else:
        globals()[name.upper()] = default
TEXT = globals().get("TEXT", "Text")
LABEL = globals().get("LABEL", "Label")
OUT.mkdir(parents=True, exist_ok=True)
c = Canvas(str(OUT / "BriefReady_Round3_Final_Submission.pdf"), pagesize=(W, H), pageCompression=1)
c.setTitle("BriefReady | Final Round 3 Submission")
c.setAuthor("Team Nexus | Kavuri Karthik")
c.setSubject("Product workflow, technical architecture and verified implementation")
page = 0


def rectangle(x, y, width, height, fill, radius=0, stroke=None):
    c.setFillColor(fill)
    c.setStrokeColor(stroke or fill)
    if radius:
        c.roundRect(x, H - y - height, width, height, radius, fill=1, stroke=bool(stroke))
    else:
        c.rect(x, H - y - height, width, height, fill=1, stroke=bool(stroke))


def line(x1, y1, x2, y2, color=LINE):
    c.setStrokeColor(color)
    c.setLineWidth(1.2)
    c.line(x1, H - y1, x2, H - y2)


def arrow(x1, y1, x2, y2, color=BRAND):
    line(x1, y1, x2, y2, color)
    if x1 == x2:
        d = 1 if y2 > y1 else -1
        line(x2 - 5, y2 - d * 7, x2, y2, color)
        line(x2 + 5, y2 - d * 7, x2, y2, color)
    else:
        d = 1 if x2 > x1 else -1
        line(x2 - d * 7, y2 - 5, x2, y2, color)
        line(x2 - d * 7, y2 + 5, x2, y2, color)


def text(value, x, y, width=CW, size=13, leading=None, color=INK, bold=False):
    style = ParagraphStyle("briefready", fontName=LABEL if bold else TEXT,
                           fontSize=size, leading=leading or size * 1.42,
                           textColor=color, alignment=TA_LEFT, splitLongWords=False)
    p = Paragraph(value, style)
    _, height = p.wrap(width, H)
    if y + height > (891 if y >= 856 else 852):
        raise ValueError(f"Text crosses footer on page {page}: {value[:65]}")
    p.drawOn(c, x, H - y - height)
    return y + height


def label(value, x, y, color=BRAND):
    return text(value, x, y, size=10, leading=13, color=color, bold=True)


def plain(value, x, y, width=CW, **options):
    return text(escape(value), x, y, width, **options)


def link(label_text, address, x, y, width=CW, color=BRAND):
    return text(f'<link href="{escape(address)}" color="{color.hexval()}"><u>{escape(label_text)}</u></link>',
                x, y, width, size=12, color=color)


def image(path, x, y, width, height, cover=False):
    with Image.open(path) as source:
        w0, h0 = source.size
    scale = min(width / w0, height / h0)
    w, h = w0 * scale, h0 * scale
    left = x + (width - w) / 2
    top = y if cover else y + (height - h) / 2
    c.drawImage(ImageReader(str(path)), left, H - top - h, width=w, height=h, mask="auto")
    return top + h


def start(section, title, intro):
    global page
    page += 1
    rectangle(0, 0, W, H, white)
    rectangle(0, 0, W, 9, BRAND)
    label(section.upper(), M, 38)
    title_size = min(34, 34 * CW / max(CW, pdfmetrics.stringWidth(title, LABEL, 34)))
    title_bottom = plain(title, M, 62, size=title_size, leading=39, bold=True)
    if title_bottom > 115:
        raise ValueError(f"Page {page} title must fit a single line: {title}")
    plain(intro, M, 121, size=13, leading=19, color=MID)
    line(M, 856, W - M, 856)
    plain("BRIEFREADY  /  ROUND 3  /  TEAM NEXUS", M, 869, 500, size=8, color=MUTED, bold=True)
    plain(f"{page:02d}", W - 77, 867, 25, size=10, color=BRAND, bold=True)
    c.bookmarkPage(f"p{page}")
    c.addOutlineEntry(title, f"p{page}", level=0)


def finish():
    c.showPage()


def block(x, y, width, title, value, fill=SOFT, height=83, size=11):
    rectangle(x, y, width, height, fill, 10)
    plain(title, x + 14, y + 11, width - 28, size=12, leading=15, color=DEEP, bold=True)
    plain(value, x + 14, y + 32, width - 28, size=size, leading=15, color=MID)


def table(rows, y, widths, height, header):
    for i, cells in enumerate([header, *rows]):
        x = M
        for j, value in enumerate(cells):
            fill = DEEP if i == 0 else PAPER if i % 2 else white
            rectangle(x, y, widths[j], height if i else 40, fill)
            plain(value, x + 10, y + 10, widths[j] - 20, size=10.5,
                  leading=14, color=white if not i else INK, bold=not i or j == 0)
            x += widths[j]
        y += height if i else 40
        line(M, y, M + sum(widths), y)
    return y


# The figure definitions below also generate standalone SVGs.
from html import escape as xml
from textwrap import wrap

EVIDENCE = OUT / "enhanced-evidence"
FIGURES = OUT / "final-submission-evidence" / "diagrams"
FIGURES.mkdir(parents=True, exist_ok=True)
PANEL = HexColor("#F0F2FB")
DARK = HexColor("#171938")
SEA = HexColor("#176652")
DIM_WHITE = HexColor("#D0D2FA")
OWNER_LOGIN = SITE + "freelancer/login"
CLIENT_LOGIN = SITE + "client/login"
README_URL = REPO + "/blob/main/README.md"
TEST_URL = REPO + "/blob/main/TESTING_REPORT.md"

O = "FREELANCER"
K = "CLIENT"
P = "PUBLIC"
case_request = (
    "Build a book catalogue website for Northstar Bookshop. Visitors can browse books and search by title. "
    "We will supply cover photos and book titles. Do not include online payments. We have not set a project budget."
)


def section(title, intro, rubric):
    start(rubric, title, intro)


def picture(file, role, caption, x=M, y=185, width=CW, height=405, crop=None):
    folder, _, name = file.partition("/")
    directory = {"local": CAPTURES, "live": LIVE, "guide": GUIDE,
                 "now": EVIDENCE / "screens"}[folder]
    path = directory / name
    with Image.open(path) as src:
        if crop:
            w, h = src.size
            src = src.crop(tuple(round(v * (w if i % 2 == 0 else h)) for i, v in enumerate(crop)))
        w, h = src.size
        fitted = min(width / w, height / h)
        dw, dh = w * fitted, h * fitted
        rectangle(x, y + 21, width, height, PAPER, 6, LINE)
        c.drawImage(ImageReader(src), x + (width - dw) / 2, H - y - 21 - (height + dh) / 2,
                    dw, dh, mask="auto")
    label(role, x, y)
    plain(caption, x, y + height + 30, width, size=10, leading=15, color=MUTED)


def inset(y, title, detail, fill=PANEL):
    rectangle(M, y, CW, 94, fill, 8)
    label(title, M + 17, y + 13)
    plain(detail, M + 17, y + 37, CW - 34, size=12, leading=18, color=MID)


def pair(y, left, right, height=105):
    width = (CW - 16) / 2
    block(M, y, width, *left, height=height)
    block(M + width + 16, y, width, *right, height=height, fill=PANEL)


def trail(rows, y=188, spacing=114):
    line(M + 16, y + 12, M + 16, y + (len(rows) - 1) * spacing + 12)
    for i, (title, detail) in enumerate(rows):
        top = y + i * spacing
        rectangle(M + 1, top, 30, 28, BRAND, 5)
        plain(str(i + 1).zfill(2), M + 7, top + 6, 20, size=10, color=white, bold=True)
        plain(title, M + 52, top, CW - 57, size=17, bold=True)
        plain(detail, M + 52, top + 32, CW - 65, size=12, leading=18, color=MID)


def matrix(rows, y=185, rowheight=96):
    table(rows, y, [117, 155, 189, 67, 88], rowheight,
          ["Scenario", "Expected", "Observed", "Result", "Evidence"])


def diagram(slug, title, rows):
    """Draw three sequential layers. The center connector joins layer cards as a batch."""
    a = 191
    box_h = 108
    stride = 136
    svg = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="650" height="450" viewBox="0 0 650 450">',
        '<rect width="650" height="450" fill="#fff"/>',
        f'<text x="17" y="21" font-family="sans-serif" font-size="17" font-weight="bold" fill="#171938">{xml(title)}</text>',
    ]
    for index, row in enumerate(rows):
        y = a + index * stride
        gap = 12
        width = (CW - (len(row) - 1) * gap) / len(row)
        for j, (heading, detail) in enumerate(row):
            x = M + j * (width + gap)
            fill = (SOFT, PANEL, MINT)[index]
            rectangle(x, y, width, box_h, fill, 8, LINE)
            plain(heading, x + 13, y + 12, width - 26, size=12, leading=15, bold=True)
            plain(detail, x + 13, y + 44, width - 26, size=10, leading=14, color=MID)
            sx, sy = x - M + 17, y - a + 34
            svg.append(f'<rect x="{sx}" y="{sy}" width="{width}" height="{box_h}" rx="8" fill="{fill.hexval().replace("0x", "#")}"/>')
            for n, s in enumerate(wrap(heading, 30 if len(row) == 3 else 41)):
                svg.append(f'<text x="{sx + 13}" y="{sy + 19 + n * 14}" font-family="sans-serif" font-size="12" font-weight="bold" fill="#171938">{xml(s)}</text>')
            for n, s in enumerate(wrap(detail, 31 if len(row) == 3 else 49)):
                svg.append(f'<text x="{sx + 13}" y="{sy + 54 + n * 14}" font-family="sans-serif" font-size="10" fill="#3B4059">{xml(s)}</text>')
        if index < len(rows) - 1:
            arrow(M + CW / 2, y + box_h + 4, M + CW / 2, y + stride - 4)
            sy = y - a + 34 + box_h
            svg.append(f'<path d="M 325 {sy + 4} v 20 m -5 -7 l 5 7 5 -7" fill="none" stroke="#5356D7"/>')
    svg.append("</svg>")
    (FIGURES / f"{slug}.svg").write_text("\n".join(svg) + "\n", encoding="utf-8")


# Cover
page += 1
rectangle(0, 0, W, H, DARK)
rectangle(M, 67, 140, 58, white, 12)
image(LOGO, M + 10, 78, 120, 36)
label("TRYHACKINGME HACKATHON   /   ROUND 3", M, 168, DIM_WHITE)
plain("BriefReady", M - 3, 211, size=69, leading=77, color=white, bold=True)
plain("From a client request to an agreed brief and a plan you can deliver", M, 313, 550,
      size=31, leading=40, color=white, bold=True)
plain("Final product submission   /   19 December 2026", M, 434, size=17, color=DIM_WHITE)
line(M, 522, W - M, 522, HexColor("#535583"))
for i, (title, subtitle) in enumerate((
    ("Team Nexus", "Team leader and sole participant"), ("Kavuri Karthik", "IIITDM Kancheepuram"),
)):
    x = M + i * 300
    plain(title, x, 555, 268, size=19, color=white, bold=True)
    plain(subtitle, x, 589, 268, size=13, color=DIM_WHITE)
link("Open the live product", SITE, M, 704, 240, DIM_WHITE)
link("Browse the repository", REPO, M + 300, 704, 240, DIM_WHITE)
plain("WE CODE CODERS  /  PRODUCT CASE STUDY AND VERIFICATION", M, 820, size=9, color=DIM_WHITE, bold=True)
c.bookmarkPage("p1")
c.addOutlineEntry("Cover", "p1", level=0)
finish()

section("One workspace from request to delivery",
        "BriefReady serves freelance developers, designers and small delivery teams working with clients who may start with an incomplete request.",
        "Executive summary")
inset(180, "THE PROBLEM IN PRACTICE", "A client approves INR 10,000 for work estimated at INR 22,000. BriefReady shows the INR 12,000 gap, keeps both figures and lets the freelancer review what can fit before committing.")
trail([
    ("A planner that follows the evidence", "Generate an editable roadmap from accepted scope and update it as answers change, with progress visible to authorized clients."),
    ("Private workspaces that persist", "Separate freelancer and client accounts carry projects and connections across sessions."),
    ("A client portal with accountable decisions", "Clients clarify, approve exact brief revisions and collaborate with individual permissions. Eligible changes can be reversed by their authors."),
], y=305, spacing=100)
pair(611, ("385 backend tests passed", "Production build, TypeScript and lint passed. Four concurrent browser sessions completed without a server error."),
     ("Real AI verified", "Next.js and FastAPI connect the two roles. GLM-5.3 Flash generated a brief and plan in a 65.67-second local intake with no fallback."), height=108)
link("Try it: Use demo account on Freelancer Login", OWNER_LOGIN, M, 756)
link("Switch roles: open Client Login in the same browser", CLIENT_LOGIN, M, 783)
finish()

section("Judge’s evidence map", "The rubric weights below are the official judging categories. Follow each page link to its strongest evidence.", "Rubric")
rubric = [
    ('25', 'Product completeness', 'Connected Northstar case, accepted decisions, budgets, delivery, and feature inventory.', [(13, 'Northstar workflow'), (26, 'Feature inventory')]),
    ('20', 'Three committed improvements', 'Each improvement shows the commitment, implementation, benefit, and verification.', [(5, 'Planner'), (7, 'Authentication'), (10, 'Collaboration')]),
    ('20', 'Reliability under normal use', 'Current tests, real-provider runs, hosted verification, isolation, and recovery.', [(32, 'Results'), (33, 'AI timings'), (35, 'Recovery tests')]),
    ('20', 'Usability and real-world fit', 'See the freelancer and client views, what changed, and who had access.', [(4, 'Problem'), (37, 'Role views'), (38, 'Observed impact')]),
    ('15', 'Documentation and roadmap', 'Five technical diagrams, trade-offs, roadmap, and direct instructions for judges.', [(27, 'Architecture'), (39, 'Roadmap'), (40, 'Fixes'), (41, 'Privacy'), (42, 'Team'), (43, 'Try it')]),
]
for i, (points, title, note, links) in enumerate(rubric):
    y = 190 + i * 104
    rectangle(M, y, 62, 82, DEEP, 7)
    plain(points, M + 15, y + 24, 45, size=22, color=white, bold=True)
    plain(title, M + 81, y + 1, 380, size=15, bold=True)
    plain(note, M + 81, y + 29, 502, size=11, color=MID)
    destinations = "    ·    ".join(
        f'<link href="#p{target}" color="#5356D7"><u>{escape(caption)}</u></link>'
        for target, caption in links
    )
    text(destinations, M + 81, y + 56, 504, size=10)
    line(M + 81, y + 84, M + CW, y + 84)
inset(735, "EVIDENCE LABELS", "Hosted replay, current local automation, and historical real-provider tests are reported separately. The map links directly to the proof for each judging category.")
finish()

section("Where freelance projects lose clarity",
        "A client request often arrives before there is an agreed list of deliverables, a budget ceiling or a definition of what the client will supply.",
        "Usability and real-world fit")
table([
    ("Intake", "A freelancer reconstructs scope from messages and memory.", "Confirmed, missing, unclear and excluded decisions trace back to the original request."),
    ("Clarification", "The same questions recur across email, chat and calls.", "Shared questions keep the answer, its author and decision history together."),
    ("Estimate", "A quote and scope drift apart when new requests appear.", "Integer-money estimates, a separate client cap and approval-gated scope changes."),
    ("Sign-off", "A PDF can circulate after a decision changes.", "Clients review and approve a specific, immutable brief revision."),
    ("Delivery", "Tasks get recreated manually from scattered decisions.", "Accepted decisions refresh the plan. Access controls distinguish delivery detail from overall progress."),
], 185, [103, 247, 266], 94, ["Phase", "Conventional handoff", "BriefReady workflow"])
inset(730, "WHO BENEFITS", "Northstar shows an INR 12,000 shortfall before approval. Clients can check the exact brief and freelancers can adjust the work without erasing the original estimate.")
finish()

section("AI-Powered Project Planner and Progress Tracker",
        "Improvement 1 · Connect the original planner commitment to tasks, progress and evidence-driven updates.",
        "Three committed improvements")
table([
    ("Original commitment", "Generate an actionable AI roadmap and expose delivery progress."),
    ("Implemented", "Accepted scope generates phases, tasks, subtasks, dependencies, checklists and acceptance criteria. Owners can edit and reorder work."),
    ("User benefit", "One plan follows the agreed scope. Manual edits and completed tasks survive an evidence refresh. Clients can see the authorized progress detail."),
    ("Verification", "Hosted Northstar generated a plan, refreshed after accepted evidence and advanced from 0% to 15% after one task completion."),
], 187, [177, 439], 64, ["Promise to evidence", "Delivered behavior"])
picture("live/04-updated-plan.png", O, "Hosted Northstar implementation plan after accepted clarification evidence.", y=514, height=267)
finish()

section("The plan changes as the work changes",
        "Progress is calculated from the plan’s task state. It can be shared as an overall view or with permitted phase and task detail.",
        "Improvement 1")
picture("guide/owner-edit-task.png", O, "Task editor from a separate synthetic project, showing task details, acceptance criteria and checklist.", y=180, height=273, crop=(.225,.075,.833,.55))
picture("live/07-client-progress.png", K, "The hosted client saw progress advance to 15% after one owner task changed.", y=514, height=232)
plain("Plan History supports review of an older version. Restoring changed content creates a new revision in the current checkout.",
      M, 800, size=11, color=MID)
finish()

section("Secure User Authentication and Persistent Cloud Workspace",
        "Improvement 2 · Role-specific accounts replaced the proposed guest workspace and established durable ownership.",
        "Three committed improvements")
table([
    ("Original commitment", "Secure sign-in and persistent access to each user’s work."),
    ("Implemented", "Dedicated signup/login, protected role routes, account settings, revocable sessions, and account-owned project or client-connection records."),
    ("User benefit", "A freelancer can return to the same projects after signing out; a client can return to the same connections."),
    ("Verification", "Fresh browser checks verified login, logout, refresh and access isolation. An earlier hosted fixture retained ownership across a redeploy."),
], 185, [170, 446], 65, ["Promise to evidence", "Delivered behavior"])
picture("now/freelancer-login.png", O, "Dedicated login with the synthetic judging copy available through Use demo account.", y=511, height=266)
finish()

section("What persists, and what was verified",
        "Railway stores the SQLite database on a mounted disk. Project data follows the account while its session remains valid or can be renewed.",
        "Improvement 2")
trail([
    ("Account and session", "Signup validates uniqueness for the role. Login uses hashed passwords and an HTTP-only session cookie. The API checks role and session. Password changes invalidate other sessions."),
    ("Database and schema", "SQLAlchemy writes account, project, permission and history records. Alembic applies additive migrations. SQLite runs with foreign keys and WAL."),
    ("Refresh and re-login", "Hosted demo checks exercised follow-up reads after browser refresh and logout/login. Demo copies expire after two hours. Normal account projects have separate persistent storage."),
    ("Restart evidence", "Deployment documentation records a pre-release fixture surviving a Railway redeploy under its owner. A separate session received HTTP 404. The enhanced review ran without a new restart."),
], spacing=124)
inset(727, "DEPLOYMENT", "FastAPI reads /data/briefready.db on the Railway volume. Disaster recovery and production backup restoration remain untested.")
finish()

section("One account, projects and settings",
        "Freelancers return to a dashboard of their owned projects. Clients return to saved connections. User identity, project settings and personal connection labels are managed separately.",
        "Improvement 2 · Workspace management")
picture("local/04-dashboard.png", O, "Dashboard shows owned projects, with project status and progress.", y=183,
        height=237, crop=(.03,.08,.98,.90))
picture("guide/owner-account-settings.png", O, "Account settings support a display name, password change and sign-out.",
        y=479, height=232, crop=(.20,.08,.93,.93))
plain("Project settings cover project and client names, status, currency and deletion confirmation. Client connection settings cover that client’s own labels and disconnection.",
      M, 774, size=11, leading=17, color=MID)
finish()

section("AI-Assisted Client Collaboration Portal",
        "Improvement 3 · Shared project decisions with individual membership permissions and attributable changes.",
        "Three committed improvements")
table([
    ("Original commitment", "Let clients collaborate asynchronously and contribute to a shared, AI-assisted project brief."),
    ("Implemented", "Separate member credentials, shared questions, suggestions, independently submitted answers, exact-revision approvals, progress, chat, activity and author-owned reversal."),
    ("User benefit", "Clients can act within their remit. Owners can review the evidence and see which person made each change."),
    ("Verification", "Independent hosted owner, lead client and restricted reviewer sessions exercised answers, approvals, progress, permissions, chat and undo."),
], 187, [172, 444], 65, ["Promise to evidence", "Delivered behavior"])
picture("local/12-member-permissions.png", O, "Each member has permissions configured from the freelancer workspace.", y=513, height=250, crop=(.08,.06,.98,.95))
plain("Round 3 replaced proposed shareable-link access with sign-in plus individually issued project credentials.",
      M, 804, size=11, color=MID)
finish()

section("Three participants, one shared project",
        "Project access requires an individually authorized membership. The reviewer in the live test could see the brief and overall progress.",
        "Improvement 3")
pair(181, ("Lead client", "Could answer questions, download and approve the brief, access task detail, chat and undo their own eligible amendment."),
     ("Restricted reviewer", "Could see brief and overall progress. Question access, task detail and estimates were withheld. Attempted approval returned HTTP 403."), 110)
picture("live/01-client-ai-suggestions.png", K,
        "An AI draft populated the answer field while the hosted question remained open.", y=326, height=343, crop=(.02,.13,.98,.98))
inset(733, "SELECT, EDIT, SUBMIT", "Suggestions use authorized project context. Selecting a draft fills an editable field. A separate submission records the named client’s decision.")
finish()

section("Connect a client and manage access",
        "The freelancer creates a project group and issues a membership. A client signs into their own account, adds the project, verifies the issued credentials and chooses recognizable connection labels.",
        "Improvement 3 · Access setup")
picture("guide/owner-add-member.png", O, "The freelancer assigns permission for each client’s work.", y=181,
        height=230, crop=(.22,.11,.74,.92))
picture("guide/client-connect.png", K, "Add Project verifies the token and password before the client connects.", y=468,
        height=225, crop=(.14,.12,.88,.87))
inset(750, "MEMBERSHIP LIFECYCLE", "Owners manage credentials and permissions and can suspend or remove access. The trial used two independently connected clients with different access.")
finish()

section("Northstar Bookshop | from request to scope",
        "The hosted walkthrough used a synthetic bookshop project with three independent accounts. It began with an ordinary paragraph.",
        "Product completeness · Northstar case")
inset(181, "ORIGINAL REQUEST", case_request)
trail([
    ("Intake validates the project request", "The orchestrator checks whether this is an actionable project. A valid request becomes a source snapshot for extraction."),
    ("Extract and classify the evidence", "Catalogue and title search are allowed; the shop supplies photos and titles. Online payments are explicitly excluded. Budget remains missing."),
    ("Ask what could change delivery", "The owner sees evidence-linked, prioritized questions. Explicit exclusions remain out of the estimate. Client-facing suggestions are drafts."),
], y=306, spacing=119)
inset(732, "HOSTED MEASUREMENT", "49 seconds from initial submission to a settled brief, estimate and AI implementation plan in this one hosted walkthrough. No latency guarantee is inferred.")
finish()

section("Request intake and editable findings",
        "Source snapshots preserve earlier requests. Selecting an older request loads the text for review. Reanalysis and manual decisions remain available in the freelancer workspace.",
        "Product completeness · Northstar case")
picture("local/05-project-creation.png", O, "Project setup records the name and currency before the request is entered in the next step.",
        y=182, height=231, crop=(.39,.32,.78,.80))
picture("local/06-requirements.png", O, "Review the source and classified findings, including a confirmed catalogue and an explicit payment exclusion.",
        y=472, height=245, crop=(.10,.10,.97,.96))
plain("Add, edit, prioritize or dismiss clarification questions from the requirement review. Eligible clients see the questions shared with their membership.",
      M, 785, size=11, leading=17, color=MID)
finish()

section("A client answer moves through the workspace",
        "While answering the project’s budget question, a client supplied a cap. Vercel hosting was already confirmed in a separate clarification.",
        "Product completeness · Northstar case")
picture("live/02-client-budget-answer.png", K, "Hosted clarification showing the client input for the INR 10,000 maximum.", y=182, height=265, crop=(.08,.10,.99,.99))
table([
    ("Before", "Budget still open. Estimate INR 22,000. Online payments excluded."),
    ("Accepted", "The authenticated client submits a definitive INR 10,000 cap. The answer and source remain attributable."),
    ("After", "Brief and planner refresh from accepted evidence. Estimate remains INR 22,000; the owner sees an INR 12,000 gap."),
], 495, [129, 487], 55, ["State", "What changes"])
inset(727, "FREELANCER REPLY INTAKE", "Clarifications also accepts a pasted client message for AI interpretation and review. Individual answers can be entered directly. Conflicts and added scope go through review.")
finish()

section("Clarification and answer history",
        "Pasted correspondence and direct answers enter through Clarifications. Historical answers retain their author and revision.",
        "Product completeness · Clarifications")
picture("guide/owner-paste-clarification.png", O, "Paste the client’s reply to extract answers, conflicts and scope proposals.",
        y=179, height=176, crop=(.19,.16,.98,.45))
picture("guide/owner-answer-history.png", O, "Reuse an earlier answer you supplied. The application records a new project change.",
        y=410, height=150, crop=(.19,.12,.98,.62))
picture("guide/client-answer-history.png", K, "The client reviews their own past answers and submits updates from Questions & responses.",
        y=613, height=149, crop=(.18,.105,.99,.39))
finish()

section("Review the source, conflicts and proposals",
        "Processing a reply can answer multiple questions and surface separate decisions. A cap conflict and a request for new paid work are reviewed individually.",
        "Product completeness · Decision review")
picture("guide/owner-response-history.png", O, "Response History shows the saved message and detected outcomes.",
        y=181, height=218, crop=(.16,.12,.98,.86))
picture("guide/owner-prior-budget-conflict.jpg", O, "Earlier verified interface showing a competing budget decision.",
        y=447, height=214, x=M, width=300)
picture("guide/owner-scope.png", O, "A downloadable catalogue is a separate scope proposal.",
        y=447, height=214, x=M+316, width=300)
inset(736, "EACH DECISION HAS ITS OWN EFFECT", "The owner can accept, reject or defer eligible changes. Until acceptance, pending scope stays unpriced and competing values stay outside the agreed brief.")
finish()

section("Budget gap | cap and estimate stay distinct",
        "The client’s spending limit and the cost of accepted work remained separate. The owner could see the shortfall without losing the confirmed requirement to exclude online payments.",
        "Product completeness · Northstar case")
picture("now/freelancer-budget.png", O,
        "Fresh hosted demo check. The owner’s view still showed the INR 10,000 cap and INR 22,000 estimate.",
        y=182, height=306, crop=(.13,.10,.98,.94))
pair(570, ("Accepted facts", "Book catalogue, title search, client-supplied photos and titles, Vercel hosting and INR 10,000 maximum."),
     ("Review required", "New paid scope or a conflicting cap becomes a review item. Northstar’s later INR 9,000 amendment stayed pending."), height=114)
inset(731, "SCOPE PATH", "A requested change is classified from its source. A pending proposal stays outside agreed scope and pricing until authorized.")
finish()

section("Edit, verify and export the brief",
        "The owner edits the working document and decides what to share. The AI brief helper answers a factual question using project evidence and leaves the saved document unchanged.",
        "Product completeness · Brief editing")
picture("guide/owner-brief-helper.png", O, "The owner asks whether online payments are included in the current catalogue scope.",
        y=183, height=270, crop=(.13,.10,.96,.95))
trail([
    ("Check a claim", "Ask about this brief can report support, contradiction, partial support or insufficient evidence. Review the cited findings."),
    ("Edit and save", "Use the rich-text editor or review generated wording as a draft. Save accepted edits explicitly. Sharing governs the clear handoff to authorized clients."),
    ("Copy or download", "Copy the working text or export a PDF. Clients can download the shared revision they can access."),
], y=525, spacing=98)
finish()

section("Publish, approve, track and reverse",
        "The updated working brief and implementation plan led to an exact-revision approval. Northstar’s later amendment did not rewrite that approval.",
        "Product completeness · Northstar case")
picture("live/05-client-brief-approved.png", K, "Lead client’s hosted approval of the shared revision. The downloaded document had two pages.", y=182,
        height=296, crop=(.10,.08,.99,.96))
trail([
    ("Sync the shared document", "The brief included the cap and Vercel hosting. The owner saw the client’s approval of the same revision."),
    ("Reflect delivery in the plan", "The plan refreshed after evidence changed. Later, completion of one task moved both client views from 0% to 15%."),
    ("Reverse the pending amendment", "The client used their own activity to undo the INR 9,000 proposal. The INR 10,000 cap and approved snapshot stayed intact."),
], y=544, spacing=94)
finish()

section("Brief and plan revision history",
        "Working content and shared approvals evolve separately. The freelancer can open older brief and plan revisions from the project workspace.",
        "Product completeness · Version history")
picture("guide/brief-history.png", O, "Review an older shared brief, then use it to populate the editor or download that revision’s PDF.",
        y=178, height=299, crop=(.192,.145,.845,.75))
picture("guide/plan-history.png", O, "Open the plan history. Restoring different content records a new revision in the workspace.",
        y=557, height=194, crop=(.19,.124,.98,.427))
finish()

section("An approval belongs to one shared revision",
        "Authorized clients can see their approval and request changes. The owner’s approvals view ties each recorded decision to the publication that was reviewed.",
        "Product completeness · Approvals")
picture("live/06-freelancer-approval.png", O, "The hosted walkthrough confirmed the lead client’s approval in the freelancer view.",
        y=180, height=241, crop=(.12,.10,.99,.94))
picture("guide/client-brief-history.png", K, "The client can expand a permitted older publication and download that version.",
        y=472, height=222, crop=(.18,.58,.988,.96))
inset(750, "REVISION GUARD", "A later publication has its own approval state. An old approval or a stale browser action cannot approve a newer document.")
finish()

section("Optimize a budget with a reviewable trade-off",
        "A separate Northstar demo scenario shows how to test a revised cap and preview optional work. The hosted INR 10,000 decision remains the case-study baseline.",
        "Product completeness · Estimates")
picture("guide/budget-optimiser.png", O, "The tighter Northstar cap makes essential work infeasible.", x=M,
        y=186, width=300, height=269, crop=(.11,.12,.96,.85))
picture("guide/owner-budget-recommendation.png", O, "In a disposable copy, an adjusted cap produces a feasible preview.", x=M + 316,
        y=186, width=300, height=269, crop=(.09,.11,.98,.84))
trail([
    ("Keep essential work in the calculation", "An essential total above the cap is infeasible and calls for scope or budget review."),
    ("Maximize total optional priority", "Choose each optional item at most once. Maximize sum of its priority scores subject to optional cost ≤ cap minus essential cost. Break ties by lower cost, fewer items and stable alphabetical order."),
    ("Check dependencies and review", "When dependencies are supplied, add affordable prerequisites or defer affected items after the dynamic program. The owner reviews the recommendation before applying it."),
], y=523, spacing=101)
finish()

section("Chat, group activity and personal reversal",
        "Discussion and project activity are separate surfaces. Project events retain actor and context, while chat is for messages and replies.",
        "Product completeness · Collaboration")
picture("guide/owner-group-thread.png", O,
        "Group Activity discussion attached to a brief approval. The owner can select comments for AI analysis.",
        y=181, height=225, crop=(.11,.08,.99,.95))
picture("guide/client-group-activity.png", K,
        "Group Activity shows visible project events. My Activity is where clients review their own reversible changes.",
        y=467, height=233, crop=(.10,.08,.99,.96))
inset(760, "OWNERSHIP RULE", "Each eligible action belongs to its author. A later approval or decision can block reversal. The system records the compensating change.")
finish()

section("Follow a discussion into a reviewable decision",
        "Group Chat supports replies, reactions and search. Group Activity has event filters and comment threads. An owner can send relevant discussion into AI review for potential scope proposals.",
        "Product completeness · Group workflow")
picture("guide/client-chat-reply.png", K, "A client replies to a specific message in the group.",
        y=180, height=220, x=M, width=300, crop=(.10,.07,.98,.98))
picture("local/18-group-activity.png", O, "The freelancer filters decisions and project events in Group Activity.",
        y=180, height=220, x=M+316, width=300, crop=(.13,.11,.99,.96))
picture("local/23-client-reversal.png", K, "The client’s own eligible changes are available for a separate reversal preview.",
        y=467, height=225, crop=(.09,.08,.99,.96))
inset(742, "DISCUSSION AND AUTHORITY", "An analyzed conversation can produce pending scope proposals. Comments, unread state and activity respect permissions. Audit history retains what actually changed and who changed it.")
finish()

section("The complete feature inventory",
        "Core features are grouped by user job. The preceding Northstar walkthrough shows how the parts connect.",
        "Product completeness")
table([
    ("Requirements intelligence", "Input validation, source snapshots, confirmed/unclear/missing/excluded requirements, exact quotes, deliverables and evidence-backed suggestions."),
    ("Clarifications and scope", "Prioritized shared questions, suggested answers, reply paste and per-question answers, author attribution, conflict and scope review, acceptance gates."),
    ("Budget and optimization", "Editable feature estimates and essential/optional classification, client cap, gap, prioritized knapsack scope recommendation."),
    ("Brief generation and editing", "Evidence-driven synthesis, editable rich text, AI brief helper, saved and shared brief, review requests and exact-revision approvals."),
    ("Planning and progress", "Automatic phases, tasks, subtasks and checklists, criteria, dependencies, manual editing/reordering, client-visible progress."),
    ("Authentication and storage", "Separate role login/signup, persisted accounts, sessions, project dashboard, account-owned client connections."),
    ("Client collaboration", "Project groups, individually issued credentials, granular permissions, multiple clients, chat/replies, group and personal activity, read state."),
    ("History and reversal", "Brief revision sharing and removal, plan history and restore, answer attribution, audit history and reversal by the author."),
    ("Export and account", "Editable brief copy and downloadable PDF, manage project settings, name, password, session and logout."),
], 181, [173, 443], 65, ["Area", "Implemented capabilities"])
finish()

section("Overall system architecture",
        "Role-specific browser workspaces share one same-origin API surface. The API enforces access, changes persistent state and projects each role’s view.",
        "Documentation · Technical diagram 1 of 5")
diagram("01-overall-system", "Overall system architecture", [
    [("Freelancer browser", "Account-owned projects, clarifications, prices, brief and planner."),
     ("Client browser", "Connected projects, shared brief, permitted questions and progress.")],
    [("Vercel / Next.js", "App Router with React and TypeScript. /api proxy forwards to Railway."),
     ("Railway / FastAPI", "Pydantic contracts, role and permission checks, work orchestration.")],
    [("SQLite volume", "SQLAlchemy with WAL and foreign keys. Alembic schema migrations."),
     ("Adaption inference", "Server-only model access. Recoverable failure uses retry or supported fallback.")],
])
inset(625, "HOSTED TOPOLOGY", "The documented Railway bootstrapping process fetches a checksum-pinned source ZIP and starts one Uvicorn worker. API jobs and stored snapshots live on the mounted SQLite volume.")
plain("Code references · frontend/next.config.mjs · backend/app/main.py · backend/app/db.py · docs/DEPLOYMENT.md",
      M, 770, size=10, color=MUTED)
finish()

section("Agentic AI orchestration pipeline",
        "Specialized stages share a provider interface and a project context. Model output is parsed, checked and either accepted, retried, withheld or handled by a supported fallback.",
        "Documentation · Technical diagram 2 of 5")
diagram("02-agentic-pipeline", "Agentic AI orchestration pipeline", [
    [("Context and routing", "Original request, accepted facts, replies, authorized history and current target IDs."),
     ("Persist job state", "Background work records progress, failure and model-stage receipts.")],
    [("Semantic stages", "Intake, extraction, clarification, reply/revision review, brief, planning and suggestions."),
     ("Structured provider output", "Adaption GLM-5.3 Flash is the code default and recorded evaluation model. Gemini is optional.")],
    [("Validate and recheck", "Schema, source quotation, policy, authorization and revision checks, with focused review where needed."),
     ("Commit or recover", "Accept safe results. Reject stale work, preserve saved state and expose retry. Supported fallbacks are labelled.")],
])
inset(625, "CONCURRENCY AND RECOVERY", "Jobs are persisted but run inside the API service. Interrupted jobs are marked recoverable; active job and revision guards reduce duplicate or stale work. Provider fallback is recorded separately.")
plain("Code references · backend/app/agents/ · services/jobs.py · services/semantic_writes.py · services/suggestions.py",
      M, 770, size=10, color=MUTED)
finish()

section("Project evidence and downstream update pipeline",
        "A validated answer feeds several dependent surfaces. The newest accepted project facts invalidate stale suggestions and derived work.",
        "Documentation · Technical diagram 3 of 5")
diagram("03-evidence-pipeline", "Project evidence and downstream updates", [
    [("Capture source", "Snapshot the request or attach a reply to stable requirement and question IDs."),
     ("Recognize intent", "Assess confirmations, exclusions, deferrals, conditions, replacements and conflicts from full context.")],
    [("Check citations and target", "Match evidence to source and current revision. Validate access and appropriate transition."),
     ("Persist the decision", "Compatible decisions append evidence. Conflicting values and scope proposals wait for review.")],
    [("Recalculate price view", "Deterministic integer amounts and current eligible scope."),
     ("Refresh derived work", "Brief, plan and checklist follow accepted facts. Manual work stays protected."),
     ("Notify permitted roles", "Live events trigger authorized views. Stale suggestion generations are invalidated.")],
])
inset(625, "KEEP FACTS AND ASSUMPTIONS SEPARATE", "AI drafts cite supporting evidence. Technical recommendations and additional scope carry separate labels. Only validated or approved decisions can affect the current project.")
plain("Code references · services/evidence.py · workspace.py · jobs.py · suggestion_context.py · live_brief.py",
      M, 770, size=10, color=MUTED)
finish()

section("Multi-client authentication and permissions",
        "An account session establishes identity. A separate project membership controls access to each connected project and to actions inside it.",
        "Documentation · Technical diagram 4 of 5")
diagram("04-multi-client-permissions", "Multi-client authentication and permissions", [
    [("Freelancer identity", "Role-specific session plus ownership of the project."),
     ("Client identities", "Separate authenticated accounts. Each client connects with an issued token and password.")],
    [("Owner authorization", "Owner opens a group, creates memberships and assigns permitted operations."),
     ("Member authorization", "Resolve connection and active membership on the server. Enforce action and section policies.")],
    [("Owner projection", "Full scope, edit controls, internal estimates, membership and approval details."),
     ("Lead client projection", "Permitted questions, shared brief, progress, chat or approval."),
     ("Restricted projection", "For Northstar: shared brief and overall progress. Private estimates withheld.")],
])
inset(625, "AI USES THE SAME AUTHORIZATION", "Client suggestion context is permission-projected before inference and checked again when saving. Live events trigger a scoped fetch. Private estimates and the owner’s unpublished draft remain private.")
plain("Code references · routers/accounts.py and membership.py · services/collaboration.py · services/suggestion_context.py",
      M, 770, size=10, color=MUTED)
finish()

section("Revision management, approval and reversal",
        "A working draft can change while the published approval stays associated with the exact snapshot accepted by the client.",
        "Documentation · Technical diagram 5 of 5")
diagram("05-approval-and-reversal", "Revision management, approval and reversal", [
    [("Mutable working state", "Edit the brief, answer a question, change approved scope or update the implementation plan."),
     ("Revision and evidence", "Saved revisions and entity deltas preserve authorship, origin and earlier content.")],
    [("Share and approve", "Build a shared snapshot; enforce approval permission and exact current revision."),
     ("Preview history or reversal", "Show affected records and detect dependencies, later edits or approval conflicts.")],
    [("Preserve prior approvals", "Stale approval cannot approve new content. An earlier brief can seed a draft."),
     ("Compensating change", "Apply eligible reversal under author, current-revision and conflict checks. Keep the history.")],
])
inset(625, "DIFFERENT HISTORY ACTIONS", "Using an earlier brief loads editable content for a new save. Changed planner restoration creates a new plan revision. Answer history retains authorship; an eligible reversal is a separate audited operation.")
plain("Code references · services/live_brief.py · publication.py · version_control.py · reversals.py · routers/planner.py",
      M, 770, size=10, color=MUTED)
finish()

section("Verification dashboard",
        "These results describe separate checks with different evidence sources. The deployment checks identify the application revision. Earlier results are labelled separately.",
        "Reliability · Current checks")
pair(181, ("385 backend tests passed", "59.02 seconds against isolated SQLite. Two dependency deprecation warnings."),
     ("Frontend checks passed", "Next.js 15.5.29 production build, all 16 static pages, standalone types and lint. No ESLint warnings."), 110)
table([
    ("Hosted revision", "Vercel metadata, proxied health and direct Railway health agreed on f3b6fee."),
    ("Fresh hosted Chrome", "Both roles, 401 and 403 checks, re-login, 15% progress. A navigation timeout preceded a successful retry. The client PDF contained the cap and hosting, with no private estimate."),
    ("Earlier hosted walkthrough", "Three isolated synthetic accounts. Real intake, permissions, approvals, progress, chat, undo and exported PDF."),
    ("Fresh local real AI", "Required-provider Northstar intake, brief and plan settled in 65.67 s. GLM-5.3 Flash receipts recorded zero stage fallbacks. Persisted prices excluded payments."),
    ("Real-provider benchmark", "Six successful suggestion endpoints and three additional state cases on an earlier revision. The next page lists timings."),
], 322, [175, 441], 70, ["Evidence", "Scope and observed result"])
inset(735, "METHOD", "The regression suite mixes simulated provider responses and AI-disabled paths. Cached responses and fallback paths are excluded from the real-provider pass counts.")
finish()

section("Measured real-provider suggestion latency",
        "Nine real Adaption GLM-5.3 Flash checks from the earlier suggestion evaluation used synthetic records and isolated databases.",
        "Reliability · Measured performance")
times = [
    ("Clothing catalogue · answers", 15.56),
    ("Clothing catalogue · scope", 53.04),
    ("School admissions · answers", 20.10),
    ("School admissions · uploads", 55.28),
    ("Conference · answers", 13.70),
    ("Conference · dates and scope", 26.42),
    ("Veterinary · conflicting caps", 20.40),
    ("Veterinary · accepted scope", 39.00),
    ("Veterinary · actual reversal", 136.16),
]
x, y, plot_width = 291, 219, 307
for tick in [0, 35, 70, 105, 140]:
    tx = x + plot_width * tick / 140
    plain(str(tick), tx - 6, 193, 30, size=9, color=MUTED)
    line(tx, 216, tx, 618)
plain("seconds", 618, 193, 50, size=9, color=MUTED)
for index, (name, seconds) in enumerate(times):
    yy = y + index * 45
    plain(name, M, yy + 6, 230, size=11, color=MID)
    ww = plot_width * seconds / 140
    rectangle(x, yy + 3, ww, 20, BRAND if index < 6 else SEA, 3)
    plain(f"{seconds:.2f}", x + ww + 7, yy + 7, 56, size=10, bold=True)
pair(646, ("Six endpoint checks", "Six passes. Median 23.26 seconds across the six endpoint times."),
     ("Three state checks", "Three passes for conflict, approved scope and historical reversal. Reversal took 136.16 seconds."), 103)
plain("Full intake took 49 seconds in the earlier hosted trial and 65.67 seconds in the latest local trial. The chart measures individual suggestion requests.",
      M, 783, size=11, color=MID)
finish()

section("Test matrix | safety and consistency",
        "Representative results across automated and hosted checks. Coverage includes invalid inputs, empty states, duplicates and concurrent edits.",
        "Reliability · Regression and isolation")
matrix([
    ("Wrong role / invalid auth", "Owner list protected; invalid login and duplicate signup rejected.", "Client-to-owner API 403; signed-out 401. Local browser covered incorrect credentials and duplicate signup.", "Pass", "Hosted + local browser"),
    ("Blank or unsupported input", "Avoid creating confirmed scope from empty or ungrounded output.", "Tests cover blank requests, wrong evidence IDs, exclusions, deferrals and explicitly separate sites.", "Pass", "Local suite"),
    ("Concurrent and duplicate writes", "Apply once; old state cannot overwrite current data.", "Tests cover retry deduplication, current-revision checks, client writes, stale plans and membership revocation.", "Pass", "Local suite"),
    ("Stale approval", "Only the intended brief version can be approved.", "Local tests reject stale approvals and retain earlier approved snapshots.", "Pass", "Local suite"),
    ("Independent clients", "Reviewer sees authorized sections; client connections remain private.", "Reviewer could read brief/progress. Unauthorized approval 403 and cross-connection read 404.", "Pass", "Hosted replay"),
    ("Persistence", "Project remains available under its owner.", "Re-login and refresh worked. Earlier pre-deploy fixture survived a redeploy; stranger received 404.", "Pass", "Hosted replay + recheck"),
], rowheight=91)
finish()

section("Test matrix | workflow and recovery",
        "The hosted run verified the effect of a confirmed answer, one retry on an existing operation, and a real download from the client view.",
        "Reliability · End-to-end verification")
matrix([
    ("Brief and prices", "Accepted cap updates the brief; estimate stays independent.", "INR 10,000 and Vercel appeared. Estimate stayed INR 22,000. Payments remained excluded and unpriced.", "Pass", "Hosted + AI"),
    ("Plan and progress", "Accepted evidence refreshes plan; task completion updates progress.", "Northstar plan refreshed and both client views moved from 0% to 15%.", "Pass", "Hosted + AI"),
    ("Author reversal", "Only the author can undo an eligible client amendment.", "Lead client reversed pending INR 9,000 proposal. Owner denied. Approved brief and INR 10,000 stayed.", "Pass", "Hosted replay"),
    ("PDF and approval", "Client download is readable; both roles see approval.", "Two-page PDF extracted Northstar, cap and Vercel. Approval appeared in both roles.", "Pass", "Hosted replay"),
    ("Provider failure", "Saved answer survives refresh failure. Retry safely.", "First hosted refresh failed; retry of the stored job succeeded. Automated tests cover failures and fallback.", "Recovered", "Hosted + local suite"),
    ("Long-lived live stream", "Reconnect after sustained connection loss.", "One stream reached the Vercel timeout. Short chat update passed; long-session reconnect remains open.", "Partial", "Hosted replay"),
], rowheight=91)
finish()

section("Round 2 to Round 3",
        "Round 3 built on the earlier brief and estimate. It made projects account-owned, added a delivery plan and gave clients their own authenticated workspace.",
        "Documentation · Before and after")
table([
    ("Ownership", "Anonymous projects persisted under a browser session.", "Separate freelancer and client accounts; saved projects and connections.", "Durable ownership and cross-session access."),
    ("Collaboration", "Freelancer pasted messages; shareable-link access was proposed.", "Client memberships, granular roles, independent answers, activity and chat.", "Revocable access and accountable decisions."),
    ("Delivery plan", "Scope and deliverables checklist.", "An editable, revisioned implementation plan with automatic updates and progress.", "Carry agreed scope into delivery."),
    ("Brief and sign-off", "Draft brief, brief editing and export.", "Shared revisions, client approvals and history with protected snapshots.", "Identify exactly what was agreed."),
    ("Budget", "Feature estimates and deterministic optimizer.", "Accepted cap and scope review tied to the brief and planner; optimizer retained.", "Keep changes visible before editing paid scope."),
    ("Provider", "Earlier work used different providers/configurations.", "Adaption is the source default and was used in the recorded GLM evaluation; Gemini remains optional.", "Use one orchestrator with verifiable stage receipts."),
], 187, [93, 156, 203, 164], 91, ["Area", "Round 2", "Round 3", "Why it changed"])
plain("Sources · docs/ROUND2_REPORT.md · SUBMISSION_ANSWERS.md · live verification record.",
      M, 793, size=10, color=MUTED)
finish()

section("Same decisions, different workspace controls",
        "The owner sees the commercial gap. The client sees the shared scope, cap and hosting from the same project, with actions limited by permissions.",
        "Usability and real-world fit · Product views")
w2 = (CW - 16) / 2
picture("now/freelancer-budget.png", O, "Owner budget, including the estimate and cap.", x=M, y=189, width=w2, height=266, crop=(.14,.11,.89,.68))
picture("now/client-brief.png", K, "Shared brief showing agreed project facts.", x=M + w2 + 16, y=189, width=w2, height=266, crop=(.14,.12,.92,.87))
trail([
    ("Review a decision where it affects the work", "Evidence links, a separate estimate and the planner make it easier to trace what changed after a client answer."),
    ("Give reviewers the access they need", "A lead can contribute or approve. A limited reviewer can follow the brief and progress without seeing internal costs."),
    ("Keep the human decision explicit", "AI interprets messages and drafts suggestions. The budget optimizer calculates trade-offs. Authorized users accept paid scope and approve revisions."),
], y=531, spacing=96)
finish()

section("What the walkthrough demonstrated",
        "Northstar shows the effect of the product on a single synthetic project. These are observed changes in the project record and the participating users’ views.",
        "Usability and impact")
pair(180, ("One answer changed several views", "The INR 10,000 cap reached the brief and owner’s budget. INR 22,000 remained the estimate, making the INR 12,000 gap visible."),
     ("A completed task reached both clients", "Lead and restricted clients saw progress move from 0% to 15%. The reviewer still lacked detailed task and price access."), 124)
pair(322, ("Approval survived an amendment", "The lead client reversed a pending INR 9,000 proposal. The confirmed cap and approved revision remained available."),
     ("A saved answer survived a refresh failure", "Retry completed the brief update from the recorded evidence. The attributed answer stayed saved throughout the retry."), 124)
trail([
    ("For freelancers", "Quote from approved, evidenced scope; preserve manual estimates; and reuse the agreed scope in the delivery plan."),
    ("For clients", "See what has been accepted, answer the decisions that remain, and review the same approved revision after logging in again."),
], y=493, spacing=100)
inset(722, "EVIDENCE BOUNDARY", "This establishes what the workflow did for the three test participants. Measurement of time saved, customer satisfaction or broader adoption remains future evaluation.")
finish()

section("Limitations and roadmap",
        "Provider quality and response times vary. SQLite and the current single-worker deployment suit the verified workflows. Scale, failover and sustained live connections need further validation.",
        "Documentation and roadmap")
pair(181, ("Operational limits", "An earlier refresh recovered on retry. Long-session reconnect, production load and backup restoration remain unverified."),
     ("Evaluation limits", "Synthetic cases establish workflow behavior. Physical-device coverage, accessibility studies and broad semantic accuracy remain open."), 117)
trail([
    ("Near term", "Verify long-lived reconnects and backups, reduce AI latency through targeted review, improve first-project onboarding, and test on more devices and assistive technology."),
    ("Medium term", "Add developer and project-management integrations, reusable templates, document imports, dependency visualization, acceptance-test traceability and project analytics."),
    ("Long term", "Support organizations, richer collaboration, enterprise account controls, saved scope/budget scenarios and multi-worker infrastructure with managed storage."),
], y=335, spacing=124)
inset(737, "PRODUCT BOUNDARIES", "Estimates are editable planning figures. Provider timeout or unsupported evidence can delay or withhold suggestions. Email verification and account recovery are future work.")
finish()

section("What changed after testing",
        "The final fixes address three points where a reviewer could lose trust in a decision. Each was checked separately from the earlier hosted walkthrough.",
        "Reliability · Release f3b6fee")
trail([
    ("Concurrent users could interrupt one another",
     "Four browser sessions exposed server errors while connection diagnostics were reading a changing list. The tracker now takes a locked snapshot only in debug mode. A ten-thread test exercised twenty queries and released every connection."),
    ("An answer suggested an unsupported guarantee",
     "A trial draft implied the budget would cover an option. Generation and review now check affordability claims against authorized evidence. The revised test offered exact or partial title matching without making a cost promise."),
    ("A delayed response could replace a newer result",
     "The workspace rejects older reads and offers a retry after a failed load. A simulated failure and delayed result left the current INR 10,000 cap intact. A simulated connection interruption preserved the typed answer."),
], y=188, spacing=136)
pair(604, ("Reviewed suggestions", "The public client demo showed two choices in 7.65 seconds. Selecting and editing one sent no answer. The local batch test loaded one question first, then three."),
     ("Provider comparison", "One revised GLM-5.3 Flash run took 13.71 s. A prior DeepSeek trial took 25.50 s. GLM-5.2 returned HTTP 503. These are individual observations."), 117)
inset(737, "REPRODUCE THE CHECKS", "The repository testing report separates controlled faults, live browser sessions and real model calls. A successful web response alone does not establish AI use.")
finish()

section("Privacy, security and accessible use",
        "A client should be able to understand a decision, see who made it and correct a mistake without gaining access to private project information.",
        "Responsible design")
trail([
    ("Keep project access separate from sign-in",
     "Accounts use salted password hashes and HTTP-only session cookies. A client needs an active project membership and permission for the requested action. The server checks those permissions again when an update is saved."),
    ("Limit what leaves the workspace",
     "AI requests send relevant project evidence to an external provider. Client-facing suggestions use the information that member can access. Use synthetic examples for evaluation and keep secrets and sensitive records out of prompts and exports."),
    ("Give people control over decisions",
     "The client can edit or ignore a draft. The server checks evidence and calculates prices. Scope proposals need a decision before they change the estimate. Publishing a revision keeps prior approvals tied to their original text."),
    ("Make the next action understandable",
     "Labelled fields, visible keyboard focus, text status cues and reduced-motion styles support navigation. A browser check at 390 pixels kept the editable answer in view without horizontal overflow."),
], y=189, spacing=131)
inset(736, "WHAT STILL NEEDS VALIDATION", "The browser check covers one narrow layout. Test the full journey with keyboard and screen-reader users, audit contrast and zoom, and verify backup restoration before wider adoption.")
finish()

section("Team Nexus | participant and contribution",
        "TryHackingMe Hackathon   /   We Code Coders   /   Round 3 final submission",
        "Submission record · 19 December 2026")
pair(177, ("Kavuri Karthik", "Team leader and sole participant at IIITDM Kancheepuram"),
     ("BriefReady", "One entry for Team Nexus. The product continues the Round 2 project and the three commitments listed on pages 5, 7 and 10."), 109)
trail([
    ("Participant contribution",
     "Karthik defined the problem, supplied the event materials, UI references and provider access, and directed the workflow. He tested interactions, reported failures and set the acceptance criteria for the final revisions."),
    ("Development assistance",
     "Antigravity assisted earlier development. Codex assisted implementation, debugging, regression testing, deployment and report preparation. ChatGPT assisted with product and documentation work. Karthik is responsible for final review and submission."),
    ("What the evidence establishes",
     "The repository retains the earlier product history. The release records identify the application version tested in this round. The walkthrough uses synthetic accounts and demonstrates behavior without claiming adoption or measured business savings."),
], y=320, spacing=126)
link("Application source at f3b6fee", REPO + "/tree/f3b6feee2c45cc6dfa5cae92eb7b00d67d302069", M, 727)
link("Contribution and dependency credits", REPO + "/blob/main/docs/ATTRIBUTION.md", M, 758)
link("Complete feature list and submission details", REPO + "/blob/main/SUBMISSION_ANSWERS.md", M, 789)
finish()

section("Judge quick-start",
        "Use the hosted Northstar demo to review the completed product quickly. For a fresh end-to-end exercise, use normal signup or the isolated local replay in the testing report.",
        "Documentation · Demo and conclusion")
trail([
    ("Freelancer Login → Use demo account", "Open Northstar Bookshop. Review the original request and excluded payments. Confirm the INR 10,000 budget, INR 22,000 estimate and 15% progress."),
    ("Client Login → Use demo account", "Sign out first and use the same browser. Open the shared brief and its approval. Try a suggested title-search answer, edit it and decide whether to submit."),
    ("Check collaboration and history", "Download the brief. Open Project Group and My Activity. Use the private demo copy to try a pending amendment and preview your own undo."),
], y=187, spacing=106)
inset(510, "WHAT THE THREE COMMITMENTS DELIVER", "BriefReady turns inconsistent conversations into shared, evidenced project decisions. The work persists with the right account, visible collaboration follows permissions, and an editable delivery plan keeps pace with accepted scope.")
for idx, (title, url) in enumerate([
    ("Live product", SITE), ("Freelancer login", OWNER_LOGIN), ("Client login", CLIENT_LOGIN),
    ("GitHub repository", REPO), ("README and setup", README_URL), ("Testing report and replay", TEST_URL),
]):
    link(title, url, M + (idx % 2) * 310, 657 + (idx // 2) * 39, 290)
plain("The demo creates a private editable copy for this browser. Opening the prepared snapshot needs no model call.",
      M, 793, size=11, color=MID)
finish()

c.save()
