#!/usr/bin/env python3
"""Render the editable Round 3 case study using the checked-in logo and real captures.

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
AUDIT = ROOT / "output" / "two-account-audit"
LIVE = OUT / "live-verification"
DEMO = OUT / "demo"
LOGO = ROOT / "frontend" / "public" / "briefready-logo.png"
SITE = "https://briefready-workspace.vercel.app/"
REPO = "https://github.com/karthik-kavuri/BriefReady"
W, H = 720, 900
M, CW = 52, 616
INK, MID, MUTED = map(HexColor, ("#202338", "#3B4059", "#525973"))
BRAND, DEEP, SOFT, PAPER, LINE = map(
    HexColor, ("#5356D7", "#252653", "#EAEAFE", "#F7F7FC", "#DCDFF0")
)
GREEN, MINT = map(HexColor, ("#26584C", "#DFF1EB"))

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
c = Canvas(str(OUT / "BriefReady_Round3_Final_Product.pdf"), pagesize=(W, H), pageCompression=1)
c.setTitle("BriefReady | Round 3 Final Product")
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


def shot(file, caption, y, height, x=M, width=CW, fallback=None):
    directory, separator, name = file.partition("/")
    source = {"live": LIVE, "demo": DEMO}.get(directory, CAPTURES)
    path = source / (name if separator else file)
    if not path.exists() and fallback:
        path = fallback
    if not path.exists():
        raise FileNotFoundError(path)
    rectangle(x, y, width, height, PAPER, 9, LINE)
    image(path, x + 5, y + 5, width - 10, height - 10)
    bottom = plain(caption, x + 3, y + height + 9, width - 5, size=10, leading=14, color=MUTED)
    return bottom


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


def fact_grid(rows, y, gap=12):
    width = (CW - gap) / 2
    for i, (title, value) in enumerate(rows):
        block(M + (i % 2) * (width + gap), y + (i // 2) * 95, width, title, value, height=84)


def prose_list(data, x, y, width, every=76):
    for title, detail in data:
        plain(title, x, y, width, size=13, bold=True)
        plain(detail, x, y + 24, width, size=11, leading=16, color=MID)
        y += every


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


# Cover
page += 1
rectangle(0, 0, W, H, DEEP)
rectangle(0, 0, W, 10, BRAND)
rectangle(M, 69, 142, 54, white, 11)
image(LOGO, M + 8, 77, 126, 38)
label("ROUND 3  /  FINAL PRODUCT SUBMISSION", M, 166, HexColor("#CACCFF"))
plain("BriefReady", M, 192, size=68, leading=77, bold=True, color=white)
plain("Turn a client request into an agreed brief\nand a plan you can deliver.".replace("\n", " "),
      M + 3, 286, 535, size=25, leading=34, color=white)
line(M, 397, W - M, 397, HexColor("#62649D"))
plain("TEAM NEXUS", M, 423, size=13, color=HexColor("#CACCFF"), bold=True)
plain("Kavuri Karthik", M, 446, 340, size=25, color=white, bold=True)
plain("Solo participant · TryHackingMe Hackathon · We Code Coders", M, 488, size=13, color=white)
plain("Institution listed in the project intake: IIITDM Kancheepuram (affiliation to verify).",
      M, 516, size=11, color=HexColor("#DFE0FF"))
rectangle(M, 584, CW, 180, HexColor("#35376A"), 13)
label("PROJECT LINKS", M + 20, 606, HexColor("#CACCFF"))
link("Live site  /  briefready-workspace.vercel.app", SITE, M + 20, 632, color=white)
link("Source code  /  github.com/karthik-kavuri/BriefReady", REPO, M + 20, 664, color=white)
plain("Round 3 is live. Vercel frontend 617228f · Railway API 7497ea8.",
      M + 20, 710, CW - 40, size=11, color=white)
plain("19 DECEMBER 2026", M, 832, size=10, color=HexColor("#CACCFF"), bold=True)
c.bookmarkPage("p1")
c.addOutlineEntry("Cover", "p1")
finish()

start("Product case study", "A brief that keeps up with the work",
      "For independent freelancers and small delivery teams, a client’s initial message often has to serve as a scope agreement, estimate and starting plan.")
prose_list([
    ("An ambiguous request creates repeat conversations.",
     "A deadline, content owner or integration can be implied in a message, then understood differently by each person. Missing decisions interrupt delivery."),
    ("Scope creep becomes expensive when prices are disconnected from decisions.",
     "A newly requested feature can be mistaken for agreed work. A budget mentioned beside an estimate can also be misread, leaving both sides with different expectations."),
    ("Handoffs get harder when the brief and delivery plan diverge.",
     "Teams need to see who agreed to a change, when it became effective, and what should be built or charged as a result."),
], M, 172, CW, 79)
fact_grid([
    ("Freelancer", "Starts the project, reviews evidence, owns budget and scope decisions, and tracks implementation."),
    ("Client", "Connects to a specific project to answer, review, approve or follow progress within assigned permissions."),
    ("One working record", "Requirements, estimates, the brief and the plan share the currently accepted evidence."),
    ("An auditable history", "Prior versions, approvals and eligible reversals preserve who changed what and when."),
], 419)
shot("01-landing.png", "Round 3 landing page with separate freelancer and client entry points.", 613, 198)
finish()

start("Product workflow", "From request to delivery",
      "Northstar Bookshop is a synthetic project used to walk through the current experience. Online payments were explicitly excluded from the initial catalogue scope.")
pairs = [
    ("1  Capture", "Freelancer creates the project and saves the original client request."),
    ("2  Assess", "Intake and extraction classify scope and bind claims to source text."),
    ("3  Clarify", "Prioritized questions reach authorized clients; suggested answers remain editable drafts."),
    ("4  Reconcile", "Accepted answers advance facts. Conflicts and new paid scope stay in review."),
    ("5  Update downstream", "Recalculate the estimate as scope warrants; refresh the working brief and implementation plan."),
    ("6  Deliver together", "Track tasks and progress, discuss updates, share briefs and approve a specific revision."),
]
for i, (title, value) in enumerate(pairs):
    x = M if i % 2 == 0 else M + 335
    y = 199 + (i // 2) * 111
    block(x, y, 281, title, value)
    if i % 2 == 0:
        arrow(x + 286, y + 41, x + 328, y + 41)
    elif i < 5:
        line(x + 137, y + 84, x + 137, y + 94, BRAND)
        line(x + 137, y + 94, M + 140, y + 94, BRAND)
        arrow(M + 140, y + 94, M + 140, y + 107)
line(M + 615, 464, M + 635, 464, BRAND)
line(M + 635, 464, M + 635, 300, BRAND)
line(M + 635, 300, M + 14, 300, BRAND)
arrow(M + 14, 300, M + 14, 307)
plain("New client evidence loops back through clarification and reconciliation.", M, 533, size=11, color=BRAND, bold=True)
shot("06-requirements.png", "The request is preserved alongside the workspace evidence and scope classifications.", 568, 245)
finish()

start("Committed improvement 1", "AI planner and progress tracking",
      "Round 2 commitment: generate an implementation roadmap and track delivery as project details become clear.")
shot("10-planner.png", "Generated phases and tasks, with progress updated after a freelancer completed an implementation task.", 176, 374)
fact_grid([
    ("Implemented", "Automatic generation from confirmed scope, with phases, tasks, subtasks, delivery criteria and editable status."),
    ("User benefit", "Convert an agreed scope into actionable work. The plan resyncs as accepted evidence changes."),
    ("Verified", "Real Adaption generated and refreshed the plan. A completed task moved client progress from 33% to 44%."),
    ("Remaining", "Timing and output quality depend on the provider. Manual progress depends on the delivery team keeping tasks current."),
], 586)
finish()

start("Committed improvement 2", "Secure, persistent workspaces",
      "Round 2 commitment: persistent cloud projects and account access. The implemented workflow replaced guest workspace entry with dedicated freelancer and client login.")
shot("04-dashboard.png", "Signed-in freelancer dashboard with the synthetic Northstar project.", 176, 350)
fact_grid([
    ("Implemented", "Role-specific signup and login, account-owned projects, session persistence, and name or password edits."),
    ("User benefit", "Projects and client connections follow the account across browser sessions and devices using the same server."),
    ("Verified", "Separate local browser sessions tested isolation, return visits and password-change invalidation."),
    ("Remaining", "Password recovery, email verification and restoration drills remain future work."),
], 560)
finish()

start("Committed improvement 3", "Client collaboration with controls",
      "Round 2 commitment: a shareable client portal. Clients now sign in and connect with a member-specific token and password, so access can be scoped and revoked.")
shot("11-members.png", "Member management in the local product. The fuller collaborator and brief/progress reviewer have separate identities.", 176, 350,
     fallback=ROOT / "output" / "round3-evidence" / "member-management-desktop.png")
fact_grid([
    ("Implemented", "Multiple memberships, per-member permissions, questions, suggestions, progress, chat and brief review."),
    ("User benefit", "Clients participate directly while the freelancer controls which sections and actions each member can use."),
    ("Verified", "Two Northstar clients connected. The restricted reviewer could not view questions or approve, and could not read another connection."),
    ("Remaining", "Clients need both their own account and the project credentials. Some semantic suggestions can be withheld or delayed."),
], 562)
finish()

start("Collaboration evidence", "Answers, briefs and approvals",
      "Client drafts use permission-filtered context. Selecting a suggestion fills the editable answer; the client submits it explicitly. Approvals are tied to a brief revision.")
shot("live/01-client-ai-suggestions.png", "On the live site, a client reviews a suggested answer and can edit it before submitting.", 176, 311,
     fallback=ROOT / "output" / "suggestion-verification" / "owner-suggestions-desktop.png")
shot("live/06-freelancer-approval.png", "The live freelancer workspace confirms approval of the exact shared brief revision.", 526, 271,
     fallback=AUDIT / "07-freelancer-client-approvals.png")
finish()

start("Product evidence", "An answer changes the right things",
      "The Northstar client approved a maximum of INR 10,000 while referencing a separate INR 22,000 estimate. The app kept the two amounts distinct.")
fact_grid([
    ("INR 10,000 · budget cap", "Saved from the client’s explicit approval limit and attributed to that client."),
    ("INR 22,000 · estimate", "Preserved existing feature amounts. The INR 12,000 gap remained visible."),
    ("Brief and plan", "Refreshed with the agreed evidence. The client could download and approve the updated document."),
    ("Later amendment", "A proposed lower cap remained pending and could be undone by the client without rewriting the prior approval."),
], 175)
shot("live/03-freelancer-budget.png", "Live Budget & Costs shows the approved cap, itemized estimate and budget gap.", 376, 392,
     fallback=AUDIT / "04-budget.png")
finish()

start("System architecture", "Shared system, separate permissions",
      "Both workspaces use the same project model, with separate account roles, current membership permissions and server-side read/write enforcement.")
nodes = [
    (M, 173, 280, "Freelancer browser", "Project owner surfaces and full authorized inputs."),
    (M + 336, 173, 280, "Client browser", "Authorized questions, reviews, plan progress and chat."),
    (M + 164, 270, 288, "Next.js + React", "Same-origin API proxy and live event route."),
    (M + 164, 364, 288, "FastAPI + Pydantic", "Account and member authorization; request validation."),
    (M, 464, 280, "Background jobs + agents", "Structured provider calls, retries and job status."),
    (M + 336, 464, 280, "SQLite + SQLAlchemy", "Alembic, relational evidence, approvals and revisions."),
    (M, 566, 280, "Adaption / Gemini", "Structured inference through provider transport."),
    (M + 336, 566, 280, "Evidence and state guards", "Validate quotes, permissions, status and revisions."),
]
for x, y, width, title, value in nodes:
    block(x, y, width, title, value, height=72, fill=MINT if title.startswith("SQLite") else SOFT)
for x in (M + 140, M + 476):
    line(x, 245, x, 254, BRAND)
    line(x, 254, M + 308, 254, BRAND)
arrow(M + 308, 254, M + 308, 269)
arrow(M + 308, 342, M + 308, 363)
for x in (M + 140, M + 476):
    line(M + 308, 438, M + 308, 448, BRAND)
    line(M + 308, 448, x, 448, BRAND)
    arrow(x, 448, x, 463)
arrow(M + 140, 536, M + 140, 565)
arrow(M + 285, 602, M + 330, 602)
arrow(M + 476, 565, M + 476, 540)
prose_list([
    ("Live synchronization", "Server-sent events prompt the UI to fetch a fresh authorized projection. A no-op read acknowledgement no longer emits another refresh."),
    ("Durable authority", "Cookie-backed account sessions, credentialed memberships, validated writes and immutable approved snapshots protect the shared workflow."),
], M, 675, CW, 75)
finish()

start("Agentic AI architecture", "How AI decisions become saved facts",
      "A shared orchestrator coordinates specialist stages. Requirements, brief and planner work use typed contracts and relevant project context.")
wide = [
    ("01  Context", "Original and current request, source quotes, active findings, replies and accepted changes. Agent inputs are permission-filtered when shown to a client."),
    ("02  Specialist stages", "Intake, requirement extraction and evidence review; clarification and reply interpretation; scope/conflict review; brief synthesis and project planning; collaboration suggestions and reversal impact."),
    ("03  Structured model output", "Adaption GLM-5.3 Flash was verified locally. Typed responses carry source quotes, stable item IDs, proposed actions and status. Quality reviews and focused retries handle invalid or incomplete drafts."),
    ("04  Server acceptance", "Check exact quotes and supporting context, active IDs, role permissions and revisions. Contradictions remain review items. The backend authorizes writes, calculates integer-unit pricing and protects snapshots."),
    ("05  Downstream updates", "Accepted changes can refresh estimates, the working brief and the plan. The UI receives authorized projections. Pending-only budget amendments stay in review."),
]
for i, (title, value) in enumerate(wide):
    y = 178 + i * 106
    block(M, y, CW, title, value, height=84, fill=MINT if i >= 3 else SOFT)
    if i < 4:
        arrow(M + 308, y + 87, M + 308, y + 102)
plain("Provider failures follow the configured path: supported deterministic fallback or an explicit retryable failure in required-AI mode.",
      M, 720, size=12, color=MID)
plain("Deterministic operations include quote matching, authorization, revision checks, price arithmetic and budget selection. Human decisions activate paid scope.",
      M, 777, size=12, color=MID)
finish()

start("Product completeness", "What each role can do",
      "BriefReady connects scope, price and execution. Each role sees actions appropriate to its responsibility and the project’s permissions.")
table([
    ("Intake and requirements", "Create projects; retain request revisions; inspect confirmed, unclear, missing and excluded findings.", "Provide context through the freelancer or permitted clarification replies."),
    ("Clarification and scope", "Edit and prioritize questions; process replies; review conflicts and independent scope proposals.", "Answer assigned questions, draft with AI and see the answer’s author and history."),
    ("Budget and delivery", "Edit feature estimates, review the budget gap and apply a recommended option set; track deliverables.", "See authorized delivery progress and shared estimates where the brief includes them."),
    ("Planning", "Generate and edit phases, tasks and subtasks; track progress and manage saved revisions.", "See progress and authorized tasks according to membership."),
    ("Brief and decisions", "Edit, compare, restore and export working or saved briefs. Review client approvals.", "Read, download, approve the exact shared revision or request edits when permitted."),
    ("Collaboration and history", "Issue credentials, modify membership, collaborate, and inspect revision history.", "Connect with separate credentials, join permitted discussion and reverse eligible personal changes."),
], 179, [128, 244, 244], 82, ("Area", "Freelancer workspace", "Client workspace"))
plain("The product shows the consequence of a decision across the brief, estimate and plan. Source evidence and revision history make those updates reviewable.",
      M, 741, size=14, leading=21, color=MID)
finish()

start("Reliability evidence", "What we verified",
      "The local regression run and the production walkthrough exercised the same Round 3 features. Hosted evidence is identified separately.")
fact_grid([
    ("379 backend tests", "Passed in 62.44 seconds. Covers evidence, permissions, revisions, retries and demo isolation."),
    ("Frontend verification", "Production build passed. Standalone TypeScript and ESLint checks passed."),
    ("Real provider", "Live required-AI Northstar intake, brief and plan settled in 49 seconds. Local provider checks identified GLM-5.3 Flash."),
    ("Browser and role checks", "One freelancer and two clients verified live permissions, suggestions, budget sync, the PDF and exact-revision approval."),
], 175)
table([
    ("Invalid and empty inputs", "Validated on the backend. Blank/non-project requests, invalid credentials and unsupported quotes have regression coverage."),
    ("Concurrent updates and retries", "Tests cover duplicate actions, idempotent cursors and stale writes. No production load test was performed."),
    ("Partial brief update", "Local evidence coverage failed and used a full-evidence retry. The live brief refresh also needed its saved-operation retry."),
    ("Hosted availability", "Vercel released frontend 617228f. Railway health returned 7497ea8, with the same backend code as the frontend patch."),
], 378, [183, 433], 67, ("Coverage", "Evidence or result"))
plain("Earlier suggestion evaluation (17 Dec): six endpoints passed with a 23.26 s median, plus three state-change cases. It used real AI on an earlier local revision. These measurements are not a new release benchmark.",
      M, 723, size=11, color=MUTED)
finish()

start("Round 2 to Round 3", "From scope tool to project workspace",
      "The core evidence and cost workflow remains. Round 3 adds a concrete path from a client decision to delivery and a shared record of approval.")
table([
    ("Implementation planner", "Scope checklist and an editable brief illustrated what to deliver.", "AI generates an editable roadmap. Accepted evidence updates the plan; task progress and revisions stay visible."),
    ("Authentication", "The Round 2 review described a browser-bound guest workspace.", "Account-based ownership and role-specific sessions let a user return to the project in another browser."),
    ("Client participation", "Freelancers pasted replies. The proposal envisioned shareable links.", "Clients connect with member credentials, answer directly, see progress and approve individual shared revisions."),
    ("Repository of decisions", "Approved brief snapshots and separate scope/conflict decisions.", "Attributed answers, audience-specific suggestions, review history, group activity and supported personal reversal."),
], 185, [140, 224, 252], 91, ("Commitment", "Round 2 baseline", "Round 3 local product"))
plain("Usability and practical fit", M, 625, size=20, bold=True)
plain("Freelancers can quote and execute against the same agreed scope. Clients can contribute with scoped access and see which revision they approved. The traceable link between an answer and downstream work keeps the two workspaces aligned.",
      M, 670, size=14, leading=21, color=MID)
finish()

start("Supporting evidence", "Access and collaboration views",
      "The account entry screen and the member permission editor represent separate layers of access. Chat and activity capture participation after connection.")
shot("demo/01-freelancer-demo-entry.png", "Use demo account opens the Northstar Bookshop freelancer workspace.", 176, 298)
shot("12-member-permissions.png", "Reviewer membership shows brief and progress permissions only.", 516, 296,
     fallback=ROOT / "output" / "round3-evidence" / "add-member-desktop.png")
finish()

start("Supporting evidence", "Client workspace in practice",
      "The Northstar project lead accesses clarifications and brief review. A more limited reviewer has a distinct project view.")
shot("13-client-workspace.png", "Client project overview in an independently authenticated browser session.", 176, 298)
shot("17-group-chat.png", "The freelancer and project lead discuss catalogue scope in the project group.", 515, 297,
     fallback=CAPTURES / "14-client-answer.png")
finish()

start("Supporting evidence", "Ownership survives a change",
      "A pending client-authored budget proposal can be reviewed or undone by its author. Approved snapshots and committed values remain available.")
shot("23-client-reversal.png", "The client reversed a proposed cap and returned to the previously saved INR 10,000 answer.", 176, 318,
     fallback=AUDIT / "10-client-reversal.png")
shot("18-group-activity.png", "The activity view keeps a visible audit trail of participation and decisions.", 533, 276,
     fallback=CAPTURES / "19-personal-activity.png")
finish()

start("Roadmap and judge walkthrough", "What ships next",
      "The roadmap below separates planned work from verified functionality. The same package contains setup steps, submission answers and detailed test evidence.")
fact_grid([
    ("Current limits", "Provider availability and review latency vary. Planning rates are editable estimates. Physical-device and operational load testing remain open."),
    ("Near term", "Rehearse database recovery, study provider retry frequency and improve the first-run judge walkthrough."),
    ("Medium term", "Add account recovery and email verification; run accessibility checks, usability sessions and operational concurrency testing."),
    ("Long term", "Visualize dependencies, trace acceptance tests to approved requirements and save alternate budget/scope scenarios."),
], 175)
label("EXPERIENCE THE PRODUCT", M, 390)
prose_list([
    ("1  Open the public site", "Open the live site and choose Use demo account on either login page. The README lists demo credentials and the matching steps."),
    ("2  Follow Northstar", "Open the Northstar demo and compare its INR 10,000 cap, INR 22,000 estimate, shared brief and implementation plan."),
    ("3  Review the collaboration evidence", "Sign out and enter the other demo role in the same browser. Try the open title-search clarification, group chat or an eligible personal reversal."),
], M, 423, CW, 70)
table([
    ("Completeness / 25", "Role and feature coverage, workflow and product screenshots."),
    ("Three improvements / 20", "Planner, persistent access and controlled collaboration."),
    ("Reliability / 20 · Usability / 20", "Regression results plus a realistic, evidence-led workflow."),
    ("Documentation / 15", "Setup, architecture, verification gaps and planned roadmap."),
], 635, [204, 412], 33, ("Judging category", "Supporting material"))
link("Live project", SITE, M, 813, 160)
link("GitHub repository", REPO, M + 170, 813, 230)
finish()

start("Screen reference", "Signup and project creation",
      "Both workspaces use the normal account entry path. The freelancer starts intake by naming the project and entering the client request.")
shot("03-freelancer-signup.png", "Dedicated freelancer signup in the current Round 3 build.", 176, 302)
shot("05-project-creation.png", "The Northstar project creation form before analysis.", 521, 284)
finish()

start("Screen reference", "What the client receives",
      "The client can read a brief and track progress when granted access. The owner keeps private estimates and unrestricted editing in the freelancer workspace.")
shot("15-shared-brief.png", "The shared Northstar brief in the client account.", 176, 319)
shot("20-client-progress.png", "Client progress advanced from 33% to 44% after a freelancer’s completed task.", 537, 278)
finish()

c.save()
