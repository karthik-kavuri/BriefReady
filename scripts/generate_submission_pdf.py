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
OUT=ROOT/'output/pdf/BriefReady_Round2_Submission.pdf'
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
 p=ROOT/'docs/screenshots/final-audit'/name;im=ImageReader(str(p));iw,ih=im.getSize()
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
shot('homepage-production.jpg',432,178,484,277,True)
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

page('02 / central workflow','A judge can use the product without assistance.','The initial editable brief needs no budget, answered questions or approved scope changes.')
steps=[('1','Open BriefReady','No sign-in or registration.'),('2','Paste request','Editable example or your own text.'),('3','Analyze','Adaption plus deterministic validation.'),('4','Review evidence','Original wording and classification.'),('5','Edit the brief','Unknowns: “To be confirmed”.'),('6','Review deliverables','Confirmed and proposed stay distinct.'),('7','Copy questions','Prioritized client clarification.'),('8','Refine the agreement','Replies, scope, costs and versions.')]
for i,(n,t,b) in enumerate(steps):
 x=44+(i%4)*222;y=180+(i//4)*143
 rect(x,y,206,124);text(x+14,y+12,178,n,23,TEAL,True);text(x+14,y+47,178,t,15,INK,True);text(x+14,y+75,178,b,12,MUTED,maxh=42)
text(44,474,872,'Every chart uses actual project data. Estimates remain editable and never silently redefine confirmed scope.',11,MUTED)
end()

page('03 / genuine production evidence','Confirmed facts stay next to their source.','Fresh anonymous workspace; real Adaption GLM 5.3 Flash analysis of the clothing scenario.')
shot('request-production.jpg',44,175,872,292,region=(215,340,620,255))
text(44,476,872,'Observed: budget INR 40,000; product browsing and orders confirmed; payments excluded; Razorpay and admin conditional. Screenshot cropped to fit.',10,MUTED,maxh=25)
end()

page('04 / actual implemented solution','The draft is immediately editable and shareable.','Copy the brief or checklist, edit individual fields or rich text, then download a proposal-style PDF.')
shot('brief-production.jpg',44,174,655,298,region=(215,160,870,430))
shot('brief-phone-production.jpg',721,174,129,298,False)
text(44,479,872,'Genuine production captures. Left: working draft after client replies. Right: responsive phone-width brief. Unknown decisions remain explicit.',10,MUTED,maxh=22)
end()

page('05 / architecture','Keep the hybrid validation architecture.','Vercel frontend · Railway API · SQLite persistent volume · server-only Adaption credentials')
nodes=[(44,181,260,80,'BROWSER / NEXT.JS','React, TypeScript, Tailwind'),(350,181,260,80,'FASTAPI WORKSPACE','Typed API and owner checks'),(656,181,260,80,'SQLITE /data','11 tables, immutable snapshots'),(350,322,260,100,'RULES + ADAPTION','GLM 5.3 Flash, structured JSON'),(656,322,260,100,'EVIDENCE GATES','Schema, exact quote, meaning, modifiers')]
for x,y,w,h,t,b in nodes:
 rect(x,y,w,h);text(x+15,y+13,w-30,t,13,TEAL,True);text(x+15,y+42,w-30,b,12,MUTED,maxh=h-46)
for x1,y1,x2,y2 in [(304,222,350,222),(610,222,656,222),(480,261,480,322),(610,372,656,372),(788,322,788,261)]:
 c.setStrokeColor(HexColor(BLUE));c.setLineWidth(2);c.line(x1,H-y1,x2,H-y2)
text(44,324,260,'Same-origin /api proxy<br/><br/>HttpOnly anonymous cookie<br/>Server-enforced project isolation<br/>No client API keys',13,maxh=145)
text(350,452,566,'AI proposes findings; validation decides what can enter the review. Provider failure discloses rules fallback. Approved history is never rewritten by a new reply.',13,MUTED,maxh=44)
end()

page('06 / three original innovations','Three connected improvements, each demonstrable.','Implemented in Round 2; no planned feature is presented as completed.')
card(44,179,278,275,'1  Evidence-Locked<br/>Adaptive Clarification','Extract → verify source offsets → check relevant words and modifiers → classify → prioritize questions → match evidence-backed client answers.<br/><br/>Valid quotes alone cannot establish an unrelated feature.')
card(341,179,278,275,'2  Version-Aware<br/>Scope Intelligence','Client response → conflict/change proposals → independent Yes/No/Later → working-state update → history with cost deltas → immutable approved versions.<br/><br/>No silent budget overwrite.')
card(638,179,278,275,'3  Intelligent<br/>Budget Optimization','Editable estimates → reserve essentials → maximize optional priority with dynamic programming → explain trade-off → manual approval.<br/><br/>A stale pricing revision cannot be applied.')
text(44,475,872,'Meaning validation is conservative and lexical. These safeguards are bounded engineering checks, not a proof of general natural-language entailment.',11,MUTED,maxh=22)
end()

page('07 / response and scope intelligence','A changed budget is a decision, not an overwrite.','The production clothing workflow processed all three supplied client replies.')
shot('conflict-production.jpg',44,174,872,288,region=(215,338,620,195))
text(44,475,872,'INR 40,000 and INR 35,000 keep their own supporting quotes. Google login and live tracking require independent decisions. Later explicit pages answer the page-list question.',11,MUTED,maxh=30)
end()

page('08 / immutable history','The approved past stays unchanged.','Production comparison: saved budget INR 40,000 versus current INR 35,000, with later page additions.')
shot('versions-production.jpg',44,174,872,294,region=(228,245,654,255))
text(44,478,872,'Approval in this test was explicitly recorded as an audit fixture. BriefReady does not contact the client or independently verify their approval.',11,MUTED,maxh=22)
end()

page('09 / algorithm and financial correctness','Priority-based 0/1 knapsack, with human approval.','Integer paise avoids floating-point totals; essentials are never removed automatically.')
text(44,181,505,'Reserve essential cost E. Capacity C = budget - E.<br/><br/><b>D_i(v) = min(D_(i-1)(v), D_(i-1)(v-v_i) + c_i)</b><br/><br/>D_i(v) is the minimum cost to achieve priority v with the first i optional items. Choose the highest priority that fits C.<br/><br/>Tie-break: lower cost, then fewer features, then alphabetical names. At most 60 optional features; priorities 1–5.',17,maxh=273)
card(584,179,332,128,'1,000 / 1,000','Seeded random small problems matched exhaustive independent-feature solutions.')
card(584,326,332,138,'O(nV) DP states','V ≤ 5n. Bitmask/tie comparisons add implementation overhead. Dependency adjustment is post-DP, not a globally constrained optimum.')
text(44,464,505,'Zero-cost options work at zero budget. Recommendations need approval; prices are editable estimates, not verified market quotes.',12,MUTED,maxh=34)
end()

page('10 / measured testing','Report the measurements, not the targets.','Final independent test results; mocked failures and live provider evaluation are separate evidence.')
results=[('164 / 164','Backend tests; 21 added regressions'),('30 / 30','Authored focal classification labels'),('27 / 27','Exact live-output quotations verified'),('40 / 40','Page/viewport cases without overflow')]
for i,(n,label) in enumerate(results):
 x=44+i*222;rect(x,179,206,104);text(x+14,194,178,n,27,TEAL,True);text(x+14,237,178,label,12,MUTED,maxh=36)
lat=[('Minimal',3.711),('ML tool',5.333),('Clothing',8.183),('Injection',1.453),('Learning',6.126)]
for i,(label,val) in enumerate(lat):
 y=313+i*27;text(44,y,100,label,11,MUTED);rect(153,y,250*val/8.183,14,'#8CACE1',4);text(416,y,100,f'{val:.3f} s',11)
text(555,308,361,'<b>5/5 genuine Adaption calls succeeded.</b><br/>Median 5.333 s · worst 8.183 s.<br/><br/>GLM 5.2 had timed out, including a 75.80-second production request. GLM 5.3 Flash was selected after live checks on the same provider.',14,maxh=151)
text(44,468,872,'Full precision, recall, F1 and full classification accuracy remain unverified. No complete independent ground truth or human usability study is claimed.',12,MUTED,maxh=33)
end()

page('11 / security and accessibility','Protect private work and disclose the boundaries.','No login does not mean shared data: ownership is enforced on every project and child endpoint.')
card(44,178,423,260,'Privacy and production','Backend-only provider key; ignored .env; HttpOnly/SameSite cookie; Secure in production; input limits; safe rendering; masked prompt-control sentences; 404 for foreign resources.<br/><br/>Same persistent Railway volume retained. A pre-deploy fixture survived. Current npm and pip-audit scans: zero known vulnerabilities.')
card(493,178,423,260,'Accessibility and honest limits','Keyboard commands, skip link, labeled editing controls, Radix dialogs, reduced motion and responsive layouts are implemented.<br/><br/>Full WCAG/assistive-device and physical-phone validation remain pending. Anonymous cookie recovery, distributed limits, load testing and disaster recovery are not yet demonstrated.')
text(44,462,872,'A limited common-key-pattern scan found no matches across nine baseline commits. This is not a guarantee that every possible secret format is absent.',12,MUTED,maxh=33)
end()

page('12 / changes from the proposal','Finish Round 2, with the changes explained.','The core objective and existing working architecture were preserved.')
bullet(44,180,872,[
 '<b>Provider migration:</b> The original proposal specified Google Gemini for AI-assisted requirement extraction. During Round 2 development, we migrated to Adaption AI to utilize available API credits and improve operational cost feasibility while preserving the hybrid requirement-validation architecture and core product objectives.',
 '<b>Model selection:</b> GLM 5.2 → GLM 5.3 Flash within Adaption after reproduced timeouts and the recorded five-case sample. No universal speed or accuracy guarantee.',
 '<b>Completed earlier:</b> budget optimization moved from the original Round 3 plan into Round 2. Rich-text editing, immutable versions and direct proposal-style PDF download also work.',
 '<b>Preserved:</b> light Bento design, animations, anonymous isolation, existing records and the public deployment URL.'
],14,18)
end()

page('13 / meaningful Round 3 additions','Three future additions beyond the current build.','These are proposed work, not features silently added during the final audit.')
card(44,180,278,266,'1  Dependency<br/>intelligence','Interactive graphs, prerequisite and incompatibility detection, and downstream scope-impact explanations.<br/><br/>Extend the existing post-DP helper into user-authored dependency intelligence.')
card(341,180,278,266,'2  Acceptance and<br/>test traceability','Link requirements to deliverables, proposed measurable acceptance criteria and verification tests.<br/><br/>AI suggestions stay visibly proposed until the client confirms them.')
card(638,180,278,266,'3  Scope and budget<br/>scenario simulator','Save and compare alternative scopes, budgets and dependency-aware selections.<br/><br/>Explore options without modifying the current working agreement.')
end()

page('14 / contribution and integrity','Solo participant, with significant AI assistance.','Team Nexus · Kavuri Karthik · No competition form was submitted automatically.')
text(44,181,420,'<b>Karthik</b><br/>Product direction, supplied evaluation materials, iterative requirements and design/provider decisions. Responsible for review and submission.<br/><br/><b>Antigravity + Codex + ChatGPT</b><br/>Substantial coding, audit, testing, research synthesis, UI concepts and documentation assistance. Genuine commit history retained; no backdating.',15,maxh=270)
text(500,181,416,'<b>Runtime assistance</b><br/>Adaption GLM 5.3 Flash proposes extraction; deterministic validation and human decisions control the working agreement.<br/><br/><b>Reused components</b><br/>Next.js, React, Tailwind, Radix/CVA patterns, Motion, Recharts, Lucide, Tiptap, pdfmake, FastAPI, SQLAlchemy, Pydantic and Alembic. Their licenses apply; no proprietary template was copied.',15,maxh=270)
text(44,467,872,'No fabricated interviews, feedback, screenshots, benchmark scores or time-saving claims. Formal human feedback and complete F1 evaluation remain pending.',12,MUTED,maxh=34)
end()

page('15 / readiness and links','Ready for the demonstrated Round 2 workflow.','Strict engineering estimate: 94/100. This is not a judge score or guarantee of qualification.')
marks=[('Core workflow',29,30),('Technical depth',22,25),('Progress',19,20),('Original improvements',15,15),('Usability',9,10)]
for i,(label,v,total) in enumerate(marks):
 y=184+i*43;text(44,y,220,label,15,INK,True);rect(267,y+3,190*v/total,13,'#80B8AA',4);text(476,y,80,f'{v}/{total}',15,TEAL,True)
text(584,182,332,'Deductions: limited domain recall in fallback; no complete independent F1 benchmark; single-instance operational limits; no formal human study or full physical-device/accessibility audit.',15,maxh=163)
text(44,414,872,'All 18 acceptance gates and specific evidence are documented in docs/FINAL_AUDIT.md. No demonstrated workflow blocker remains; the disclosed limitations still apply.',13,MUTED,maxh=45)
link(44,472,420,'WORKING PROJECT: briefready-workspace.vercel.app','https://briefready-workspace.vercel.app/')
link(493,472,423,'SOURCE: github.com/karthik-kavuri/BriefReady','https://github.com/karthik-kavuri/BriefReady')
end()

page('16 / references and supporting material','Trace the claims to their evidence.','Research inherited from the proposal was checked against the primary sources during this audit.')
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
text(44,463,872,'Evidence files: docs/final-audit/live-adaption.json · optimizer.json · responsive.json · production-verification.json. Genuine screenshots: docs/screenshots/final-audit/.',11,MUTED,maxh=34)
end()
c.save()
(ROOT/'docs/BriefReady_Round2_Review.pdf').write_bytes(OUT.read_bytes())
print(f'{page_no} pages -> {OUT}')
