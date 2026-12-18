"use client";

import React from "react";
import { useRouter } from "next/navigation";
import { LogOut, ShieldCheck, UserRound } from "lucide-react";
import { Button, Input } from "@/components/ui/primitives";
import { call, Feedback, SecretInput, useAction, useResource } from "@/components/collaboration/shared";

type Account = { id: string; email: string; role: "freelancer" | "client"; name: string };

export default function AccountSettingsPage() {
  const router = useRouter();
  const resource = useResource<{ account: Account | null }>("/account");
  const profileAction = useAction();
  const passwordAction = useAction();
  const logoutAction = useAction();
  const [name, setName] = React.useState("");
  const [profileSaved, setProfileSaved] = React.useState(false);
  const [passwordSaved, setPasswordSaved] = React.useState(false);
  const [currentPassword, setCurrentPassword] = React.useState("");
  const [newPassword, setNewPassword] = React.useState("");
  const [confirmation, setConfirmation] = React.useState("");
  const account = resource.data?.account;
  const accountId = account?.id;
  const accountName = account?.name;

  React.useEffect(() => {
    if (accountName) setName(accountName);
  }, [accountId, accountName]);

  if (!account) return <main className="br-account-page" id="main"><Feedback busy={!resource.error} error={resource.error} /></main>;

  return <main className="br-account-page" id="main">
    <header className="br-account-heading">
      <span className="br-account-icon"><UserRound size={21} /></span>
      <p className="br-auth-eyebrow">ACCOUNT SETTINGS</p>
      <h1>Your account</h1>
      <p>Manage your sign-in details and access.</p>
    </header>
    <div className="br-account-grid">
      <section className="br-account-card">
        <div className="br-account-section-title"><div><h2>Profile</h2><p>Update the name shown to your collaborators.</p></div><span className="br-account-role">{account.role === "freelancer" ? "Freelancer" : "Client"}</span></div>
        <div className="br-account-readonly"><span>Email address</span><strong>{account.email}</strong></div>
        <form className="br-auth-form" onSubmit={event => { event.preventDefault(); setProfileSaved(false); void profileAction.run(async () => {
          await call("/account", "PATCH", { name: name.trim() });
          await resource.load();
          setProfileSaved(true);
        }); }}>
          <label>Full name<Input autoComplete="name" value={name} required maxLength={200}
            onChange={event => setName(event.target.value)} /></label>
          <Feedback error={profileAction.error} busy={profileAction.busy} saved={profileSaved ? "Name saved." : undefined} />
          <Button type="submit" variant="secondary" disabled={profileAction.busy || !name.trim()}>Save name</Button>
        </form>
      </section>
      <section className="br-account-card">
        <div className="br-account-section-title"><div><h2>Password</h2><p>Choose a new password to protect your account.</p></div><ShieldCheck size={20} /></div>
        <form className="br-auth-form" onSubmit={event => { event.preventDefault(); setPasswordSaved(false); if (newPassword !== confirmation) { passwordAction.setError("Passwords do not match."); return; }
          void passwordAction.run(async () => {
            await call("/account/password", "POST", { current_password: currentPassword, new_password: newPassword, confirm_password: confirmation });
            setCurrentPassword(""); setNewPassword(""); setConfirmation("");
            setPasswordSaved(true);
          }); }}>
          <SecretInput name="Current password" value={currentPassword} onChange={setCurrentPassword} />
          <SecretInput name="New password" value={newPassword} onChange={setNewPassword} minimum={10} />
          <SecretInput name="Confirm new password" value={confirmation} onChange={setConfirmation} minimum={10} />
          <Feedback error={passwordAction.error} busy={passwordAction.busy} saved={passwordSaved ? "Password updated. Other signed-in devices must sign in again." : undefined} />
          <Button type="submit" variant="secondary" disabled={passwordAction.busy}>Change password</Button>
        </form>
      </section>
      <section className="br-account-card br-account-actions-card">
        <div><h2>Session</h2><p>Sign out of your account on this device.</p></div>
        <Feedback error={logoutAction.error} busy={logoutAction.busy} />
        <Button variant="ghost" disabled={logoutAction.busy} onClick={() => void logoutAction.run(async () => {
          await call<void>("/account/session", "DELETE");
          router.replace("/");
        })}><LogOut size={16} /> Sign out</Button>
      </section>
    </div>
  </main>;
}
