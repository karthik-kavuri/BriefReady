"""Build the illustrated Round 2 submission from genuine audit evidence."""
from pathlib import Path
from xml.sax.saxutils import escape
import json
from reportlab.pdfgen import canvas
from reportlab.lib.colors import HexColor, Color
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Paragraph
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.utils import ImageReader

ROOT=Path(__file__).resolve().parent.parent
OUT=ROOT/'output/pdf/BriefReady_Round2_Final_Clear_Screenshots.pdf'
OUT.parent.mkdir(parents=True,exist_ok=True)
for name,file in [('Arial','Arial.ttf'),('Arial-Bold','Arial Bold.ttf')]:
    pdfmetrics.registerFont(TTFont(name,'/System/Library/Fonts/Supplemental/'+file))
W,H=960,540
INK='#253047';MUTED='#5D687B';TEAL='#167579';BLUE='#617DCE';LINE='#DFE5EF';BG='#F4F6FA'
c=canvas.Canvas(str(OUT),pagesize=(W,H),pageCompression=1)
c.setTitle('BriefReady - Round 2 Submission | Team Nexus')
c.setAuthor('Kavuri Karthik - Team Nexus; significant AI assistance disclosed')
page_no=0

def rect(x,y,w,h,fill=BG,r=12,stroke=None):
 c.setFillColor(HexColor(fill));c.setStrokeColor(HexColor(stroke or fill));c.roundRect(x,H-y-h,w,h,r,fill=1,stroke=bool(stroke))
def text(x,y,w,t,size=14,color=INK,bold=False,maxh=None):
 style=ParagraphStyle('p',fontName='Arial-Bold' if bold else 'Arial',fontSize=size,leading=size*1.36,textColor=HexColor(color),spaceAfter=0)
 p=Paragraph(t,style);pw,ph=p.wrap(w,H)
 if maxh is not None and ph>maxh:raise ValueError(f'Page {page_no} text overflows: {ph} > {maxh}: {t[:60]}')
 p.drawOn(c,x,H-y-ph);return ph

def line(x,y,w,color=LINE):
 c.setStrokeColor(HexColor(color));c.setLineWidth(.8);c.line(x,H-y,x+w,H-y)
def page(kicker,title,subtitle=''):
 global page_no
 page_no+=1;c.setFillColor(HexColor('#FFFFFF'));c.rect(0,0,W,H,fill=1,stroke=0)
 text(44,22,700,'BRIEFREADY  /  TEAM NEXUS',10,TEAL,True)
 text(44,57,872,kicker.upper(),10,BLUE,True)
 text(44,80,872,title,29,INK,True,maxh=80)
 if subtitle:text(44,123,872,subtitle,12,MUTED,maxh=48)
 line(44,504,872);text(44,515,790,'ROUND 2 - THE BUILD  |  KAVURI KARTHIK  |  11 DECEMBER 2026',8,MUTED)
 text(876,514,40,f'{page_no:02}',9,TEAL,True)

def end():c.showPage()
def bullet(x,y,w,items,size=14,gap=12):
 for item in items:
  text(x,y,10,'•',size,TEAL,True);used=text(x+18,y,w-18,item,size,maxh=120);y+=used+gap
 return y

def card(x,y,w,h,title,body,accent=TEAL):
 rect(x,y,w,h,BG);text(x+18,y+17,w-36,title,17,accent,True,maxh=54);text(x+18,y+65,w-36,body,13,maxh=h-80)

def shot(name,x,y,w,h,crop=False,region=None):
 p=ROOT/'docs/screenshots/final-corrections'/name;im=ImageReader(str(p));iw,ih=im.getSize()
 c.saveState();clip=c.beginPath();clip.roundRect(x,H-y-h,w,h,8);c.clipPath(clip,stroke=0,fill=0)
 if region:
  rx,ry,rw,rh=region;scale=min(w/rw,h/rh);dw,dh=iw*scale,ih*scale
  region_clip=c.beginPath();region_clip.rect(x+(w-rw*scale)/2,H-y-rh*scale,rw*scale,rh*scale);c.clipPath(region_clip,stroke=0,fill=0)
  c.drawImage(im,x+(w-rw*scale)/2-rx*scale,H-y-dh+ry*scale,width=dw,height=dh,mask='auto')
 else:
  scale=w/iw if crop else min(w/iw,h/ih);dw,dh=iw*scale,ih*scale
  c.drawImage(im,x+(w-dw)/2,H-y-dh,width=dw,height=dh,mask='auto')
 c.restoreState();c.setStrokeColor(HexColor(LINE));c.roundRect(x,H-y-h,w,h,8,fill=0,stroke=1)
def link(x,y,w,label,url):
 h=text(x,y,w,label,10,TEAL);c.linkURL(url,(x,H-y-h,x+w,H-y),relative=0,thickness=0)

page('Round 2 submission','Clear scope starts with the client’s words.','BriefReady - Project Brief Review · TryHackingMe Hackathon by We Code Coders')
text(44,187,360,'Paste a request.<br/>Review the evidence.<br/>Share an editable brief.',27,TEAL,True,maxh=145)
text(44,325,350,'Team Nexus<br/><b>Kavuri Karthik</b> · Solo participant<br/>No login. No API-key entry for judges.',15,maxh=90)
shot('homepage.jpg',432,178,484,277)
link(44,453,405,'OPEN THE LIVE APPLICATION','https://briefready-workspace.vercel.app/')
link(477,467,439,'PUBLIC SOURCE REPOSITORY','https://github.com/karthik-kavuri/BriefReady')
end()


page('01 / problem and research','Vague wording creates different expectations.','Freelancers, small agencies and clients need an agreed scope before implementation.')
card(44,180,278,185,'“Modern website quickly”','Pages, content, features, deadline and acceptance criteria are unresolved. BriefReady keeps these decisions visible.')
card(341,180,278,185,'19 of 24 practitioners','Franch et al. (2023), 12 Swedish IT companies: ambiguity, incompleteness or inconsistency mentioned. Context: software requirements practice.')
card(638,180,278,185,'37% named scope creep','Squarespace Circle 2026: 1,034 designers, over 20 countries. Third-party, double-opt-in survey; not representative of all freelancers.')
text(44,389,872,'NaPiRE also analyzed requirements problems across 228 companies in ten countries. These inherited proposal sources motivate the problem; they do not validate BriefReady’s product outcomes.',13,MUTED,maxh=55)
link(44,455,280,'Franch et al. - primary paper','https://link.springer.com/article/10.1007/s00766-023-00399-7')
link(341,455,280,'NaPiRE - primary paper','https://link.springer.com/article/10.1007/s10664-016-9451-7')
link(638,455,278,'Squarespace Circle - report and method','https://pros.squarespace.com/web-design-industry-report')
end()


page('02 / central workflow','From a client message to an editable agreement.','Freelancers clarify scope; small agencies align delivery; clients review what is agreed and unresolved.')
steps=[('1','Open BriefReady','No sign-in or registration.'),('2','Paste request','Editable example or your own text.'),('3','Analyze','Adaption plus deterministic validation.'),('4','Review evidence','Original wording and classification.'),('5','Edit the brief','Unknowns: “To be confirmed”.'),('6','Review deliverables','Confirmed and proposed stay distinct.'),('7','Copy questions','Prioritized client clarification.'),('8','Refine the agreement','Replies, scope, costs and versions.')]
for i,(n,t,b) in enumerate(steps):
 x=44+(i%4)*222;y=180+(i//4)*143
 rect(x,y,206,124);text(x+14,y+12,178,n,23,TEAL,True);text(x+14,y+47,178,t,15,INK,True);text(x+14,y+75,178,b,12,MUTED,maxh=42)
text(44,474,872,'The initial brief needs no budget or completed answers. Users can edit and copy the brief, checklist and questions.',11,MUTED)
end()


page('03 / client input and classification','“Modern” and “quickly” are questions, not facts.','Actual production run of the official example; Adaption gemma-4-26b-a4b-it, 11 December 2026.')
text(44,178,388,'<b>Original request</b><br/>“Build a modern website quickly.”',20,TEAL,maxh=90)
text(44,263,388,'<b>Confirmed:</b> website development.<br/><br/><b>Unclear:</b> “modern” needs design references; “quickly” needs an exact deadline.<br/><br/><b>Missing:</b> page requirements, content ownership, hosting and acceptance criteria; the run also flags budget and definition of done.',15,maxh=205)
shot('official-request-desktop.jpg',460,174,456,294,region=(695,412,545,375))
text(44,478,872,'Real result: 1 Confirmed, 2 Unclear, 6 Missing. Missing decisions have no supporting quotation because the client did not state them.',10,MUTED,maxh=23)
end()


page('04 / evidence-locked adaptive clarification','Confirmed facts stay next to their source.','Innovation 1: exact quotations, source offsets and modifier checks bind findings to the original message.')
shot('request-evidence.jpg',44,175,872,292)
text(44,476,872,'Observed: budget INR 40,000; product browsing and orders confirmed; payments excluded; Razorpay and admin conditional. Historical GLM 5.3 Flash capture; no results are fabricated.',10,MUTED,maxh=25)
end()


page('05 / editable project brief','The draft is immediately editable and shareable.','Copy the brief or checklist, edit individual fields or rich text, then download a proposal-style PDF.')
shot('brief-desktop-full.jpg',44,174,630,298,region=(316,399,740,285))
shot('brief-phone-full.jpg',696,174,220,298,region=(16,110,358,500))
text(44,479,872,'Genuine production captures. Left: working draft after client replies. Right: responsive phone-width brief. Unknown decisions remain explicit.',10,MUTED,maxh=22)
end()


page('06 / deliverables and prioritized clarification','Review, edit and copy the next decisions.','Real application results: questions from the official example; deliverables from the clothing workflow.')
text(44,173,510,'Clarification questions · ranked 1–5',16,TEAL,True)
text(596,173,320,'Editable deliverables checklist',16,TEAL,True)
shot('official-questions-desktop.jpg',44,205,520,253,region=(288,520,952,463))
shot('clothing-brief-full.jpg',596,205,320,253,region=(305,1555,602,477))
text(44,470,520,'Edit wording or priority, hide/delete questions, and copy unanswered questions. Client replies retain their evidence.',10,MUTED,maxh=29)
text(596,470,320,'Confirmed and proposed items stay distinct. Ticking records delivery, not scope approval.',10,MUTED,maxh=29)
end()


page('07 / response and scope intelligence','A changed budget is a decision, not an overwrite.','Innovation 2 - Version-Aware Scope Intelligence: evidence-backed replies, conflicts and independent change proposals.')
shot('budget-conflict.jpg',44,174,872,288)
text(44,475,872,'Both amounts keep their quotes. Add/remove proposals need Yes, No or Review later. Response History preserves messages, decisions and applied cost deltas.',11,MUTED,maxh=30)
end()


page('08 / additional capability: scope negotiation','Editable estimates support the brief, not define it.','Innovation 3: Intelligent Budget Optimization. Confirmed requirements and optional pricing selections remain distinct.')
shot('clothing-costs-full.jpg',44,174,872,131,region=(288,280,952,143))
text(44,321,510,'<b>Reserve essential cost E; capacity C = budget - E.</b><br/><br/><b>D_i(v) = min(D_(i-1)(v), D_(i-1)(v-v_i) + c_i)</b><br/><br/>D_i(v): minimum cost for priority v using i optional items. Choose the highest priority that fits C. Tie-break: lower cost → fewer items → alphabetical. Up to 60 optional items, priorities 1–5.',12,maxh=153)
text(584,321,332,'<b>1,000 / 1,000</b> seeded small problems matched exhaustive independent-feature solutions.<br/><br/><b>O(nV)</b> DP states; V ≤ 5n. Bitmask/tie comparisons add overhead. Dependency adjustment is post-DP, not a globally constrained optimum.',12,maxh=153)
text(44,479,872,'Actual estimate, not a market quote. Prices are editable; recommendations require approval. Zero-cost options work at zero budget.',10,MUTED,maxh=21)
end()


page('09 / approved brief versions','The approved past stays unchanged.','Production comparison: saved budget INR 40,000 versus current INR 35,000, with later page additions.')
shot('version-comparison-full.jpg',44,174,872,294,region=(316,352,808,254))
text(44,478,872,'Approval in this test was explicitly recorded as an audit fixture. BriefReady does not contact the client or independently verify their approval.',11,MUTED,maxh=22)
end()


page('10 / technical architecture and implementation','The implemented hybrid validation architecture.','Vercel frontend · Railway API · SQLite persistent volume · server-only Adaption credentials')
nodes=[(44,181,260,80,'BROWSER / NEXT.JS','React, TypeScript, Tailwind'),(350,181,260,80,'FASTAPI WORKSPACE','Typed API and owner checks'),(656,181,260,80,'SQLITE /data','11 tables, immutable snapshots'),(350,322,260,100,'RULES + ADAPTION','Gemma 4 26B A4B IT, structured JSON'),(656,322,260,100,'EVIDENCE GATES','Schema, exact quote, meaning, modifiers')]
for x,y,w,h,t,b in nodes:
 rect(x,y,w,h);text(x+15,y+13,w-30,t,13,TEAL,True);text(x+15,y+42,w-30,b,12,MUTED,maxh=h-46)
for x1,y1,x2,y2 in [(304,222,350,222),(610,222,656,222),(480,261,480,322),(610,372,656,372),(788,322,788,261)]:
 c.setStrokeColor(HexColor(BLUE));c.setLineWidth(2);c.line(x1,H-y1,x2,H-y2)
text(44,324,260,'Same-origin /api proxy<br/><br/>HttpOnly anonymous cookie<br/>Server-enforced project isolation<br/>No client API keys',13,maxh=145)
text(350,452,566,'AI proposes findings; validation decides what can enter the review. Provider failure discloses rules fallback. Approved history is never rewritten by a new reply.',13,MUTED,maxh=44)
end()


page('11 / testing and reliability','Report the measurements, not the targets.','164 backend tests passed again after the model change; historical GLM and current Gemma evidence stay separate.')
results=[('164 / 164','Backend tests; 21 added regressions'),('30 / 30','Authored focal classification labels'),('27 / 27','Exact live-output quotations verified'),('40 / 40','Page/viewport cases without overflow')]
for i,(n,label) in enumerate(results):
 x=44+i*222;rect(x,179,206,104);text(x+14,194,178,n,27,TEAL,True);text(x+14,237,178,label,12,MUTED,maxh=36)
lat=[('Minimal',3.711),('ML tool',5.333),('Clothing',8.183),('Injection',1.453),('Learning',6.126)]
for i,(label,val) in enumerate(lat):
 y=313+i*27;text(44,y,100,label,11,MUTED);rect(153,y,250*val/8.183,14,'#8CACE1',4);text(416,y,100,f'{val:.3f} s',11)
text(555,303,361,'<b>Historical GLM 5.3 Flash sample</b><br/>5/5 calls; median 5.333 s, worst 8.183 s. Chart and 27/27 quotes refer to this sample.<br/><br/><b>Current production: Gemma 4 26B A4B IT</b><br/>After reproduced GLM timeouts: 5/5 direct pipeline checks, 2.60–5.12 s; 3/3 public-site checks, 2.18–3.58 s. Separate samples, not a controlled speed comparison.',12,maxh=159)
text(44,468,872,'Full precision, recall, F1 and full classification accuracy remain unverified. No complete independent ground truth or human usability study is claimed.',12,MUTED,maxh=33)
end()


page('12 / completed features and links','The official brief-review workflow is implemented.','Round 2 is the first functional product implementation and deployment. Round 1 was a conceptual proposal.')
card(44,178,423,251,'CORE BRIEF REVIEW','Paste and preserve the original request.<br/>Extract features, deliverables and constraints.<br/>Separate Confirmed / Unclear / Missing.<br/>Keep exact quotes for stated information.<br/>Flag vague, conditional and excluded wording.<br/>Edit/copy the brief and deliverables checklist.<br/>Keep unresolved facts “To be confirmed”.<br/>Edit, prioritize and copy clarification questions.')
card(493,178,423,251,'SUPPORTING WORKSPACE','Process replies with evidence-backed answers.<br/>Resolve conflicts explicitly.<br/>Decide each scope proposal separately.<br/>Retain response and change history.<br/>Edit estimates; approve budget recommendations.<br/>Approve, compare and restore brief versions.<br/>Download proposal-style PDFs.<br/>Use responsive layouts and isolated guest projects.')
text(44,443,872,'Verified tests and known limitations are documented in the repository; no self-awarded judging score is claimed.',12,MUTED,maxh=25)
link(44,478,420,'LIVE PROJECT: briefready-workspace.vercel.app','https://briefready-workspace.vercel.app/')
link(493,478,423,'SOURCE: github.com/karthik-kavuri/BriefReady','https://github.com/karthik-kavuri/BriefReady')
end()


page('13 / changes from the Round 1 concept','Finish Round 2, with the changes explained.','Round 1 proposed the concept; Round 2 implemented and deployed the first working product.')
bullet(44,180,872,[
 '<b>Provider migration:</b> The original proposal specified Google Gemini for AI-assisted requirement extraction. During Round 2 development, we migrated to Adaption AI to utilize available API credits and improve operational cost feasibility while preserving the hybrid requirement-validation architecture and core product objectives.',
 '<b>Model selection:</b> GLM 5.2 → GLM 5.3 Flash → Gemma 4 26B A4B IT after reproduced provider timeouts. Current Gemma checks and historical GLM measurements are recorded separately; no universal accuracy or uptime guarantee.',
 '<b>Completed earlier:</b> budget optimization moved from the original Round 3 plan into Round 2. Rich-text editing, immutable versions and direct proposal-style PDF download also work.',
 '<b>Preserved:</b> light Bento design, animations, anonymous isolation, existing records and the public deployment URL.'
],14,18)
end()


def roadmap_card(x,y,w,h,title,body):
 rect(x,y,w,h,BG)
 text(x+18,y+17,w-36,title,14,TEAL,True,maxh=66)
 text(x+18,y+96,w-36,body,12,maxh=h-110)

page('14 / planned Round 3 improvements','Three finalized additions for the final round.','Planned functionality only. These capabilities are not implemented in the current Round 2 product.')
roadmap_card(44,180,278,282,'1  AI-Powered Project<br/>Planner and Progress Tracker','Generate development roadmaps, phases, tasks, subtasks and interactive checklists.<br/><br/>Support task editing, drag-and-drop reordering, prioritization and progress tracking.<br/><br/>No automated development-time estimation.')
roadmap_card(341,180,278,282,'2  Secure User Authentication<br/>and Persistent Cloud Workspace','Introduce login, signup and account-based database storage.<br/><br/>Support cross-device project access and persistent project progress.<br/><br/>Preserve guest access to the core workflow.')
roadmap_card(638,180,278,282,'3  AI-Assisted Client<br/>Collaboration Portal','Secure shareable project links, direct client responses, brief review and approval.<br/><br/>AI suggests contextual answers, alternatives and simple explanations for relevant questions.<br/><br/>Suggestions stay unconfirmed until explicitly accepted by the client.')
text(44,479,872,'These three additions match the finalized Round 3 submission plan. Current guest access remains available.',11,MUTED,maxh=21)
end()


page('15 / responsible design and accessibility','Protect private work and disclose the boundaries.','No login does not mean shared data: ownership is enforced on every project and child endpoint.')
card(44,178,423,260,'Privacy and production','Backend-only provider key; ignored .env; HttpOnly/SameSite cookie; Secure in production; input limits; safe rendering; masked prompt-control sentences; 404 for foreign resources.<br/><br/>Same persistent Railway volume retained. A pre-deploy fixture survived. The recorded final-audit npm and pip scans found zero known vulnerabilities at that time.')
card(493,178,423,260,'Accessibility and honest limits','Keyboard commands, skip link, labeled editing controls, Radix dialogs, reduced motion and responsive layouts are implemented.<br/><br/>Full WCAG/assistive-device and physical-phone validation remain pending. Anonymous cookie recovery, distributed limits, load testing and disaster recovery are not yet demonstrated.')
text(44,462,872,'A limited common-key-pattern scan found no matches across nine baseline commits. This is not a guarantee that every possible secret format is absent.',12,MUTED,maxh=33)
end()


page('16 / contribution and integrity','Solo participant, with significant AI assistance.','Team Nexus · Kavuri Karthik · Round 1 concept → first functional Round 2 implementation.')
text(44,181,420,'<b>Karthik</b><br/>Product direction, supplied evaluation materials, iterative requirements and design/provider decisions. Responsible for review and submission.<br/><br/><b>Antigravity + Codex + ChatGPT</b><br/>Substantial coding, audit, testing, research synthesis, UI concepts and documentation assistance. Genuine commit history retained; no backdating.',15,maxh=270)
text(500,181,416,'<b>Runtime assistance</b><br/>Adaption gemma-4-26b-a4b-it currently proposes extraction; deterministic validation and human decisions control the working agreement.<br/><br/><b>Reused components</b><br/>Next.js, React, Tailwind, Radix/CVA patterns, Motion, Recharts, Lucide, Tiptap, pdfmake, FastAPI, SQLAlchemy, Pydantic and Alembic. Their licenses apply; no proprietary template was copied.',15,maxh=270)
text(44,467,872,'No fabricated interviews, feedback, screenshots, benchmark scores or time-saving claims. Formal human feedback and complete F1 evaluation remain pending.',12,MUTED,maxh=34)
end()


page('17 / references and supporting material','Trace the claims to their evidence.','Research inherited from the proposal was checked against the primary sources during this audit.')
refs=[
 ('Franch et al. (2023). The state-of-practice in requirements specification.','https://link.springer.com/article/10.1007/s00766-023-00399-7'),
 ('Méndez Fernández et al. (2017). Naming the pain in requirements engineering.','https://link.springer.com/article/10.1007/s10664-016-9451-7'),
 ('Squarespace Circle (2026). State of the Web Design Industry; survey methodology.','https://pros.squarespace.com/web-design-industry-report'),
 ('Adaption API: official chat completion endpoint and structured response format.','https://docs.adaptionlabs.ai/api/resources/chat/subresources/completions/methods/create'),
 ('Public source, setup, complete feature checklist, API and final audit.','https://github.com/karthik-kavuri/BriefReady'),
 ('Live application: no sign-in or API-key entry required.','https://briefready-workspace.vercel.app/')]
y=181
for label,url in refs:
 used=text(44,y,872,label,14,INK,True);link(44,y+used+2,872,escape(url),url);y+=used+25
text(44,463,872,'Evidence files: docs/final-audit/live-adaption.json · optimizer.json · responsive.json · ai-reliability-fix.json. Genuine captures: docs/screenshots/final-corrections/ and final-audit/.',11,MUTED,maxh=34)
end()

c.save()
# Keep existing submission filenames stable. Prior versions are backed up before editing.
for target in [ROOT/'output/pdf/BriefReady_Round2_Submission.pdf', ROOT/'docs/BriefReady_Round2_Review.pdf']:
 target.write_bytes(OUT.read_bytes())
print(f'{page_no} pages -> {OUT}')
