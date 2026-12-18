"use client";

import * as React from "react";
import {
  ArrowUpRight,
  Check,
  ChevronDown,
  Circle,
  Clock3,
  FileText,
  LayoutDashboard,
  ListChecks,
  MessageSquare,
  MoreHorizontal,
  Plus,
  Settings,
  Users,
} from "lucide-react";
import "./preview.css";

type Direction = "linear" | "stripe" | "shadcn";
type Screen = "dashboard" | "brief" | "clarifications" | "planner";
type Role = "freelancer" | "client";

const directions: { id: Direction; title: string; subtitle: string; colors: string[] }[] = [
  { id: "linear", title: "A · Focused Workspace", subtitle: "Compact task lists and a quick detail drawer", colors: ["#18191f", "#f7f7f8", "#7067e8"] },
  { id: "stripe", title: "B · Client Studio", subtitle: "Spacious project cards and clear approvals", colors: ["#102b57", "#f5f8fc", "#5368e8"] },
  { id: "shadcn", title: "C · Project Ledger", subtitle: "Neutral surfaces and scan-friendly tables", colors: ["#171717", "#f5f5f5", "#18181b"] },
];

const freelancerLinks = [
  { id: "dashboard", label: "All Projects", icon: LayoutDashboard },
  { id: "request", label: "Client Request", icon: FileText },
  { id: "clarifications", label: "Clarifications", icon: MessageSquare },
  { id: "brief", label: "Project Brief", icon: FileText },
  { id: "budget", label: "Budget & Costs", icon: Circle },
  { id: "planner", label: "Project Planner", icon: ListChecks },
  { id: "group", label: "Client Collaboration", icon: Users },
];

const clientLinks = [
  { id: "dashboard", label: "Overview", icon: LayoutDashboard },
  { id: "clarifications", label: "Questions", icon: MessageSquare },
  { id: "brief", label: "Project Brief", icon: FileText },
  { id: "planner", label: "Project Progress", icon: ListChecks },
  { id: "group", label: "Project Group", icon: Users },
];

const screenOptions: { id: Screen; freelancer: string; client: string }[] = [
  { id: "dashboard", freelancer: "Dashboard", client: "Dashboard" },
  { id: "brief", freelancer: "Project Brief", client: "Project Brief" },
  { id: "clarifications", freelancer: "Clarifications", client: "Questions" },
  { id: "planner", freelancer: "Project Planner", client: "Project Progress" },
];

export default function DesignPreviewPage() {
  const [direction, setDirection] = React.useState<Direction>("linear");
  const [screen, setScreen] = React.useState<Screen>("dashboard");
  const [role, setRole] = React.useState<Role>("freelancer");
  const links = role === "freelancer" ? freelancerLinks : clientLinks;
  const title = screenOptions.find((option) => option.id === screen)?.[role] ?? "Dashboard";

  return (
    <main className="dp-page">
      <header className="dp-intro">
        <div>
          <p className="dp-eyebrow">BRIEFREADY · VISUAL CONCEPTS</p>
          <h1>Choose a direction for the workspace.</h1>
          <p className="dp-lede">Compare three designs across the dashboard, brief, clarifications, and planner.</p>
        </div>
        <p className="dp-preview-note">Sample data · try the planner task drawer</p>
      </header>

      <section className="dp-options" aria-label="Choose a design direction">
        {directions.map((item) => (
          <button
            type="button"
            className={`dp-option ${direction === item.id ? "is-selected" : ""}`}
            key={item.id}
            aria-pressed={direction === item.id}
            onClick={() => setDirection(item.id)}
          >
            <span className="dp-swatches" aria-hidden="true">
              {item.colors.map((color) => <i key={color} style={{ backgroundColor: color }} />)}
            </span>
            <span className="dp-option-copy">
              <strong>{item.title}</strong>
              <small>{item.subtitle}</small>
            </span>
            {direction === item.id && <Check className="dp-option-check" size={17} aria-hidden="true" />}
          </button>
        ))}
      </section>

      <div className="dp-preview-controls">
        <div className="dp-screen-tabs" role="tablist" aria-label="Preview screen">
          {screenOptions.map((option) => (
            <button type="button" role="tab" aria-selected={screen === option.id} key={option.id}
              className={screen === option.id ? "is-active" : ""}
              onClick={() => setScreen(option.id)}>
              {option[role]}
            </button>
          ))}
        </div>
        <div className="dp-role-switch" role="group" aria-label="Preview workspace role">
          <button type="button" className={role === "freelancer" ? "is-active" : ""}
            aria-pressed={role === "freelancer"} onClick={() => setRole("freelancer")}>Freelancer</button>
          <button type="button" className={role === "client" ? "is-active" : ""}
            aria-pressed={role === "client"} onClick={() => setRole("client")}>Client</button>
        </div>
      </div>

      <section className={`dp-app dp-${direction}`} aria-label={`${directions.find((item) => item.id === direction)?.title} design preview`}>
        <aside className="dp-sidebar">
          <div className="dp-brand">
            <span className="dp-brand-mark">B</span>
            <span>BriefReady</span>
            <button type="button" className="dp-icon-button dp-workspace-menu" aria-label="Workspace menu">
              <ChevronDown size={15} />
            </button>
          </div>
          <div className="dp-project-switch">
            <span className="dp-project-mark">L</span>
            <span><strong>Lantern Studio</strong><small>Sample project</small></span>
            <ChevronDown size={14} />
          </div>
          <nav className="dp-navigation" aria-label={`${role} project navigation`}>
            <p className="dp-nav-label">{role === "freelancer" ? "PROJECT" : "WORKSPACE"}</p>
            {links.map(({ id, label, icon: Icon }) => (
              <button type="button" key={id}
                onClick={() => setScreen(id as Screen)}
                disabled={!screenOptions.some(option => option.id === id)}
                className={`dp-nav-link ${((id === "dashboard" && screen === "dashboard") || id === screen) ? "is-active" : ""}`}>
                <Icon size={16} /><span>{label}</span>
                {id === "clarifications" && <span className="dp-nav-count">3</span>}
              </button>
            ))}
          </nav>
          <div className="dp-sidebar-bottom">
            <button type="button" className="dp-nav-link"><Settings size={16} /><span>Account settings</span></button>
            <div className="dp-profile">
              <span className="dp-avatar">KR</span>
              <span><strong>{role === "freelancer" ? "Karthik Rao" : "Avery Morgan"}</strong><small>{role === "freelancer" ? "Freelancer" : "Client"}</small></span>
              <MoreHorizontal size={16} />
            </div>
          </div>
        </aside>

        <div className="dp-workspace">
          <div className="dp-topbar">
            <div className="dp-breadcrumb"><span>{role === "freelancer" ? "Freelancer" : "Client"}</span><span>/</span><strong>{screen === "dashboard" ? "All Projects" : "Lantern Studio"}</strong></div>
            <div className="dp-top-actions">

              <button type="button" className="dp-settings-button"><Settings size={15} /><span>Settings</span></button>
              <span className="dp-avatar dp-avatar-small">{role === "freelancer" ? "KR" : "AM"}</span>
            </div>
          </div>
          <div className="dp-content">
            <div className="dp-page-heading">
              <div>
                <div className="dp-kicker">{screen === "dashboard" ? "WORKSPACE" : "LANTERN STUDIO · SAMPLE PROJECT"}</div>
                <h2>{title}</h2>
                <p>{headingDescription(screen, role)}</p>
              </div>
              <button type="button" className="dp-primary-button"><Plus size={16} />{screen === "dashboard" ? "New project" : screen === "brief" ? "Edit brief" : screen === "planner" && role === "client" ? "View details" : "Add update"}</button>
            </div>
            {screen === "dashboard" ? <DashboardScreen role={role} /> : null}
            {screen === "brief" ? <BriefScreen role={role} /> : null}
            {screen === "clarifications" ? <ClarificationsScreen role={role} /> : null}
            {screen === "planner" ? role === "client" ? <ProgressScreen /> : <PlannerScreen /> : null}
          </div>
        </div>
      </section>
      <footer className="dp-footer">
        <span>Three directions · shared project data · role-aware navigation</span>
        <span>Design references: <a href="https://linear.app/">Linear</a>, <a href="https://stripe.com/">Stripe</a>, <a href="https://ui.shadcn.com/examples/dashboard">shadcn</a>, <a href="https://stitch.withgoogle.com/">Google Stitch</a></span>
      </footer>
    </main>
  );
}

function headingDescription(screen: Screen, role: Role) {
  if (screen === "dashboard") return role === "freelancer"
    ? "A clear view of active work and the next step for each project."
    : "Your connected projects, with the latest update from each freelancer.";
  if (screen === "brief") return role === "freelancer"
    ? "Keep the agreed scope clear, current, and easy to review."
    : "Review the current scope and see how earlier revisions changed.";
  if (screen === "clarifications") return role === "freelancer"
    ? "Resolve open decisions before they become delivery surprises."
    : "See what needs your input and review your previous answers.";
  return role === "freelancer"
    ? "Plan the work in clear phases and track what is ready to ship."
    : "Follow delivery progress against the agreed project plan.";
}

function DashboardScreen({ role }: { role: Role }) {
  return (
    <>
      <div className="dp-stat-grid">
        {(role === "freelancer" ? [
          ["Active projects", "08", "2 need your attention"],
          ["Waiting on client", "03", "Questions or approvals"],
          ["Ready to deliver", "02", "All checks complete"],
        ] : [
          ["In progress", "02", "Latest update today"],
          ["Waiting on you", "01", "One question to answer"],
          ["Completed", "01", "Ready for review"],
        ]).map(([label, value, note]) => (
          <article className="dp-stat" key={label}><span>{label}</span><strong>{value}</strong><small>{note}</small></article>
        ))}
      </div>
      <div className="dp-section-head"><div><h3>{role === "freelancer" ? "Recent projects" : "Your projects"}</h3><p>Updated across your workspace</p></div><button type="button" className="dp-text-button">View all <ArrowUpRight size={14} /></button></div>
      <div className="dp-project-table">
        <div className="dp-table-head"><span>PROJECT</span><span>STATUS</span><span>PROGRESS</span><span>UPDATED</span><span /></div>
        <ProjectRow name="Lantern Studio website" initials="LS" detail={role === "freelancer" ? "Avery Morgan" : "Karthik Rao"} status={role === "freelancer" ? "In progress" : "In progress"} progress="68%" date="Today" tone="blue" />
        <ProjectRow name="Northwind booking flow" initials="NW" detail={role === "freelancer" ? "Jamie Chen" : "Karthik Rao"} status={role === "freelancer" ? "Needs reply" : "Waiting on you"} progress="42%" date="Yesterday" tone="amber" />
        <ProjectRow name="Fieldnote brand refresh" initials="FN" detail={role === "freelancer" ? "Morgan Lee" : "Karthik Rao"} status="In review" progress="91%" date="Dec 14" tone="violet" />
        <ProjectRow name="Harbor billing setup" initials="HB" detail={role === "freelancer" ? "Sam Rivera" : "Karthik Rao"} status="Complete" progress="100%" date="Dec 12" tone="green" />
      </div>
    </>
  );
}

function ProjectRow({ name, initials, detail, status, progress, date, tone }: {
  name: string; initials: string; detail: string; status: string; progress: string; date: string; tone: string;
}) {
  return <div className="dp-project-row">
    <div className="dp-project-name"><span className={`dp-mini-mark tone-${tone}`}>{initials}</span><span><strong>{name}</strong><small>{detail}</small></span></div>
    <span><i className={`dp-status-dot tone-${tone}`} />{status}</span>
    <span className="dp-progress-cell"><i><b style={{ width: progress }} /></i><small>{progress}</small></span>
    <span className="dp-date"><Clock3 size={13} />{date}</span>
    <button type="button" className="dp-icon-button" aria-label={`More options for ${name}`}><MoreHorizontal size={16} /></button>
  </div>;
}

function BriefScreen({ role }: { role: Role }) {
  return (
    <div className="dp-brief-layout">
      <article className="dp-document">
        <div className="dp-document-meta"><span className="dp-revision-tag">REVISION 04</span><span className="dp-current-tag"><i />Current revision</span><span className="dp-meta-spacer" /><button type="button" className="dp-icon-button" aria-label="More revision options"><MoreHorizontal size={16} /></button></div>
        <h3>Lantern Studio website</h3>
        <p className="dp-doc-lede">A clear, fast website that helps independent studios explain their services and receive qualified enquiries.</p>
        <div className="dp-doc-section"><h4>Project outcome</h4><p>Give visitors a concise view of the studio’s work, process, and availability. The site should make it easy to understand the offer and start a conversation.</p></div>
        <div className="dp-doc-section"><h4>Included in scope</h4><ul><li>Responsive home, services, work, and contact pages</li><li>Editable project gallery with category filters</li><li>Contact form with email confirmation</li><li>Content handover and launch checklist</li></ul></div>
        <div className="dp-doc-callout"><span><Check size={15} /></span><p><strong>Scope confirmed</strong><small>Reviewed by both sides · Dec 16</small></p></div>
      </article>
      <aside className="dp-brief-side">
        <section className="dp-side-section"><div className="dp-side-title"><h4>{role === "client" ? "Your approval" : "Client approvals"}</h4><button type="button" className="dp-text-button">Details</button></div><p className="dp-side-copy">Revision 04 is the current shared version.</p>
          <div className="dp-approval-row"><span className="dp-avatar dp-approver-avatar">AM</span><span><strong>Avery Morgan</strong><small>Client · approved Dec 16</small></span><Check className="dp-approval-check" size={16} /></div>
          {role === "freelancer" ? <div className="dp-approval-row"><span className="dp-avatar dp-approver-avatar">JL</span><span><strong>Jamie Lee</strong><small>Client · awaiting review</small></span><Clock3 className="dp-waiting-icon" size={15} /></div> : null}
          {role === "client" ? <button type="button" className="dp-primary-button dp-full-button">Review this revision</button> : null}
        </section>
        <section className="dp-side-section dp-history-section"><div className="dp-side-title"><h4>Revision history</h4><button type="button" className="dp-text-button">All revisions</button></div>
          <HistoryRow number="04" label="Current" date="Dec 16" active />
          <HistoryRow number="03" label="Approved" date="Dec 12" />
          <HistoryRow number="02" label="Changes requested" date="Dec 09" />
          {role === "freelancer" ? <button type="button" className="dp-use-revision">Use revision 03 <ArrowUpRight size={13} /></button> : <p className="dp-readonly-note">Earlier revisions are view-only.</p>}
        </section>
      </aside>
    </div>
  );
}

function HistoryRow({ number, label, date, active = false }: { number: string; label: string; date: string; active?: boolean }) {
  return <div className={`dp-history-row ${active ? "is-current" : ""}`}><span className="dp-history-number">{number}</span><span><strong>{label}</strong><small>{date}</small></span>{active ? <i /> : null}</div>;
}

function ClarificationsScreen({ role }: { role: Role }) {
  const rows = [
    { status: role === "client" ? "Your answer needed" : "Open", title: "Where should contact form enquiries go?", context: "Contact form · Asked Dec 16", answer: "Open decision · confirm the inbox before connecting the form." },
    { status: "Answered", title: "Do you have an existing brand guide?", context: "Content · Answered Dec 14", answer: "Yes. The updated brand guide is in the shared project folder." },
    { status: "Answered", title: "Who will provide the final page copy?", context: "Content · Answered Dec 12", answer: "The studio will provide reviewed copy before the build begins." },
  ];
  return (
    <div className="dp-questions">
      <div className="dp-questions-summary"><div><span className="dp-summary-count">3</span><span><strong>Project questions</strong><small>2 answered · 1 open</small></span></div><span className="dp-open-pill"><i />{role === "client" ? "1 needs your reply" : "1 needs a reply"}</span></div>
      {rows.map((row, index) => <article className={`dp-question-row ${index === 0 ? "is-open" : ""}`} key={row.title}>
        <div className="dp-question-top"><span className={`dp-question-status ${index === 0 ? "needs-answer" : ""}`}><i />{role === "client" && index === 0 ? "Your answer needed" : row.status}</span><button type="button" className="dp-icon-button" aria-label="More question options"><MoreHorizontal size={16} /></button></div>
        <h3>{row.title}</h3><p className="dp-question-context">{row.context}</p>
        {index === 0 && role === "client" ? <div className="dp-answer-composer"><span>Share your answer with the project team…</span><button type="button" className="dp-primary-button">Submit answer <ArrowUpRight size={14} /></button></div>
          : <div className="dp-answer-preview"><span className="dp-avatar dp-answer-avatar">{index === 1 ? "AM" : "JL"}</span><p>{row.answer}<small>{index === 1 ? "Avery Morgan" : "Jamie Lee"} · {index === 1 ? "Dec 14" : "Dec 12"}</small></p></div>}
        {index > 0 ? <button type="button" className="dp-history-link">View answer history <ArrowUpRight size={13} /></button> : null}
      </article>)}
      {role === "freelancer" ? <button type="button" className="dp-add-question"><Plus size={15} />Add a question</button> : null}
    </div>
  );
}

function PlannerScreen() {
  const dialog = React.useRef<HTMLDialogElement>(null);
  const [task, setTask] = React.useState<string[]>([]);
  const [completed, setCompleted] = React.useState<Record<string, boolean>>({});
  const exampleTask = task[0] === "Build responsive page layouts";
  const checklist = exampleTask ? ["Set up the shared page structure", "Check layouts at laptop and phone widths"]
    : ["Review the linked project requirement", "Check the result against the agreed brief"];
  const phases = [
    { name: "Discovery & direction", count: "2/2", tasks: [["Confirm page list and content", "Done", "100%"], ["Approve visual direction", "Done", "100%"]] },
    { name: "Design & build", count: "0/3", tasks: [["Build responsive page layouts", "In progress", "62%"], ["Connect enquiry form", "Ready", "0%"], ["Review mobile experience", "Blocked by page layouts", "0%"]] },
    { name: "Review & launch", count: "0/2", tasks: [["Client review", "Not started", "0%"], ["Content handover", "Not started", "0%"]] },
  ];
  return <div className="dp-planner-layout"><div className="dp-planner-main">
    <div className="dp-plan-summary"><div><span>PROJECT COMPLETION</span><strong>29%</strong></div><i><b style={{ width: "29%" }} /></i><small>2 of 7 tasks complete</small></div>
    {phases.map((phase, index) => <section className="dp-phase" key={phase.name}><div className="dp-phase-heading"><span className={`dp-phase-icon phase-${index}`}><Check size={14} /></span><div><h3>{phase.name}</h3><p>{phase.count} tasks complete</p></div><button type="button" className="dp-icon-button" aria-label={`More options for ${phase.name}`}><MoreHorizontal size={16} /></button></div>
      <div className="dp-task-list">{phase.tasks.map(([name, status, progress]) => <div className="dp-task-row" key={name}><span className={`dp-task-check ${status === "Done" ? "is-done" : ""}`}>{status === "Done" ? <Check size={12} /> : null}</span><button type="button" className="dp-task-copy" onClick={() => { setTask([name, status, phase.name]); dialog.current?.showModal(); }}><strong>{name}</strong>{status.startsWith("Blocked") ? <small>Depends on: responsive page layouts</small> : null}</button><span className={`dp-task-status ${status === "Done" ? "done" : status === "In progress" ? "active" : ""}`}>{status}</span><span className="dp-task-progress">{progress}</span></div>)}</div>
    </section>)}
  </div><aside className="dp-plan-aside"><section className="dp-side-section"><h4>Next milestone</h4><div className="dp-milestone-icon"><ListChecks size={17} /></div><strong>Design review</strong><p>Client review follows the responsive layout and content checks.</p><span className="dp-milestone-date"><Clock3 size={13} />Target · Jan 12</span></section><section className="dp-side-section"><h4>Project team</h4><div className="dp-team-stack"><span className="dp-avatar">KR</span><span className="dp-avatar">AM</span><span className="dp-avatar">JL</span><small>3 members</small></div><p className="dp-side-copy">Freelancer and client collaborators</p></section></aside>
    <dialog ref={dialog} className="dp-task-drawer" aria-labelledby="dp-task-title">
      <form method="dialog"><button autoFocus className="dp-settings-button">Close <span aria-hidden="true">×</span></button></form>
      <p className="dp-kicker">{task[2]}</p>
      <h3 id="dp-task-title">{task[0]}</h3>
      <p className="dp-status-label">{task[1]}</p>
      <h4>Acceptance checklist</h4>
      {checklist.map(label => {
        const key = task[0] + label;
        return <label className="dp-drawer-check" key={label}><input type="checkbox" checked={completed[key] ?? task[1] === "Done"} onChange={event => setCompleted({ ...completed, [key]: event.target.checked })} />{label}</label>;
      })}
      <h4>Linked project evidence</h4>
      <blockquote>“{exampleTask ? "We need responsive home, services, work, and contact pages." : "The website should make it easy to understand our services and send an enquiry."}”</blockquote>
      <small>Original client request · sample</small>
    </dialog>
  </div>;
}

function ProgressScreen() {
  const stages = [
    ["Discovery & direction", "Complete", "All questions resolved and scope confirmed"],
    ["Design & build", "In progress", "5 of 8 tasks complete"],
    ["Review & launch", "Up next", "Client review follows implementation"],
  ];
  return <div className="dp-progress-screen"><div className="dp-progress-overview"><div><span>OVERALL PROGRESS</span><strong>46%</strong><p>Updated today by Karthik</p></div><div className="dp-large-progress"><i><b /></i><span>5 of 11 tasks complete</span></div></div>
    {stages.map(([name, status, desc], index) => <article className="dp-progress-stage" key={name}><span className={`dp-stage-number stage-${index}`}>{index === 0 ? <Check size={15} /> : `0${index + 1}`}</span><div><div className="dp-stage-title"><h3>{name}</h3><span className={`dp-stage-status stage-status-${index}`}>{status}</span></div><p>{desc}</p></div><ArrowUpRight size={16} /></article>)}
    <p className="dp-client-readonly">Task progress is maintained by your freelancer. You can follow updates and ask questions in the project workspace.</p>
  </div>;
}
