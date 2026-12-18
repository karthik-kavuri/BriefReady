"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import React from "react";
import { ArrowRight, Check, Eye, KeyRound, LockKeyhole, RefreshCw, Shield, Users } from "lucide-react";
import { Button, Input } from "@/components/ui/primitives";
import { call, Feedback, GroupMember, Panel, SecretInput, useAction, useResource } from "./shared";

type Config = { members: GroupMember[]; project_name?: string; permissions: Record<string, string>; dependencies: Record<string, string> };
type Secrets = { token: string; password: string };

export function Members({ project, root, parts }: { project: string; root: string; parts: string[] }) {
  const path = `/projects/${project}/members`;
  const config = useResource<Config>(path);
  if (parts[1] === "new") return <MemberEditor path={path} root={root} config={config.data} />;
  if (parts[1]) return <MemberDetail path={path} root={root} id={parts[1]} action={parts[2]} config={config.data} />;
  return null;
}

function SecretCard({ secrets }: { secrets: Secrets }) {
  const [copied, setCopied] = React.useState("");
  const action = useAction();
  const copy = (value: string, label: string) => action.run(async () => { await navigator.clipboard.writeText(value); setCopied(label); });
  return <div className="br-member-secret-card">
    <div className="br-member-secret-grid">
      <div className="br-member-secret-item">
        <label>Access token<Input readOnly value={secrets.token} autoComplete="off" /></label>
        <Button variant="secondary" type="button" onClick={() => copy(secrets.token, "Token copied.")}>Copy token</Button>
      </div>
      <div className="br-member-secret-item">
        <SecretInput name="Assigned password" value={secrets.password} readOnly />
        <div className="br-actions">
          <Button variant="secondary" type="button" onClick={() => copy(secrets.password, "Password copied.")}>Copy password</Button>
          <Button variant="secondary" type="button" onClick={() => copy(`Access token: ${secrets.token}\nPassword: ${secrets.password}`, "Both credentials copied.")}>Copy both</Button>
        </div>
      </div>
    </div>
    <Feedback error={action.error} saved={copied} />
  </div>;
}

const permissionGroups = [
  ["Questions", {
    answer: "View shared project questions and submit answers that update the project immediately."
  }],
  ["Project progress", {
    progress: "View overall progress and implementation phases.",
    tasks: "View authorized implementation tasks and their status."
  }],
  ["Project group", {
    chat: "Participate in group chat and propose changes.",
    activity: "Browse shared actions and decisions in the group.",
    comment: "Comment on group activity."
  }],
  ["Brief review and approval", {
    brief: "Read the project brief shared with this member.",
    approve: "Submit approval for a shared brief version.",
    request_revision: "Ask the freelancer to revise a shared brief."
  }]
] as const;

const accessPresets = [
  { label: "Viewer + chat", permissions: ["brief", "progress", "chat"] },
  { label: "Collaborator", permissions: ["answer", "brief", "progress", "tasks", "chat", "activity", "comment"] }
];

function PermissionFields({ config, selected, update }: { config?: Config; selected: string[]; update: (next: string[]) => void }) {
  return <section className="space-y-3" aria-labelledby="permission-heading">
    <div className="flex flex-wrap items-center justify-between gap-2">
      <h2 id="permission-heading" className="font-semibold">Project permissions</h2>
      <div className="flex flex-wrap gap-2" aria-label="Permission presets">{accessPresets.map(preset => <Button
        key={preset.label} type="button" variant="secondary"
        aria-pressed={preset.permissions.length === selected.length && preset.permissions.every(permission => selected.includes(permission))}
        onClick={() => update(preset.permissions)}>{preset.label}</Button>)}</div>
    </div>
    <div className="br-permission-grid">{permissionGroups.map(([group, explanations]) =>
      <fieldset key={group} className="br-permission-set"><legend>{group}</legend>
        {Object.entries(explanations).map(([key, description]) => {
          const label = config?.permissions[key];
          if (!label) return null;
          const required = config.dependencies[key];
          const blocked = !!required && !selected.includes(required);
          return <label key={key} className="br-permission-control">
            <input type="checkbox" checked={selected.includes(key)} disabled={blocked}
              onChange={e => update(e.target.checked ? [...selected, key] :
                selected.filter(value => value !== key && config.dependencies[value] !== key))} />
            <span><strong>{label}</strong><small>{description}</small>
              {blocked && <small>Requires {config.permissions[required]?.toLowerCase()}.</small>}</span>
          </label>;
        })}
      </fieldset>)}</div>
  </section>;
}

function MemberEditor({ path, root, config, member }: { path: string; root: string; config?: Config; member?: GroupMember }) {
  const router = useRouter();
  const [name, setName] = React.useState(member?.name ?? "");
  const [role, setRole] = React.useState(member?.role ?? "");
  const [permissions, setPermissions] = React.useState(member?.permissions ?? accessPresets[0].permissions);
  const [step, setStep] = React.useState(1);
  const [password, setPassword] = React.useState("");
  const [confirmation, setConfirmation] = React.useState("");
  const [secrets, setSecrets] = React.useState<Secrets>();
  const action = useAction();
  const back = `${root}/members`;
  return <div className="br-member-editor-panel"><Panel title={member ? "Member permissions" : step === 1 ? "Add group member" : step === 2 ? "Set member credentials" : "Share credentials"}
    back={member ? `${back}/${member.id}` : back} intro={member ? undefined : config?.project_name}>
    {!member && <ol className="br-member-steps" aria-label="Member setup">
      {["Details & permissions", "Password", "Share credentials"].map((label, i) =>
        <li key={label} aria-current={step === i + 1 ? "step" : undefined} data-complete={step > i + 1}>
          <span aria-hidden>{step > i + 1 ? <Check size={14} /> : i + 1}</span>{label}
        </li>)}
    </ol>}
    <form className="br-sheet br-form br-member-form" onSubmit={event => { event.preventDefault(); void action.run(async () => {
      if (step === 1 && !member) { setStep(2); return; }
      if (member) {
        await call(`${path}/${member.id}`, "PATCH", { name, role, permissions });
        router.push(`${back}/${member.id}`); return;
      }
      if (password !== confirmation) { action.setError("Passwords must match."); return; }
      const result = await call<{ credentials: Secrets }>(path, "POST", { name, role, permissions, password });
      setSecrets(result.credentials); setPassword(""); setConfirmation(""); setStep(3);
    }); }}>
      {step === 1 && <>
        <div className="br-member-fields">
          <label>Client name<Input value={name} required maxLength={200} onChange={e => setName(e.target.value)} /></label>
          <label>Role or designation<Input value={role} maxLength={120} onChange={e => setRole(e.target.value)} /></label>
        </div>
        <PermissionFields config={config} selected={permissions} update={setPermissions} />
      </>}
      {step === 2 && <><MemberIdentity name={name} role={role} project={config?.project_name} /><SecretInput name="Password" value={password} onChange={setPassword} minimum={10} />
        <SecretInput name="Confirm password" value={confirmation} onChange={setConfirmation} minimum={10} />
        <p className="text-sm text-muted">Use at least 10 characters.</p>
        {confirmation && password !== confirmation && <p role="status" className="text-sm text-danger">Passwords must match.</p>}</>}
      {step === 3 && secrets && <><MemberIdentity name={name} role={role} project={config?.project_name} /><SecretCard secrets={secrets} /></>}
      <Feedback error={action.error} busy={action.busy} />
      <div className="br-actions">
        {step === 2 && <Button type="button" variant="ghost" onClick={() => setStep(1)}>Back</Button>}
        {step === 3 ? <Link className="br-solid-link" href={back}>Finish setup</Link> :
          <><Link href={back}>Cancel</Link><Button variant="primary" type="submit" disabled={action.busy || !config || (step === 2 && (password.length < 10 || password !== confirmation))}>{member ? "Save member" : step === 1 ? "Continue" : "Generate credentials"}</Button></>}
      </div>
    </form>
  </Panel></div>;
}

function MemberIdentity({ name, role, project }: { name: string; role: string; project?: string }) {
  return <div className="br-member-identity"><span className="br-person-avatar">{name.trim().slice(0, 2).toUpperCase()}</span>
    <div><strong>{name}</strong><p className="text-sm text-muted">{[role || "Client", project].filter(Boolean).join(" · ")}</p></div></div>;
}

function MemberDetail({ path, root, id, action: operation, config }: { path: string; root: string; id: string; action?: string; config?: Config }) {
  const router = useRouter();
  const resource = useResource<GroupMember>(`${path}/${id}`);
  const action = useAction();
  const [secrets, setSecrets] = React.useState<Secrets>();
  const [ownerPassword, setOwnerPassword] = React.useState("");
  const [password, setPassword] = React.useState("");
  const [confirmation, setConfirmation] = React.useState("");
  const member = resource.data;
  const back = `${root}/members`;
  const directory = back;
  const credentialsPage = `${back}/${id}/credentials`;
  if (!member) return <Panel title="Member details" back={directory}><Feedback busy={!resource.error} error={resource.error} /></Panel>;
  if (operation === "edit") return <MemberEditor key={member.id} path={path} root={root} config={config} member={member} />;
  if ((operation === "password" || operation === "rotate") && member.status !== "removed") {
    const changingPassword = operation === "password";
    const title = changingPassword ? "Change password" : "Regenerate access token";
    const consequence = changingPassword
      ? "The new password replaces the current password and invalidates the member’s active project session. Share it so they can reconnect."
      : "The new token replaces the current token and invalidates the member’s active project session. Share it so they can reconnect.";
    const passwordMismatch = confirmation.length > 0 && password !== confirmation;
    const passwordReady = password.length >= 10 && password === confirmation;
    return <div className="br-member-credential-panel"><Panel title={title} back={credentialsPage}
      intro={`Update sign-in details for ${member.name}.`}>
      {secrets ? <section className="br-sheet br-member-credential-result" role="status">
        <div className="br-member-credential-success"><Check size={19} aria-hidden="true" />
          <div><h2>{changingPassword ? "Password updated" : "Access token regenerated"}</h2>
            <p>Share the credentials below with the member using a secure channel.</p></div>
        </div>
        <SecretCard secrets={secrets} />
        <Link className="br-solid-link" href={credentialsPage}>Back to credential options</Link>
      </section> : <form className="br-member-credential-flow" onSubmit={e => { e.preventDefault(); void action.run(async () => {
        if (changingPassword && password !== confirmation) { action.setError("Passwords must match."); return; }
        const response = await call<{ credentials: Secrets | null }>(`${path}/${id}/access`, "POST", { action: operation, password });
        setPassword(""); setConfirmation("");
        if (response.credentials) setSecrets(response.credentials);
        else router.push(credentialsPage);
      }); }}>
        <div className="br-member-credential-identity"><MemberIdentity name={member.name} role={member.role} project={config?.project_name} /></div>
        <section className="br-sheet br-member-credential-change">
          <div className="br-member-credential-impact" data-kind={operation}>
            {changingPassword ? <LockKeyhole size={20} aria-hidden="true" /> : <RefreshCw size={20} aria-hidden="true" />}
            <div><h2>What changes</h2><p>{consequence}</p></div>
          </div>
          {changingPassword && <div className="br-member-password-fields">
            <SecretInput name="New password" value={password} onChange={setPassword} minimum={10} />
            <SecretInput name="Confirm new password" value={confirmation} onChange={setConfirmation} minimum={10} />
            <p className="br-member-password-hint">Use at least 10 characters. Choose a password the member does not use elsewhere.</p>
            {passwordMismatch && <p role="status" className="text-sm text-danger">The passwords do not match.</p>}
          </div>}
          <Feedback busy={action.busy} error={action.error} />
          <div className="br-actions"><Link href={credentialsPage}>Cancel</Link>
            <Button type="submit" variant="primary" disabled={action.busy || (changingPassword && !passwordReady)}>
              {changingPassword ? "Update password" : "Regenerate token"}
            </Button>
          </div>
        </section>
      </form>}
    </Panel></div>;
  }
  if (operation && ["remove", "suspend", "restore"].includes(operation)) {
    const titles: Record<string, string> = { remove: "Remove member", suspend: "Suspend access", restore: "Restore access" };
    const consequences: Record<string, string> = {
      suspend: "This member loses project access until you restore it.",
      restore: "This member can reconnect with their assigned credentials.",
      remove: "This member loses project access. Previous contributions stay in project history.",
    };
    return <Panel title={titles[operation]} back={`${back}/${id}`} intro={consequences[operation]}>
      <form className="br-sheet br-form" onSubmit={e => { e.preventDefault(); void action.run(async () => {
        const response = await call<{ credentials: Secrets | null }>(`${path}/${id}/access`, "POST", { action: operation, password });
        if (response.credentials) setSecrets(response.credentials);
        else router.push(operation === "remove" ? directory : `${back}/${id}`);
      }); }}>
        <Feedback busy={action.busy} error={action.error} />
        <div className="br-actions"><Link href={`${back}/${id}`}>Cancel</Link>
          <Button type="submit" variant={operation === "remove" ? "danger" : "primary"} disabled={action.busy}>{titles[operation]}</Button></div>
      </form>
    </Panel>;
  }
  if (operation === "credentials" && member.status !== "removed") return <div className="br-member-credential-panel"><Panel
    title="Access credentials" back={`${back}/${id}`}
    intro={`Manage sign-in details for ${member.name}. Credentials are only shown when you choose to reveal them.`}>
    <div className="br-member-credential-layout">
      <div className="br-member-credential-identity">
        <MemberIdentity name={member.name} role={member.role} project={config?.project_name} />
        <span className="br-member-status" data-status={member.status}>{member.status}</span>
      </div>
      <div className="br-member-credential-options">
        <section className="br-sheet br-member-credential-option">
          <span className="br-member-credential-icon"><Eye size={19} aria-hidden="true" /></span>
          <div><h2>View assigned credentials</h2><p>Reveal or copy the current token and password.</p></div>
          {member.reauthentication && !secrets && <SecretInput name="Freelancer password" value={ownerPassword} onChange={setOwnerPassword} />}
          <Button variant="primary" disabled={action.busy || (!!member.reauthentication && !secrets && !ownerPassword)}
            onClick={() => action.run(async () => {
              if (secrets) { setSecrets(undefined); return; }
              setSecrets(await call<Secrets>(`${path}/${id}/credentials`, "POST", { owner_password: ownerPassword }));
              setOwnerPassword("");
            })}>{secrets ? "Hide credentials" : "Reveal credentials"}</Button>
        </section>
        <Link className="br-sheet br-member-credential-option br-member-credential-link" href={`${back}/${id}/password`}>
          <span className="br-member-credential-icon"><LockKeyhole size={19} aria-hidden="true" /></span>
          <div><h2>Change password</h2><p>Set a new password and require the member to reconnect.</p></div>
          <span className="br-member-credential-link-action">Change password <ArrowRight size={15} aria-hidden="true" /></span>
        </Link>
        <Link className="br-sheet br-member-credential-option br-member-credential-link" href={`${back}/${id}/rotate`}>
          <span className="br-member-credential-icon"><RefreshCw size={19} aria-hidden="true" /></span>
          <div><h2>Regenerate access token</h2><p>Replace the current token and require the member to reconnect.</p></div>
          <span className="br-member-credential-link-action">Regenerate token <ArrowRight size={15} aria-hidden="true" /></span>
        </Link>
      </div>
      {secrets && <section className="br-sheet br-member-credential-reveal" aria-labelledby="revealed-credentials-title">
        <div><h2 id="revealed-credentials-title">Assigned credentials</h2>
          <p className="text-sm text-muted">Copy and share these securely. Hide them when you are finished.</p></div>
        <SecretCard secrets={secrets} />
      </section>}
      <Feedback error={action.error} busy={action.busy} />
    </div>
  </Panel></div>;
  return <Panel title={member.name} back={directory} intro={config?.project_name}>
    <div className="br-member-detail">
      <section className="br-sheet br-form"><h2 className="font-semibold">Member profile</h2>
        <MemberIdentity name={member.name} role={member.role} />
        <p className="text-sm text-muted">Access status <strong className="capitalize text-ink">{member.status}</strong></p>
        {member.status !== "removed" && <Link className="text-accent" href={`${back}/${id}/${member.status === "active" ? "suspend" : "restore"}`}>{member.status === "active" ? "Suspend access" : "Restore access"}</Link>}
      </section>
      {member.status !== "removed" && <section className="br-sheet br-form"><h2 className="flex items-center gap-2 font-semibold"><KeyRound size={17} /> Access credentials</h2>
        <Link className="text-accent" href={`${back}/${id}/credentials`}>Manage credentials</Link></section>}
      <section className="br-sheet br-form"><h2 className="flex items-center gap-2 font-semibold"><Shield size={17} /> Assigned permissions</h2>
        {permissionGroups.map(([group, options]) => {
          const assigned = Object.keys(options).filter(key => member.permissions.includes(key));
          return assigned.length > 0 && <div key={group}><h3 className="text-sm font-semibold">{group}</h3>
            <ul className="mt-1 space-y-1 text-sm text-muted">{assigned.map(key => <li key={key}>{config?.permissions[key] || key}</li>)}</ul></div>;
        })}
        {!member.permissions.length && <p className="text-sm text-muted">No project permissions assigned.</p>}
        {member.status !== "removed" && <Link className="text-accent" href={`${back}/${id}/edit`}>Edit profile and permissions</Link>}
      </section>
      <section className="br-sheet br-form"><h2 className="flex items-center gap-2 font-semibold"><Users size={17} /> Recent contributions</h2>
        {!member.recent_activity?.length && <p className="text-sm text-muted">No recorded contributions.</p>}
        {member.recent_activity?.map(row => <div key={row.id} className="border-t border-line pt-2 text-sm">
          <p>{row.description}</p><time className="text-xs text-muted">{new Date(row.created_at).toLocaleString()}</time>
        </div>)}</section>
      {member.status !== "removed" && <section className="br-sheet br-danger-zone"><h2 className="font-semibold">Danger Zone</h2>
        <p className="my-2 text-sm text-muted">Removal revokes access and keeps earlier contributions in the project history.</p>
        <Link className="text-danger" href={`${back}/${id}/remove`}>Remove member</Link></section>}
    </div>
  </Panel>;
}
