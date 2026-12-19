"use client";

import { Brand } from "@/components/brand";
import { BrandLoader } from "@/components/brand-loader";
import Link from "next/link";
import Image from "next/image";
import React from "react";
import { ArrowLeft, Eye, EyeOff, LockKeyhole } from "lucide-react";
import { useRouter } from "next/navigation";
import { Button, Input } from "@/components/ui/primitives";
import { broadcastWorkspaceChange, call, Feedback, useAction } from "@/components/collaboration/shared";

export function AuthPage({ role, mode }: { role: "freelancer" | "client"; mode: "login" | "signup" }) {
  const router = useRouter();
  const action = useAction();
  const [name, setName] = React.useState("");
  const [email, setEmail] = React.useState("");
  const [password, setPassword] = React.useState("");
  const [confirm, setConfirm] = React.useState("");
  const [showPassword, setShowPassword] = React.useState(false);
  const [showConfirm, setShowConfirm] = React.useState(false);
  const [checkingSession, setCheckingSession] = React.useState(true);
  const signup = mode === "signup";
  const titleRole = role === "freelancer" ? "Freelancer" : "Client";
  const destination = role === "freelancer" ? "/dashboard" : "/clients";
  const alternate = role === "freelancer" ? "client" : "freelancer";

  React.useEffect(() => {
    let alive = true;
    call<{ account: { role: "freelancer" | "client" } | null }>("/account").then(({ account }) => {
      if (!alive) return;
      if (account) {
        router.replace(account.role === role ? destination : "/account");
        return;
      }
      setCheckingSession(false);
    }).catch(() => {
      if (alive) setCheckingSession(false);
    });
    return () => { alive = false; };
  }, [destination, role, router]);

  const submit = (event: React.FormEvent) => {
    event.preventDefault();
    if (signup && password !== confirm) {
      action.setError("Passwords do not match.");
      return;
    }
    void action.run(async () => {
      const endpoint = `/account/${role}/${signup ? "signup" : "login"}`;
      await call(endpoint, "POST", signup
        ? { name: name.trim(), email: email.trim(), password, confirm_password: confirm }
        : { ...(email.includes("@") ? { email: email.trim() } : { username: email.trim() }), password });
      broadcastWorkspaceChange();
      router.replace(destination);
    });
  };

  const openDemo = () => {
    void action.run(async () => {
      await call(`/account/${role}/demo`, "POST");
      broadcastWorkspaceChange();
      router.replace(destination);
    });
  };

  if (checkingSession) return <main className="br-auth-loading"><BrandLoader label="Checking account…" /></main>;

  return <main className="br-auth-page" id="main">
    <header className="br-auth-header">
      <Link href="/" aria-label="Back to BriefReady home" className="br-auth-back"><ArrowLeft size={17} /> Back to BriefReady</Link>
      <Link href="/" className="br-auth-brand"><Brand /></Link>
      <span className="br-auth-header-space" aria-hidden="true" />
    </header>
    <section className="br-auth-layout">
      <div className="br-auth-aside">
        <span className="br-auth-eyebrow">{titleRole.toUpperCase()} WORKSPACE</span>
        <h1>{role === "freelancer" ? "Keep every project moving." : "Stay close to your project."}</h1>
        <p>{role === "freelancer"
          ? "Keep requirements, agreed scope, estimates and delivery history together in one workspace."
          : "Connect to a project shared by your freelancer and follow the work with the access they assigned."}</p>
        <div className="br-auth-assurance"><LockKeyhole size={17} /><span>Your account is separate from project access credentials.</span></div>
        <Image
          className="br-auth-visual"
          src="/project-workflow.svg"
          alt="BriefReady project workspace showing agreed scope, client questions, and a delivery plan"
          width={880}
          height={580}
          priority
        />
      </div>
      <section className="br-auth-card" aria-labelledby="br-auth-title">
        <div className="br-auth-card-heading">
          <span className="br-auth-role-tag">{titleRole}</span>
          <h2 id="br-auth-title">{signup ? "Create your account" : `Welcome back`}</h2>
          <p>{signup ? "Use your email and a password you can remember." : `Sign in to your ${role} workspace.`}</p>
        </div>
        <form className="br-auth-form" onSubmit={submit}>
          {signup && <label>Full name<Input name="name" autoComplete="name" value={name} required maxLength={200}
            onChange={event => setName(event.target.value)} /></label>}
          <label>Email address<Input name="email" type={signup ? "email" : "text"} inputMode="email"
            autoComplete={signup ? "email" : "username"} value={email} required maxLength={254}
            onChange={event => setEmail(event.target.value)} /></label>
          {!signup && <p className="br-auth-hint">Use the email or username on your account.</p>}
          <label>Password<span className="br-auth-password">
            <Input name="password" type={showPassword ? "text" : "password"} autoComplete={signup ? "new-password" : "current-password"}
              value={password} required minLength={signup ? 10 : 1} maxLength={128} onChange={event => setPassword(event.target.value)} />
            <button type="button" className="br-auth-reveal" onClick={() => setShowPassword(value => !value)}
              aria-label={`${showPassword ? "Hide" : "Show"} password`}>{showPassword ? <EyeOff size={17} /> : <Eye size={17} />}</button>
          </span></label>
          {signup && <label>Confirm password<span className="br-auth-password">
            <Input name="confirm-password" type={showConfirm ? "text" : "password"} autoComplete="new-password"
              value={confirm} required minLength={10} maxLength={128} onChange={event => setConfirm(event.target.value)} />
            <button type="button" className="br-auth-reveal" onClick={() => setShowConfirm(value => !value)}
              aria-label={`${showConfirm ? "Hide" : "Show"} confirm password`}>{showConfirm ? <EyeOff size={17} /> : <Eye size={17} />}</button>
          </span></label>}
          {signup && <p className="br-auth-hint">Use at least 10 characters for your password.</p>}
          <Feedback error={action.error} busy={action.busy} />
          <Button type="submit" variant="primary" size="lg" className="br-auth-submit" loading={action.busy}>
            {signup ? "Create account" : "Sign in"}
          </Button>
        </form>
        {!signup && <div className="mt-4 space-y-2">
          <Button type="button" variant="secondary" size="lg" className="w-full" disabled={action.busy} onClick={openDemo}>
            Use demo account
          </Button>
          <p className="text-center text-xs text-muted">Explore your own copy of the Northstar Bookshop project.</p>
        </div>}
        <p className="br-auth-switch">{signup ? "Already have an account?" : "New to BriefReady?"}{" "}
          <Link href={`/${role}/${signup ? "login" : "signup"}`}>{signup ? "Sign in" : "Create an account"}</Link>
        </p>
        <div className="br-auth-divider"><span>OR</span></div>
        <Link className="br-auth-workspace-switch" href={`/${alternate}/login`}>
          Continue as {alternate === "freelancer" ? "Freelancer" : "Client"}
        </Link>
      </section>
    </section>
    <footer className="br-auth-footer">© BriefReady · <Link href="/">Return to landing page</Link></footer>
  </main>;
}
