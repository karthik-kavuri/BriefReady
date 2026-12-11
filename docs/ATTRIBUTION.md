# Contribution, AI assistance and dependencies

Team Nexus; Kavuri Karthik; solo participant. Competition: TryHackingMe Hackathon
by We Code Coders, Round 2 - The Build. No competition form was submitted by this agent.

Karthik supplied the product direction, official materials, design references,
provider account and iterative requirements, and is responsible for reviewing and
submitting the entry. Earlier code was developed with Antigravity; commit 8410587
is preserved and credited. Codex independently inspected, fixed, tested, deployed
and documented this audit pass. ChatGPT assisted the original research synthesis,
UI concepts and presentation drafting. Adaption AI assists runtime extraction.
This is substantial AI assistance, not a claim of unaided implementation.

The original proposal specified Google Gemini for AI-assisted requirement extraction.
During Round 2 development, we migrated to Adaption AI to utilize available API credits
and improve operational cost feasibility while preserving the hybrid requirement-validation
architecture and core product objectives.

GLM 5.2 was subsequently replaced with GLM 5.3 Flash on Adaption after reproducible
GLM 5.2 timeouts and the recorded five-case availability/quality evaluation.
No switch back to Gemini was made. Legacy Gemini support remains optional code.

No proprietary implementation or downloaded UI template was copied in this audit.
The interface uses handwritten components and common shadcn-style Radix/CVA patterns.
The logo was supplied by the participant. Dependencies include Next.js, React,
Tailwind, Motion, Recharts, Radix, Lucide, Tiptap, pdfmake, FastAPI, Starlette,
Pydantic, SQLAlchemy, Alembic and HTTPX. Their licenses and notices apply; package
manifests and lockfile identify actual versions. This report does not assign a new
license to the participant's repository; the owner should select one if desired.

No interviews, survey responses, independent user validation, measured time savings
or satisfaction scores were fabricated. Original proposal research is third-party
literature, not participant-run research. No commit was backdated or history rewritten.
