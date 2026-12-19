"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import React from "react";
import { CircleCheck, CornerUpLeft, MoreHorizontal, Send, Users, X } from "lucide-react";
import { Button, Input, Textarea } from "@/components/ui/primitives";
import { EmptyState, SearchField } from "@/components/bits";
import { call, Feedback, GroupMember, Panel, useAction, useResource } from "./shared";
import { PersonalChangeCard, type PersonalChange } from "./reversals";

type GroupInfo =
  | { created: false; suggested_name: string }
  | { created: true; name: string; description: string; actor_id: string; count: number; members: GroupMember[] };
type Reaction = { emoji: string; count: number; mine: boolean };
type ReplyTarget = { id: string; name: string; body: string };
type Note = {
  id: string; actor_id: string; name: string; role: string; body: string; created_at: string;
  reply_to?: ReplyTarget | null; reactions?: Reaction[]; system?: boolean; edited?: boolean;
};
type Event = { id: string; actor_id: string; name: string; role: string; description: string; entity_id: string;
  kind: string; created_at: string; comment_count: number; revision_id?: string };
type Page<T> = { items: T[]; before: string | null };

const date = (text: string) => new Date(text).toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" });
// The project owner is shown as "Admin" in member lists; chat and activity
// headers show only the name so no role badge is attached to messages.
const roleLabel = (role: string) => (/^project owner$/i.test(role.trim()) ? "Admin" : role);
const reactionEmojis = ["👍", "❤️", "😂", "😮", "🙏"];
const ROUTINE_ACTIVITY_KINDS = new Set([
  "group_created", "member_added", "member_joined", "member_updated",
  "member_password", "member_rotate", "member_suspend", "member_restore",
  "member_remove", "member_left", "message_sent", "suggestion_reviewed",
]);

export function GroupWorkspace({ api, root, owner, parts, permissions, children }: {
  api: string; root: string; owner: boolean; parts: string[]; permissions?: string[]; children?: React.ReactNode;
}) {
  const [memberSearch, setMemberSearch] = React.useState("");
  const group = useResource<GroupInfo>(`${api}/group`);
  const can = (permission: string) => owner || permissions?.includes(permission);
  const groupAccess = can("chat") || can("activity") || can("comment") || can("reversal");
  const current = parts[0] || (can("chat") ? "chat" : can("activity") ? "activity" : "mine");
  const links = [
    { id: "chat", label: "Group Chat", allowed: can("chat") },
    { id: "activity", label: "Group Activity", allowed: can("activity") },
    { id: "mine", label: "My Activity", allowed: groupAccess },
    { id: "members", label: "Members", allowed: groupAccess },
  ];
  const info = group.data;
  if (!info) return <Panel title="Client Collaboration"><Feedback error={group.error} busy={!group.error} /></Panel>;
  if (!info.created) return owner
    ? <GroupSetup api={api} root={root} suggestedName={info.suggested_name} reload={group.load} />
    : <Panel title="Project group" intro="Your freelancer hasn’t created the group yet." />;
  if (children) return <>{children}</>;
  return <section className={`br-collab-panel br-group-panel${owner ? "" : " br-client-group-panel"}`}>
    <div className="br-group-surface">
      <header className="br-group-header">
        <span className="br-person-avatar"><Users size={21} aria-hidden /></span>
        <div className="min-w-0 flex-1"><h1 className="break-words text-2xl font-semibold tracking-tight">{info.name} Group</h1>
          <p className="mt-1 text-sm text-muted">{info.count} active {info.count === 1 ? "member" : "members"} · Project discussion</p>
          {info.description && <p className="mt-1 whitespace-pre-wrap break-words text-sm text-muted">{info.description}</p>}</div>
      </header>
      <nav className="br-tabs" aria-label="Group views">{links.filter(x => x.allowed).map(link =>
        <Link key={link.id} aria-current={current === link.id ? "page" : undefined} href={`${root}/${link.id}`}>
          <span>{link.label}</span>
        </Link>)}</nav>
      <Feedback error={group.error} />
      {current === "chat" && can("chat") && <Chat api={api} actor={info.actor_id} />}
      {current === "activity" && can("activity") && <Activity api={api} actor={info.actor_id}
        root={root} owner={owner} mine={false} canRevert={!!can("reversal")} canComment={!!can("comment")} activityId={parts[1]} />}
      {current === "mine" && groupAccess && <Activity api={api} actor={info.actor_id}
        root={root} owner={owner} mine canRevert={!!can("reversal")} canComment={!!can("comment")} activityId={parts[1]} />}
      {current === "members" && <div className="br-group-members-view space-y-3">
        <SearchField value={memberSearch} onChange={setMemberSearch} placeholder="Search group members" />
        <div className="br-group-members">{info.members.filter(row =>
          `${row.name} ${roleLabel(row.role)}`.toLocaleLowerCase().includes(memberSearch.trim().toLocaleLowerCase())).map(row => {
          const details = <><span className="br-person-avatar">{row.name.slice(0, 2).toUpperCase()}</span><strong>{row.name}</strong><span className="text-sm text-muted">{roleLabel(row.role)}</span></>;
          return owner && row.id !== info.actor_id
            ? <Link key={row.id} className="br-group-member-row" href={`${root}/members/${row.id}`}>{details}</Link>
            : <div key={row.id} className="br-group-member-row">{details}</div>;
        })}
        {!info.members.some(row => `${row.name} ${roleLabel(row.role)}`.toLocaleLowerCase().includes(memberSearch.trim().toLocaleLowerCase())) &&
          <EmptyState icon={CircleCheck} title="No members match that search" description="Try another name or role." />}
        {owner && <Link className="br-solid-link" href={`${root}/members/new`}>Add member</Link>}</div>
      </div>}
    </div>
  </section>;
}

function GroupSetup({ api, root, suggestedName, reload }: {
  api: string; root: string; suggestedName: string; reload: () => Promise<void>;
}) {
  const router = useRouter();
  const action = useAction();
  const [name, setName] = React.useState(suggestedName);
  const [description, setDescription] = React.useState("");
  return <Panel title="Create project group" intro="Give stakeholders a shared place for project messages and activity. You can add members after creating the group.">
    <form className="br-sheet br-form br-group-setup-form" onSubmit={event => {
      event.preventDefault();
      void action.run(async () => {
        await call(`${api}/group`, "POST", { name, description });
        router.replace(`${root}/members`);
        await reload();
      });
    }}>
      <div className="br-member-identity">
        <span className="br-person-avatar"><Users size={21} aria-hidden /></span>
        <div><strong className="break-all">{name.trim() || "New group"}</strong><p className="text-sm text-muted">You · Admin</p></div>
      </div>
      <div className="br-group-setup-fields">
        <label>Group name<Input value={name} onChange={event => setName(event.target.value)} required maxLength={200} /></label>
        <label>Description <span className="text-muted">(optional)</span>
          <Textarea value={description} onChange={event => setDescription(event.target.value)} rows={3} maxLength={500} />
        </label>
      </div>
      <Feedback busy={action.busy} error={action.error} />
      <div className="br-actions"><Button type="submit" variant="primary" disabled={action.busy || !name.trim()}>Create group</Button></div>
    </form>
  </Panel>;
}

function Chat({ api, actor }: { api: string; actor: string }) {
  const [query, setQuery] = React.useState("");
  const [body, setBody] = React.useState("");
  const [older, setOlder] = React.useState<Note[]>([]);
  const [cursor, setCursor] = React.useState<string>();
  const [replyingTo, setReplyingTo] = React.useState<Note | null>(null);
  const [reactionOverrides, setReactionOverrides] = React.useState<Record<string, Reaction[]>>({});
  const pendingId = React.useRef<string | undefined>(undefined);
  const action = useAction();
  const resource = useResource<Page<Note>>(`${api}/messages?q=${encodeURIComponent(query)}`);
  const { setError: setReadError } = action;
  React.useEffect(() => {
    if (!resource.data) return;
    void call(`${api}/read-state`, "POST", { stream: "chat" })
      .catch(error => setReadError(error instanceof Error ? error.message : "Could not update unread messages."));
  }, [api, resource.data, setReadError]);
  const items = [...older, ...resource.data?.items ?? []].filter((row, i, all) => all.findIndex(item => item.id === row.id) === i);
  const next = cursor ?? resource.data?.before;
  const viewport = React.useRef<HTMLDivElement>(null);
  const composer = React.useRef<HTMLTextAreaElement>(null);
  const stickToLatest = React.useRef(false);
  const latest = items.at(-1)?.id;
  React.useEffect(() => {
    if (viewport.current && stickToLatest.current) viewport.current.scrollTop = viewport.current.scrollHeight;
  }, [latest]);
  const beginReply = (note: Note, button: HTMLButtonElement) => {
    setReplyingTo(note);
    pendingId.current = undefined;
    button.closest("details")?.removeAttribute("open");
    requestAnimationFrame(() => composer.current?.focus());
  };
  const toggleReaction = (note: Note, emoji: string, button: HTMLButtonElement) => {
    button.closest("details")?.removeAttribute("open");
    void action.run(async () => {
      const result = await call<{ reactions: Reaction[] }>(`${api}/messages/${note.id}/reactions`, "POST", { emoji });
      setReactionOverrides(current => ({ ...current, [note.id]: result.reactions }));
    });
  };
  return <div className="br-chat-layout">
    <Input className="br-chat-search" aria-label="Search messages" value={query} onChange={e => {
      stickToLatest.current = false; setQuery(e.target.value); setOlder([]); setCursor(undefined);
    }} placeholder="Search group messages" />
    <div className={`br-chat-window space-y-3${resource.data && !items.length ? " br-chat-window-empty" : ""}`} ref={viewport} aria-label="Group conversation" tabIndex={0}
      onScroll={e => { const view = e.currentTarget; stickToLatest.current = view.scrollHeight - view.scrollTop - view.clientHeight < 90; }}>
      {next && <Button variant="secondary" onClick={() => action.run(async () => {
        const page = await call<Page<Note>>(`${api}/messages?before=${next}&q=${encodeURIComponent(query)}`);
        const before = viewport.current?.scrollHeight ?? 0;
        stickToLatest.current = false;
        setOlder([...page.items, ...older]); setCursor(page.before ?? "");
        requestAnimationFrame(() => { if (viewport.current) viewport.current.scrollTop += viewport.current.scrollHeight - before; });
      })}>Load earlier messages</Button>}
      {resource.data && !items.length && <p className="text-sm text-muted">No messages in this view.</p>}
      {items.map((note, index) => <React.Fragment key={note.id}>
        {(index === 0 || new Date(note.created_at).toDateString() !== new Date(items[index - 1].created_at).toDateString()) &&
          <p className="text-center text-xs text-muted">{new Date(note.created_at).toLocaleDateString(undefined, { dateStyle: "long" })}</p>}
        {note.system ? (
          <article className="br-message" data-system="true">
            <p>{note.body}</p>
          </article>
        ) : (
          <article className="br-message" data-mine={note.actor_id === actor}>
            <div className="br-message-meta flex flex-wrap items-center gap-2 text-xs">
              <span className="rounded-full bg-white px-2 py-1">{note.name.slice(0, 1)}</span>
              <strong>{note.name}</strong>
              <details className="br-message-actions">
                <summary aria-label={`Message options from ${note.name}`}><MoreHorizontal size={18} aria-hidden /></summary>
                <div className="br-message-menu">
                  <button type="button" onClick={e => beginReply(note, e.currentTarget)}><CornerUpLeft size={15} aria-hidden />Reply</button>
                  <div className="br-message-reaction-options" role="group" aria-label="React to message">
                    {reactionEmojis.map(emoji => <button key={emoji} type="button" aria-label={`React with ${emoji}`}
                      onClick={e => toggleReaction(note, emoji, e.currentTarget)}>{emoji}</button>)}
                  </div>
                </div>
              </details>
            </div>
            {note.reply_to && <blockquote className="br-message-reply">
              <strong>Replying to {note.reply_to.name}</strong><p>{note.reply_to.body}</p>
            </blockquote>}
            <p className="mt-1 whitespace-pre-wrap text-sm">{note.body}</p><time className="text-xs text-muted">{date(note.created_at)}</time>
            {!!(reactionOverrides[note.id] ?? note.reactions ?? []).length && <div className="br-message-reactions" aria-label="Message reactions">
              {(reactionOverrides[note.id] ?? note.reactions ?? []).map(reaction => <button key={reaction.emoji} type="button"
                aria-pressed={reaction.mine} aria-label={`${reaction.emoji}, ${reaction.count} reactions`}
                onClick={e => toggleReaction(note, reaction.emoji, e.currentTarget)}>
                <span>{reaction.emoji}</span><span>{reaction.count}</span>
              </button>)}
            </div>}
          </article>
        )}
      </React.Fragment>)}
    </div>
    <form className="br-chat-composer" onSubmit={e => { e.preventDefault(); if (!body.trim()) return;
      void action.run(async () => {
        pendingId.current ??= crypto.randomUUID();
        await call(`${api}/messages`, "POST", { body, request_id: pendingId.current, reply_to_id: replyingTo?.id ?? null });
        pendingId.current = undefined; stickToLatest.current = true; setBody(""); setReplyingTo(null); await resource.load();
      });
    }}>
      {replyingTo && <div className="br-message-reply-preview">
        <div><strong>Replying to {replyingTo.name}</strong><p>{replyingTo.body}</p></div>
        <button type="button" aria-label="Cancel reply" onClick={() => setReplyingTo(null)}><X size={17} aria-hidden /></button>
      </div>}
      <Textarea ref={composer} id="message" aria-label="Message to the project group" placeholder="Message the group..." value={body} maxLength={6000} rows={1} onChange={e => { pendingId.current = undefined; setBody(e.target.value); }} />
      <Button type="submit" variant="primary" disabled={action.busy || !body.trim()}><Send size={15} aria-hidden /> Send</Button>
    </form>
    <Feedback error={action.error || resource.error} busy={action.busy || (!resource.data && !resource.error)} />
  </div>;
}

interface Findings { findings: { title: string; kind: string; description: string; quote: string; evidence?: { source_id: string; quote: string; author: string }[] }[]; scope_proposals?: string[] }
function Analysis({ result }: { result?: Findings }) {
  if (!result) return null;
  return <div className="br-sheet space-y-2" role="status">
    <h3 className="font-semibold">Discussion findings</h3>
    {!!result.scope_proposals?.length && <p className="text-sm">New scope proposals are available in Clarifications → Response History.</p>}
    {result.findings.length === 0 && <p className="text-sm text-muted">No supported decisions were found.</p>}
    {result.findings.map((finding, i) => <div key={i} className="border-t border-line pt-2 text-sm">
      <strong>{finding.title}</strong><p>{finding.description}</p>{finding.evidence?.length ? finding.evidence.map(item => <blockquote key={item.source_id} className="mt-1 text-muted">{item.author} · “{item.quote}”</blockquote>) :
        <blockquote className="mt-1 text-muted">“{finding.quote}”</blockquote>}
    </div>)}
  </div>;
}

export function Activity({ api, actor, root, owner, canComment, mine, activityId, canRevert = false }: {
  api: string; actor: string; root: string; owner: boolean; canComment: boolean; mine: boolean; activityId?: string; canRevert?: boolean;
}) {
  const [search, setSearch] = React.useState("");
  const personal = useResource<{ items: PersonalChange[] }>(
    mine && canRevert ? `${api}/changes?q=${encodeURIComponent(search)}` : null);
  const [kind, setKind] = React.useState("");
  const url = `${api}/activity?mine=${mine}&kind=${encodeURIComponent(kind)}&q=${encodeURIComponent(search)}`;
  const resource = useResource<Page<Event>>(url);
  const [older, setOlder] = React.useState<Event[]>([]);
  const [cursor, setCursor] = React.useState<string>();
  const action = useAction();
  const { setError: setReadError } = action;
  React.useEffect(() => {
    if (mine || !resource.data) return;
    void call(`${api}/read-state`, "POST", { stream: "activity" })
      .catch(error => setReadError(error instanceof Error ? error.message : "Could not update unread activity."));
  }, [api, mine, resource.data, setReadError]);
  const events = [...resource.data?.items ?? [], ...older]
    .filter((row, i, all) => all.findIndex(item => item.id === row.id) === i)
    .filter(row => !ROUTINE_ACTIVITY_KINDS.has(row.kind) && !row.kind.startsWith("suggestion_"));
  const next = cursor ?? resource.data?.before;
  const projectRoot = root.replace(/\/group$/, "");
  const answerHistoryHref = (row: PersonalChange) => {
    if (!row.question_id) return undefined;
    return owner ? `${projectRoot}/history/answers/${row.question_id}` : `${projectRoot}/questions/history/${row.question_id}`;
  };
  return <div className="br-group-activity space-y-4">
    {mine && owner && <Link className="plan-link" href={root.replace(/\/group$/, "/history")}>View project changes and reversals</Link>}
    <SearchField value={search} onChange={value => {
      setSearch(value); setOlder([]); setCursor(undefined);
    }} placeholder={mine ? "Search my activity and changes" : "Search group activity"} />
    {personal.data?.items.map(row => <PersonalChangeCard key={row.id} change={row}
      answerHistoryHref={answerHistoryHref(row)} />)}
    {personal.data && !personal.data.items.length && search.trim() &&
      <p className="text-sm text-muted">No personal changes match that search.</p>}
    {!mine && <label className="flex flex-wrap items-center gap-2 text-sm">Activity type
      <select className="min-h-11 rounded-lg border border-line bg-white px-3" value={kind}
        onChange={e => { setKind(e.target.value); setOlder([]); setCursor(undefined); }}>
        <option value="">All activity</option><option value="answer_submitted">Clarifications</option>
        <option value="scope_submitted">Scope requests</option><option value="scope_decided">Scope decisions</option>
        <option value="brief_shared">Brief sharing updates</option><option value="approval_submitted">Client brief approvals</option>
        <option value="revision_submitted">Brief revisions</option>
        <option value="task_progress">Progress</option><option value="budget_updated">Shared budget updates</option>
        <option value="personal_change_reverted">Personal reversals</option><option value="project_restored">Version restorations</option>
      </select>
    </label>}
    {resource.data && !events.length && <p className="text-sm text-muted">{search.trim() ? "No activity matches that search." : "No activity in this view."}</p>}
    {events.map(event => <article id={`activity-${event.id}`} key={event.id} className="br-sheet br-activity-event">
      <p className="text-sm"><span aria-hidden className="br-activity-avatar">{event.name.slice(0, 1)}</span><strong>{event.name}</strong> <span className="text-muted">{date(event.created_at)}</span></p>
      <p className="mt-2 text-sm">{event.description}</p>
      {event.revision_id && owner && <div className="br-actions text-sm">
        <Link href={`${root.replace(/\/group$/, "")}/history/${event.revision_id}`}>View Change</Link>
      </div>}
      <Thread api={api} event={event} actor={actor} owner={owner} allow={canComment} initial={activityId === event.id} />
    </article>)}
    {next && <Button variant="secondary" onClick={() => action.run(async () => {
      const page = await call<Page<Event>>(`${url}&before=${next}`);
      setOlder([...older, ...page.items]); setCursor(page.before ?? "");
    })}>Load more activity</Button>}
    <Feedback error={action.error || resource.error || personal.error}
      busy={action.busy || (!resource.data && !resource.error)
        || (mine && canRevert && !personal.data && !personal.error)} />
  </div>;
}

export function Thread({ api, event, actor, owner, allow, initial = false }: {
  api: string; event: Pick<Event, "id" | "comment_count">; actor: string; owner: boolean; allow: boolean; initial?: boolean;
}) {
  const [open, setOpen] = React.useState(initial);
  const [body, setBody] = React.useState("");
  const [editing, setEditing] = React.useState("");
  const [selected, setSelected] = React.useState<string[]>([]);
  const [result, setResult] = React.useState<Findings>();
  const action = useAction();
  const path = `${api}/activity/${event.id}/comments`;
  const notes = useResource<Page<Note>>(open ? path : null);
  return <div className="mt-2">
    <Button variant="ghost" aria-expanded={open} onClick={() => setOpen(!open)}>{open ? "Hide discussion" : `Discussion (${event.comment_count})`}</Button>
    {open && <div className="space-y-3 border-l-2 border-line pl-3">
      {notes.data?.items.map(note => <div key={note.id} className="rounded-lg bg-raised p-3">
        <p className="text-xs"><strong>{note.name}</strong> · {date(note.created_at)}{note.edited ? " · Edited" : ""}</p>
        <p className="whitespace-pre-wrap break-words text-sm">{note.body}</p>
        {allow && note.actor_id === actor && <div className="br-actions">
          <Button variant="ghost" onClick={() => { setEditing(note.id); setBody(note.body); }}>Edit comment</Button>
          <Button variant="ghost" onClick={() => action.run(async () => { await call(`${path}/${note.id}`, "DELETE"); await notes.load(); })}>Delete comment</Button>
        </div>}
        {owner && <label className="flex min-h-8 items-center gap-1 text-xs"><input type="checkbox" checked={selected.includes(note.id)} onChange={e =>
          setSelected(e.target.checked ? [...selected, note.id] : selected.filter(id => id !== note.id))} />Select for analysis</label>}
      </div>)}
      {allow && <form className="space-y-2" onSubmit={e => { e.preventDefault(); void action.run(async () => {
        await call(editing ? `${path}/${editing}` : path, editing ? "PATCH" : "POST", { body }); setBody(""); setEditing(""); await notes.load();
      }); }}><Textarea aria-label={editing ? "Edit comment" : "Write a comment"} value={body} rows={2} onChange={e => setBody(e.target.value)} />
        <Button type="submit" variant="primary" disabled={action.busy || !body.trim()}>{editing ? "Save comment" : "Send comment"}</Button>
        {editing && <Button type="button" variant="ghost" onClick={() => { setBody(""); setEditing(""); }}>Cancel edit</Button>}
      </form>}
      {owner && !!selected.length && <Button variant="secondary" disabled={action.busy} onClick={() => action.run(async () => {
        setResult(await call(`${api}/analyze`, "POST", { comments: selected }));
      })}>Analyze selected comments</Button>}
      <Feedback error={action.error || notes.error} busy={action.busy || (!notes.data && !notes.error)} /><Analysis result={result} />
    </div>}
  </div>;
}
