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
LIVE = OUT / "live-verification"
DEMO = OUT / "demo"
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


CLIENT_CAPTURES = {
    "13-client-workspace.png", "14-client-answer.png", "15-shared-brief.png", "19-personal-activity.png", "20-client-progress.png",
    "21-viewer-workspace.png", "22-viewer-brief.png", "23-client-reversal.png", "07-clarification-suggestions.png",
    "01-client-ai-suggestions.png", "02-client-budget-answer.png", "05-client-brief-approved.png",
    "07-client-progress.png", "08-client-group-chat.png", "02-client-demo-entry.png", "03-client-northstar-brief.png",
}


def screenshot_role(filename):
    if filename == "01-landing.png":
        return "PUBLIC LANDING PAGE"
    if filename.startswith("client-") or filename in CLIENT_CAPTURES:
        return "CLIENT VIEW"
    return "FREELANCER VIEW"


def shot(file, caption, y, height, x=M, width=CW, fallback=None):
    directory, separator, name = file.partition("/")
    source = {"live": LIVE, "demo": DEMO, "guide": GUIDE}.get(directory, CAPTURES)
    path = source / (name if separator else file)
    if not path.exists() and fallback:
        path = fallback
    if not path.exists():
        raise FileNotFoundError(path)
    rectangle(x, y, width, height, PAPER, 9, LINE)
    role = screenshot_role(path.name)
    label(role, x + 13, y + 8)
    image(path, x + 5, y + 26, width - 10, height - 31)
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
plain("Open either login page and choose Use demo account.",
      M + 20, 710, CW - 40, size=11, color=white)
plain("19 DECEMBER 2026", M, 832, size=10, color=HexColor("#CACCFF"), bold=True)
c.bookmarkPage("p1")
c.addOutlineEntry("Cover", "p1")
finish()

def feature(section, title, intro, details, outcome, capture=None):
    start(section, title, intro)
    y = 184
    for heading, body in details:
        plain(heading, M, y, size=14, leading=19, bold=True)
        y = plain(body, M, y + 23, size=12, leading=17, color=MID) + 22
    if capture:
        filename, caption, fallback = capture
        bottom = 697
        height = bottom - y
        if height < 145:
            raise ValueError(f"Insufficient screenshot space on page {page}")
        shot(filename, caption, y, height, fallback=fallback)
        y = 739
    else:
        y += 9
    block(M, y, CW, outcome[0], outcome[1], fill=MINT, height=86, size=11)
    finish()


start("Reading guide", "What this report covers",
      "A detailed tour of the product, the Northstar demo and what was verified in production and in the regression suite.")
table([
    ("03–04", "Problem, target users, solution and end-to-end workflow"),
    ("05–08", "Accounts, dashboard, project settings, intake and requirements"),
    ("09–14", "Clarifications, suggestions, answers, conflicts and changes"),
    ("15–16", "Estimates, currency and budget optimization"),
    ("17–19", "Brief editing, older versions, sharing and approvals"),
    ("20–22", "Planning, progress, and restoring an older plan"),
    ("23–27", "Membership, client workspace, chat, activity and reversals"),
    ("28–30", "Architecture, verified impact and live demo"),
    ("31–35", "Illustrated clarification workflow and downstream changes"),
    ("36–44", "Illustrated histories, Group Activity, chat, member access and planner controls"),
    ("45–48", "Brief helper, feasible optimization, client brief archive and account controls"),
], 183, [125, 491], 42, ("Pages", "Topics"))
plain("Throughout the report, Northstar Bookshop is a synthetic catalogue project. It demonstrates the freelancer and client views of the same decisions.",
      M, 698, size=13, leading=20, color=MID)
link("Open the public demo login", SITE + "freelancer/login", M, 783)
finish()

feature("Problem and target users", "Why requirements slip",
        "A loose request can turn into an estimate and a commitment before both sides agree on what the project includes.",
        [
            ("Freelancers need evidence they can price",
             "A message may mix requirements, estimates and ideas. The freelancer needs to know what is approved, what is excluded and which facts still need confirmation."),
            ("Clients need a manageable way to decide",
             "A client can answer one question, review what changed, and check progress without having to scan the entire project or a long message thread."),
            ("Both sides need continuity",
             "When decisions are spread across chat, spreadsheets and documents, changes can leave the brief, costs and delivery plan out of sync."),
        ], ("Design goal", "Keep the source evidence, decisions and delivery work connected while each participant sees the sections their role permits."),
        ("01-landing.png", "The product offers separate freelancer and client entry points.", None))

start("Solution and workflow", "One record from request to delivery",
      "BriefReady links the original request, clarification answers, estimates, shared brief and project plan. The owner reviews pending decisions before they change agreed scope.")
steps = [
    ("01  Capture", "The freelancer starts a project and saves the original client request."),
    ("02  Analyse and clarify", "Requirements are classified against evidence. Share prioritized questions with clients."),
    ("03  Decide and estimate", "Record answers, review conflicts or proposed scope changes, and calculate costs."),
    ("04  Publish and plan", "Share the brief for revision-specific approval. Generate and edit the implementation plan."),
    ("05  Deliver and revise", "Track progress, discuss updates, and use section history or eligible reversals when needed."),
]
for i, (title, body) in enumerate(steps):
    y = 177 + i * 105
    block(M, y, CW, title, body, height=80)
    if i < 4:
        arrow(W / 2, y + 82, W / 2, y + 101)
block(M, 730, CW, "One project, separate views",
      "The freelancer owns the project. Clients can see and act on shared sections according to their membership.", fill=MINT, height=84)
finish()

feature("Getting started", "Accounts and demo access",
        "Separate freelancer and client login pages lead to role-specific workspaces.",
        [
            ("Create an account or sign in", "Each signup records a name, email and password. Session-backed sign-in, account settings, password changes and logout keep work tied to the account."),
            ("Use demo account", "The button opens an editable Northstar copy. Switch roles by signing out and using the other demo login in the same browser. A separate browser profile gets its own copy."),
            ("Demo data already exists", "Northstar includes answered budget and hosting questions, a published brief, an approval, and a populated plan. Demo copies last two hours."),
        ], ("What to try", "Start with the demo for the report’s examples. Create a regular account to try project intake from an empty workspace."),
        ("demo/01-freelancer-demo-entry.png", "The freelancer login page includes Use demo account.", None))

feature("Freelancer workspace", "Dashboard and project settings",
        "The freelancer dashboard is the entry point for owned projects. Opening a project reveals the tabs for scope, delivery and collaboration.",
        [
            ("Open or create a project", "Create a project with its own client request, or return to an existing one from the dashboard. The dashboard shows project status and progress at a glance."),
            ("Update settings", "The owner can update project and client names, status and currency. The project settings also lead to the confirmation flow for project deletion."),
            ("Keep account information separate", "Account settings are for the user identity. Project settings belong to the project, and client-side connection labels apply to that client’s view."),
        ], ("Access boundary", "Project routes enforce ownership. Being signed into an account grants access only to projects owned or explicitly connected."),
        ("04-dashboard.png", "The freelancer dashboard with the Northstar project.", None))

feature("Project intake", "Client requests and request history",
        "The original request is the source for the project’s first round of requirements and questions.",
        [
            ("Start with the client’s words", "Enter a project name and paste the request. Intake checks for substantive work before analysis. The sample request can be loaded from the intake form."),
            ("Wait for analysis", "Background processing reports its state while extracting findings and generating a draft. A failed saved operation can be retried from its project alert."),
            ("Return to an earlier request", "Request history preserves source snapshots. Use this request brings an earlier text into the intake flow as the starting point for a new edit."),
        ], ("Northstar input", "The source asks for a book catalogue with browsing and title search, promises cover photos and titles, and explicitly excludes payments."),
        ("05-project-creation.png", "Entry point for creating a project before analysis.", None))

feature("Requirements", "Evidence, exclusions and manual corrections",
        "Confirmed, unclear, missing, and excluded findings are stored with their status and source evidence where applicable.",
        [
            ("Read the evidence", "Inspect a requirement beside the quote that supports it. A missing decision is a question for the client. An exclusion is a boundary to keep outside the current scope."),
            ("Review analysis", "The owner can edit or dismiss requirements and reanalyse the request. Changes to accepted information can affect the brief and implementation plan."),
            ("Guard against assumptions", "The backend validates source references and preserves unresolved or conflicting evidence for review before it can affect confirmed scope."),
        ], ("Northstar example", "Online payments are explicitly excluded, so the catalogue estimate and plan never add checkout simply because this is a website."),
        ("06-requirements.png", "The request and derived requirements in the project workspace.", None))

feature("Clarifications", "Questions, priorities and sharing",
        "Clarifications convert gaps and uncertainty into concrete questions the freelancer can send to the relevant people.",
        [
            ("Organize the queue", "Review generated questions, add your own, edit wording or priority, and dismiss questions that are no longer relevant."),
            ("Choose recipients", "Share questions with eligible project members. The backend checks the client’s answer permission and any recipient restriction before showing the question."),
            ("Track the decision", "Shared questions show their open or answered state. An answer retains who provided it and can trigger brief, estimate and planner updates after validation."),
        ], ("What stays private", "Unshared questions and owner-only evidence stay in the freelancer view."),
        ("14-client-answer.png", "The lead client’s answer appears against the shared question.", None))

feature("Clarifications", "AI suggestions and answer drafts",
        "Suggestions use relevant, authorized project context to help a client answer a shared question.",
        [
            ("Review an option", "Suggested answers appear on eligible open questions with descriptions or trade-offs. Labels distinguish evidence-backed answers, technical recommendations, and options needing further approval."),
            ("Edit before you submit", "Selecting an option fills the editable field. The client can revise the wording or discard it. The question remains open until an answer is submitted."),
            ("Handle a changing project", "Suggestions are tied to an evidence revision so later project changes can invalidate an old suggestion. The client can always write a manual answer."),
        ], ("Live check", "A suggested answer filled the input while the project still reported the question as open."),
        ("live/01-client-ai-suggestions.png", "A real suggestion in the hosted Northstar workspace.", None))

feature("Clarifications", "Submit answers and process replies",
        "Structured question answers and pasted client replies share the goal of turning evidence into a decision the project can use.",
        [
            ("Answer a specific question", "The freelancer can record an answer; an authorized client can submit one from Questions. BriefReady keeps the answer text and its attribution."),
            ("Capture a longer reply", "The freelancer can process pasted client correspondence and inspect the response history. The analysis can match answers, identify conflicting values, and propose additions or removals."),
            ("Follow the result", "Compatible decisions update current facts. A conflict remains pending for review. Dependent requirements, the brief and the plan refresh when applicable."),
        ], ("Northstar example", "The client’s INR 10,000 cap was recorded against the budget question. The INR 22,000 estimate stayed intact."),
        ("live/02-client-budget-answer.png", "The submitted and attributed budget answer.", None))

feature("Version history", "Choose an older answer",
        "Answer history preserves earlier wording and lets the owner select eligible versions of their own answers.",
        [
            ("Freelancer history", "Open a question from Clarifications and choose View answer history. The history shows earlier freelancer answers, timestamps or revision numbers, and the current answer."),
            ("Use this answer", "Choose an eligible earlier answer to apply it as a new project change. Existing versions stay in history. If the question changed since opening the history, reload and review the latest version."),
            ("A client controls their own answer", "Client answer history shows the client’s earlier submissions for review. To change one, the client submits an update or uses an eligible personal undo. The owner cannot replace a client-owned current answer from the freelancer’s history control."),
            ("Review downstream effects", "Selecting older wording can reopen a conflict. Review the resulting facts, brief and planner before treating an earlier answer as a new agreement."),
        ], ("Where to go", "Freelancer: Clarifications → View answer history. Client: Questions → View answer history or Project Group → My Activity."),
        ("guide/owner-answer-history.png", "An eligible older freelancer answer and its Use this answer control.", None))

feature("Change management", "Resolve contradictions",
        "Conflicts show where two pieces of evidence disagree on an active decision.",
        [
            ("See the old and proposed values", "Review the conflicting answers or messages and compare the earlier decision with the new proposal. The owner can accept it, keep the current decision, or leave it pending."),
            ("Hold pending values out of the agreed record", "A pending budget change stays separate from the cap used for the current estimate and brief. The approved publication remains available."),
            ("Reconcile after a decision", "An accepted update becomes part of the project’s authority. BriefReady refreshes the downstream views where that information matters."),
        ], ("Northstar example", "An INR 9,000 amendment stayed pending while the agreed INR 10,000 cap and the approved brief remained in place."),
        ("live/03-freelancer-budget.png", "The agreed cap and estimate are shown as separate values.", None))

feature("Change management", "Review scope changes before applying",
        "New ideas, exclusions and removals can change implementation effort. Scope controls keep proposals separate from accepted work.",
        [
            ("Find proposals", "A pasted reply or an authorized client submission can surface work that was described after the original request. Inspect the proposed change against the current scope and its supporting evidence."),
            ("Make an explicit decision", "The freelancer reviews additions and removals and can accept, reject, or defer eligible proposals. Descriptions in chat are leads for review rather than automatically agreed work."),
            ("Inspect the cost and plan", "Accepted changes can affect estimates, deliverables, and tasks. Removed scope and prior decisions remain traceable through history."),
            ("Review document impact", "A new accepted scope decision can produce a revised brief. Approval of an earlier document stays associated with its original publication."),
        ], ("Teaching example", "A client request for a downloadable catalogue can be reviewed separately from the previously agreed browsing and search work."),
        ("guide/owner-scope.png", "Northstar Response History recording a new downloadable-catalogue proposal.", GUIDE / "owner-prior-scope.jpg"))

feature("Budget and costs", "Estimates, currency and deliverables",
        "Budget & Costs shows the client’s spending limit separately from the estimated price of included work.",
        [
            ("Edit the cost breakdown", "The freelancer can add or edit feature estimates, set priorities, and mark features as essential or optional. Archived scope remains in history and is excluded from optimization."),
            ("Use project currency", "The project stores prices in integer minor units. For some currency configurations, missing feature estimates or a missing planning exchange rate must be resolved before optimization."),
            ("Track the work as deliverables", "The brief’s deliverables checklist shows expected outputs. Completion records the status of the deliverable, while the planner tracks the tasks and subtasks that deliver it."),
        ], ("Northstar numbers", "INR 22,000 estimated, INR 10,000 approved cap, INR 12,000 over budget."),
        ("live/03-freelancer-budget.png", "The live itemized costs and budget gap.", None))

feature("Budget and costs", "Optimise budget",
        "The optimizer recommends an optional feature set that fits the project budget when essential costs can be covered.",
        [
            ("Run the recommendation", "In Budget & Costs, select Optimise budget. The deterministic 0/1 knapsack calculation maximizes the priority of optional features within the capacity available after essential work."),
            ("Review the result first", "A feasible result shows the optimized total, savings and budget left. If essential items already exceed the budget, the recommendation is infeasible and identifies the constraint."),
            ("Apply when ready", "Apply recommendation changes optional inclusion after a revision check. If pricing or the cap changed since the calculation, rerun it. Essential work stays included."),
        ], ("Northstar example", "A constrained example can correctly produce an infeasible result. The freelancer then revisits the cap, estimates or scope with the client."),
        ("guide/budget-optimiser.png", "The live optimizer on Northstar, with the existing cap retained.", LIVE / "03-freelancer-budget.png"))

feature("Project brief", "Edit, refresh, share and export",
        "The brief is the working agreement for the project, with evidence-derived content and a rich-text editor.",
        [
            ("Review and edit", "Inspect the brief’s scope and open items. The owner can edit text and formatting, then save. A separate generated suggestion can be reviewed without silently replacing manual edits."),
            ("Share the saved document", "Enable sharing to make the latest saved revision available to authorized clients. A new saved version can publish automatically while sharing is enabled."),
            ("Copy and download", "Copy the brief for use elsewhere or export it as a PDF. Historical shared versions can be downloaded separately from their history entry."),
        ], ("What to verify", "Open the client view and compare its current shared brief with what the owner saved."),
        ("09-freelancer-brief.png", "The freelancer’s working brief and document controls.", None))

feature("Version history", "Choose an older brief",
        "Brief History records the content and approvals associated with each shared publication.",
        [
            ("Browse the versions", "Open Project Brief → Brief History. Expand a revision to inspect the document, date and approval status. Load older revisions when more are available."),
            ("Use this revision", "In an older entry, select Use this revision. It loads into the working editor. Review the content, edit if necessary, and save to apply it."),
            ("Keep approvals attributable", "Previous versions remain in history and their approvals stay attached to those versions. A changed publication has its own current approval state."),
        ], ("Client permissions", "Authorized clients can inspect the versions shared with them. The freelancer controls the working brief and which content is published."),
        ("guide/brief-history.png", "Brief history and earlier shared content in the freelancer workspace.", CAPTURES / "15-shared-brief.png"))

feature("Client approvals", "Review the exact shared revision",
        "Approval identifies a particular publication. Clients can see and download that document before recording a decision.",
        [
            ("Review or request changes", "Members with approval permission can approve the current brief. Members with revision-request permission can ask for corrections using the available feedback action."),
            ("Check who approved", "The freelancer’s Client Approvals view shows the state for eligible approvers. An approval on an older revision stays visible in that revision’s history."),
            ("Keep the project aligned", "If the document changes while a client is reviewing it, the revision check prevents a stale approval from being treated as approval of the new version."),
        ], ("Live check", "Northstar’s lead client approved the exact shared brief and the owner saw the approval. The restricted reviewer could read the brief while approval was denied."),
        ("live/06-freelancer-approval.png", "The owner can see the recorded client approval.", None))

feature("Implementation planner", "Generate and edit the roadmap",
        "The planner translates accepted scope into phases, tasks, subtasks, and delivery criteria.",
        [
            ("Generate from evidence", "Planner generation uses confirmed work and can run in the background. A plan can be refreshed when new project decisions change the work."),
            ("Shape the work", "The freelancer can create and edit phases and tasks, adjust order, assign tasks to phases and deliverables, and manage dependencies, criteria, or checklist items."),
            ("Keep manual decisions visible", "Manual overrides and completed work are protected. If the supporting scope changes, review flagged tasks and use the editor to keep, update, or archive work."),
        ], ("Example", "Northstar’s plan connects catalogue browsing and title search to concrete implementation and delivery tasks."),
        ("10-planner.png", "Project Planner with phases and task status.", None))

feature("Implementation planner", "Track task and client progress",
        "Planner progress follows the saved completion of active tasks and checklist items.",
        [
            ("Record delivery work", "Complete a task or its checklist items in the freelancer planner. Overview shows progress for the plan; archived and proposed work are excluded from active progress."),
            ("Show the right detail", "A client with progress access can see phase-level status. Detailed task visibility requires separate permission. Clients do not need owner editing access to see delivery move."),
            ("Watch for updates", "When the project gets new evidence, the planner can resync. Saved progress appears in authorized client views and the updated plan remains available to the freelancer."),
        ], ("Live check", "Completing a Northstar planner task moved progress from 0% to 15% in both client projections."),
        ("live/07-client-progress.png", "The client progress screen after the freelancer’s task update.", None))

feature("Version history", "Choose an older project plan",
        "Plan revision history lets the owner inspect saved roadmaps and use earlier plan content.",
        [
            ("Inspect a saved revision", "From Project Planner, open the plan history and select a revision. Review its origin, summary, phases, deliverables and task detail."),
            ("Confirm Use this revision", "Choose an earlier revision, review the confirmation and apply it. The server checks that you are using the current planner revision and that generation is idle."),
            ("Review the result", "The selected plan becomes current and the restore action is recorded in history. Inspect progress, dependencies and any evidence changes after loading it."),
        ], ("What this affects", "Use planner history to restore plan content. Brief and answer history have separate controls."),
        ("guide/plan-history.png", "Live Plan revision history with controls to view or select older versions.", LIVE / "04-updated-plan.png"))

feature("Collaboration setup", "Project groups, credentials and permissions",
        "Membership lets the owner give each stakeholder the level of access needed for their job.",
        [
            ("Create a group and add members", "Open Client Collaboration, create the group and assign a client membership. Each member gets its own credentials and a permission set."),
            ("Grant access by task", "Permissions cover question answering, brief review or approval, progress and tasks, chat, activity, commenting and eligible reversals. A reviewer can have fewer permissions than a lead client."),
            ("Maintain membership", "The owner can manage credentials and member permissions, suspend or restore access and remove members when appropriate."),
        ], ("Northstar roles", "Jamie is the lead client. Morgan can read the shared brief and see overall progress with detailed tasks and approval controls withheld."),
        ("12-member-permissions.png", "Member-specific permissions in the freelancer workspace.", None))

feature("Client workspace", "Connect, review and personalize",
        "A regular client signs in to their own workspace and connects to a project using freelancer-issued credentials.",
        [
            ("Connect a project", "Use Add Project and enter its token and password. Verify the credentials and choose labels to recognize the connection in the client workspace."),
            ("Open the shared workspace", "Connected clients can open the permitted questions, brief, progress, and collaboration areas. The demo already creates the lead client’s connection."),
            ("Manage your connection", "Client settings let users edit their connection labels or disconnect from it. The freelancer manages the membership and its underlying project access."),
        ], ("Production check", "Two independent client accounts connected to Northstar using separate memberships. Cross-client access to another connection was denied."),
        ("13-client-workspace.png", "The client’s project overview and shared navigation.", None))

feature("Collaboration", "Group chat, replies and reactions",
        "Group Chat is the shared discussion space for the project.",
        [
            ("Send and reply", "Members with chat access can post messages and reply to a specific message. Replies preserve context for later discussion."),
            ("Find discussions", "Search messages to locate an earlier decision and use reactions where useful. Group activity is shown separately; chat can include member join or leave notices."),
            ("Receive updates", "Authorized client views can refresh from live signals after a message or state change. The permission check still applies when the client retrieves the updated data."),
        ], ("Live demo check", "A message sent from the Northstar client demo appeared in the matching freelancer demo copy."),
        ("live/08-client-group-chat.png", "Live group chat during the Northstar walkthrough.", None))

feature("Collaboration", "Group activity, comments and unread state",
        "Activity keeps project events and discussion context available outside the chat feed.",
        [
            ("Review project activity", "Authorized members can inspect activity, locate an event and read its comment thread. Comments are governed by individual permissions."),
            ("Follow your own changes", "My Activity helps a participant find their recorded changes and inspect whether a change can be reversed."),
            ("Connect the discussion to scope", "The owner can select relevant discussion items for AI analysis and review the resulting proposals. Unread indicators help users return to areas with new activity."),
        ], ("Separation of concerns", "Chat is for discussion. Activity and revision records show what happened to the project."),
        ("18-group-activity.png", "Group Activity in the Northstar workspace.", None))

feature("Version history", "Revert eligible personal changes",
        "History shows which records changed and supports targeted reversal with checks for later decisions or approvals.",
        [
            ("Choose a change you own", "From My Activity or the appropriate project history, open an eligible revision and preview the reversal. The owner does not have the client’s personal undo controls."),
            ("Read the impact", "The preview identifies fields affected, later changes, project dependencies or protected approved work. These checks can block a reversal."),
            ("Apply a reviewed reversal", "After confirmation, a compensating change is recorded. The original revision and prior approvals remain inspectable. Use section history when the goal is to select a known earlier document or plan."),
        ], ("Live check", "Northstar’s client reversed an unapproved budget amendment. The agreed INR 10,000 cap and approved brief survived."),
        ("23-client-reversal.png", "The client’s personal history and reversal controls.", None))

start("Technology", "Architecture and reliability",
      "The browser uses a same-origin API proxy. The backend manages data, access, validation and the project record.")
table([
    ("Frontend", "Next.js, React, TypeScript and Tailwind CSS power the two workspaces. Tiptap supports rich briefs and pdfmake produces downloadable PDFs."),
    ("Backend", "FastAPI, Pydantic, SQLAlchemy and SQLite handle sessions, project data, evidence, estimates and history. Alembic manages schema updates."),
    ("Intelligence", "Adaption with GLM-5.3 Flash powers the verified AI workflow. Specialized stages generate structured suggestions. The backend checks evidence and revisions before applying changes."),
    ("Delivery", "Vercel hosts the frontend and Railway hosts the API. Background jobs report progress; live events notify clients to refresh their authorized view."),
], 188, [150, 466], 96, ("Layer", "Role"))
label("DETERMINISTIC CONTROL", M, 640)
plain("Price calculation, budget optimization, permissions, revision checks and approval rules are handled by the application. AI can suggest wording or interpretations; accepted actions govern the saved project.",
      M, 667, size=13, leading=19, color=MID)
link("Source code and setup", REPO, M, 787)
finish()

start("Impact and verification", "Measured in the Northstar walkthrough",
      "The production walkthrough used one freelancer and two client accounts on a synthetic bookshop project. These are observed product outcomes.")
fact_grid([
    ("INR 10,000 cap", "Saved from the lead client’s answer, with the INR 22,000 estimate kept separate."),
    ("INR 12,000 gap", "The freelancer saw the difference in Budget & Costs and could review it against the agreed work."),
    ("Approval and undo", "The client approved the exact brief, later undid a pending amendment, and kept the previous approval."),
    ("0% → 15% progress", "One task update reached both client projections within their individual permissions."),
], 180)
table([
    ("Automated checks", "379 backend regression tests passed. Production frontend build, TypeScript and lint checks passed."),
    ("Live browser workflow", "Separate sessions checked account roles, client access, AI suggestions, synchronization, approvals, PDF download, progress, undo and chat."),
    ("Operational observations", "A hosted brief refresh succeeded on a saved-operation retry. One long-lived event stream reached the Vercel timeout; extended reconnect behavior was outside the walkthrough."),
], 392, [170, 446], 77, ("Evidence", "Result"))
link("Live verification report", REPO + "/blob/main/output/round3-final/live-verification/REPORT.md", M, 711)
link("Testing report", REPO + "/blob/main/TESTING_REPORT.md", M, 750)
finish()

start("Try the demo", "Walk through Northstar yourself",
      "Choose Use demo account on either login page to start a private copy of the report’s example.")
prose_list([
    ("01   Start in the freelancer workspace", "Open Northstar Bookshop and review Client Request, Clarifications, Budget & Costs, Project Brief and Project Planner."),
    ("02   Choose older versions", "Use Brief History and Plan revision history to compare earlier states. Open a freelancer-owned question to inspect its answer history."),
    ("03   Switch to the client role", "Sign out and use the client demo in the same browser. Review the approved brief, try the open title-search question, or post in Group Chat."),
], M, 177, CW, 69)
link("Freelancer demo login", SITE + "freelancer/login", M, 400, 200)
link("Client demo login", SITE + "client/login", M + 210, 400, 190)
link("README walkthrough", REPO + "#use-demo-account", M + 413, 400, 200)
shot("demo/01-freelancer-demo-entry.png", "The demo button is available on both login pages.", 444, 360)
finish()



def walkthrough(section, title, introduction, steps, capture):
    start(section, title, introduction)
    y = 174
    for heading, detail in steps:
        plain(heading, M, y, size=13, leading=17, bold=True)
        y = plain(detail, M, y + 21, size=11.5, leading=17, color=MID) + 17
    y = max(367, y)
    shot(capture[0], capture[1], y, 804 - y)
    finish()


def comparison(section, title, introduction, first, second):
    start(section, title, introduction)
    shot(first[0], first[1], 179, 292)
    shot(second[0], second[1], 517, 290)
    finish()


walkthrough("Clarification walkthrough · 1 of 5", "Paste the client’s reply",
            "The large text box at the top of the freelancer’s Clarifications page accepts a complete client message. This is the prompt-like input for processing correspondence.",
            [
                ("1. Open Questions & responses", "Paste the client’s latest message into New client response. One message can contain a hosting choice, a budget limit, and an explicit exclusion."),
                ("2. Select Process response", "The system stores the wording as evidence and looks for answers to existing questions, competing values, and new scope proposals. Review the outcome before accepting a proposal."),
            ], ("guide/owner-paste-clarification.png", "Freelancer Clarifications, with example text entered before processing."))

comparison("Clarification walkthrough · 2 of 5", "Two ways to answer a question",
           "The freelancer can record an individual answer. An authorized client can answer from Questions or edit a suggested draft before submitting it.",
           ("guide/owner-direct-answer.png", "The freelancer records the hosting answer on a specific Northstar question."),
           ("live/01-client-ai-suggestions.png", "The client reviews suggestions in their separate workspace. Selecting one fills the editable answer."))

walkthrough("Clarification walkthrough · 3 of 5", "What changes after an answer",
            "Accepted answers can update several areas of the same project. Each area changes only when the answer affects information it uses.",
            [
                ("Clarifications and source evidence", "The saved answer is attributed to its author and resolves the matched question. Response History retains the source wording and shows detected answers, conflicts, and scope proposals."),
                ("Budget, scope and deliverables", "An accepted cap updates the budget gap. Pricing and deliverables change when accepted scope warrants it. A conflicting cap or unapproved paid feature remains under review."),
                ("Brief and planner", "A validated hosting choice can refresh the brief and affect deployment tasks. An approved earlier brief stays available in history while a new shared revision is reviewed."),
            ], ("guide/owner-response-history.png", "Response History is where the freelancer reviews what a submitted message changed."))

comparison("Clarification walkthrough · 4 of 5", "See budget and brief update",
           "In the hosted Northstar test, the owner recorded Vercel hosting and the client supplied a cap. The estimate stayed at INR 22,000, and the agreed cap appeared in the refreshed brief.",
           ("live/03-freelancer-budget.png", "Budget & Costs shows INR 10,000 approved, INR 22,000 estimated and an INR 12,000 gap."),
           ("live/05-client-brief-approved.png", "The client sees the updated shared brief and its exact-revision approval status."))

comparison("Clarification walkthrough · 5 of 5", "Follow the decision into the plan",
           "The owner checks implementation work after evidence changes. Clients can follow delivery at the level their membership permits.",
           ("guide/owner-hosting-linked-plan.png", "The freelancer can inspect the hosting-related tasks in the implementation plan."),
           ("live/07-client-progress.png", "The client’s separate Progress page shows authorized delivery status."))

comparison("Illustrated version history", "Earlier answers in each workspace",
           "The two answer history screens serve different roles. A freelancer can reuse eligible earlier answers they authored. Clients can read their own earlier answers and update or undo through their own controls.",
           ("guide/owner-answer-history.png", "Answer History in the freelancer workspace, with Use this answer for an eligible earlier response."),
           ("guide/client-answer-history.png", "The client’s own Answer History screen. The active answer can be changed from Questions where permitted."))

conflict_capture = (
    ("guide/owner-conflict.png", "Freelancer Response History, with a competing cap available for review.")
    if (GUIDE / "owner-conflict.png").exists() else
    ("guide/owner-prior-budget-conflict.jpg", "Earlier freelancer build showing a budget conflict and the resolution controls.")
)
scope_capture = (
    ("guide/owner-scope.png", "Freelancer Response History, showing the new scope proposal separately.")
    if (GUIDE / "owner-scope.png").exists() else
    ("guide/owner-prior-scope.jpg", "Earlier freelancer build showing independent scope review controls.")
)
comparison("Illustrated change management", "Conflicts and proposals have their own actions",
           "An alternate budget requires a conflict decision. A new feature requires a scope decision. Either can remain pending while the current brief and estimate remain inspectable.",
           conflict_capture, scope_capture)

comparison("Illustrated Group Activity", "Open the Group Activity feed in each role",
           "Freelancers enter through Client Collaboration. Clients enter through Project Group when their membership grants access. Use the activity list to locate project events.",
           ("18-group-activity.png", "Freelancer Group Activity, with project events and filters."),
           ("guide/client-group-activity.png", "Client Group Activity, showing the feed available to the lead client."))

walkthrough("Illustrated Group Activity", "Filter events and discuss one decision",
            "Group Activity keeps decision threads connected to the event they describe. It can show clarification answers, scope decisions, brief approvals, progress, and restoration events.",
            [
                ("1. Find the relevant event", "Search the feed or select an Activity type such as Clarifications, Scope decisions, or Client brief approvals."),
                ("2. Open Discussion", "Comments stay attached to that event. Members with comment permission can contribute. The freelancer can select comments for AI analysis and review any resulting scope proposals in Response History."),
                ("3. Use My Activity for personal changes", "My Activity helps locate your own changes and preview eligible reversals. The shared feed provides the context for other people’s actions."),
            ], ("guide/owner-group-thread.png", "Freelancer Group Activity with an event-level Discussion open."))

comparison("Illustrated group messaging", "Send a reply and identify your own actions",
           "Group Chat supports replies and reactions. My Activity shows the changes you personally made and the actions your role permits.",
           ("guide/client-chat-reply.png", "The client’s group chat composer points to the message being answered."),
           ("23-client-reversal.png", "The client’s personal change and reversal screen are separate from the conversation."))

comparison("Illustrated access setup", "Invite a member and connect as the client",
           "The freelancer creates a membership and chooses its permissions. A regular client enters the issued project credentials from their own workspace. The demo creates the lead client’s connection ahead of time.",
           ("guide/owner-add-member.png", "Earlier freelancer build showing the add-member permissions form."),
           ("guide/client-connect.png", "Client Add Project screen for entering and verifying project credentials."))

walkthrough("Illustrated planner controls", "Edit a task and trace its evidence",
            "Project Planner supports manual edits alongside generated work. Use the task editor to review its details before saving.",
            [
                ("Inspect the task", "Review description, phase, linked deliverable, status, source evidence and dependencies. Link the task to the requirement it serves."),
                ("Set the completion criteria", "Use checklist items and acceptance criteria to make the expected delivery explicit. Save the task and check its progress in the plan."),
                ("Use saved plans when appropriate", "Plan History lets the freelancer inspect and choose an earlier plan. Check whether its work still matches the latest evidence."),
            ], ("guide/owner-edit-task.png", "Freelancer task editor with status and task-detail controls."))

comparison("Illustrated project controls", "Project settings and audit history",
           "Settings control the freelancer-owned project. History supports inspecting recorded changes and checking their impact before choosing a reversal.",
           ("guide/owner-settings.png", "Freelancer settings for the Northstar project."),
           ("guide/owner-audit-history.png", "Freelancer audit history from a local verification run."))

comparison("Illustrated approval", "The same approval in both workspaces",
           "The client approves the exact shared revision. The freelancer can check that approval in the separate approvals view. Both views refer to the publication that was reviewed.",
           ("live/05-client-brief-approved.png", "Client Project Brief with the revision’s personal approval status."),
           ("live/06-freelancer-approval.png", "Freelancer Client Approvals with the client’s recorded decision."))


walkthrough("Illustrated brief controls", "Ask the AI brief helper",
            "The freelancer’s Project Brief page has its own evidence-checking helper. Its input is separate from the Clarifications box that processes pasted client correspondence.",
            [
                ("Ask a grounded question", "Use Ask about this brief to check a factual detail against request text, replies, and recorded decisions. For example, ask whether online payments were included."),
                ("Inspect the assessment", "The helper can report support, contradiction, partial support or insufficient evidence. Review the project records it cites. It does not update the saved brief."),
                ("Use the editor for changes", "When editing, Suggest brief edits offers drafts you can review. Save changes explicitly before they enter the working document or become a new shared revision."),
            ], ("guide/owner-brief-helper.png", "Freelancer Project Brief with a question entered in the AI brief helper."))

comparison("Illustrated budget optimization", "Compare infeasible and feasible results",
           "The example cap in the original Northstar project is retained in the first screen. The second screen uses an adjusted cap in a disposable demo copy to illustrate the recommendation preview.",
           ("guide/budget-optimiser.png", "Original demo budget and the optimizer run for the tighter cap."),
           ("guide/owner-budget-recommendation.png", "A feasible preview lists the proposed total, savings, budget left, and Apply recommendation."))

walkthrough("Illustrated client brief archive", "Find older publications as a client",
            "The client’s Project Brief screen separates current approval from the record of previous shared documents.",
            [
                ("Open Approval and revision history", "Scroll below the current brief and its review controls. Expand an earlier row to read the publication and see the approvals attached to it."),
                ("Download the intended version", "Use Download PDF on the current brief or an older publication. The document corresponds to the selected saved revision."),
                ("Request a correction when permitted", "Use the correction request on the current revision to send feedback. The freelancer edits or restores content from the freelancer workspace."),
            ], ("guide/client-brief-history.png", "Client Project Brief with its approval and revision history section."))

walkthrough("Illustrated account controls", "Manage your account and switch roles",
            "Account settings belong to the signed-in user. Project settings and client connection settings are separate screens.",
            [
                ("Update your identity", "Use Account settings to change the display name or change the account password with the current password."),
                ("End the session", "Sign out from the account controls. The next login returns you to your own projects or connections."),
                ("Switch the demo role", "After signing out, choose the other demo login in the same browser to open the same Northstar copy as a different participant."),
            ], ("guide/owner-account-settings.png", "Freelancer account settings showing profile and password controls."))

if page != 48:
    raise ValueError(f"Expected 48 pages to match the contents guide, generated {page}")
c.save()
