import Link from "next/link";
import Image from "next/image";
import { Brand } from "@/components/brand";
import { ArrowUpRight, BriefcaseBusiness, ClipboardCheck, MessagesSquare, Milestone, Users } from "lucide-react";

export default function HomePage() {
  return <>
    <header className="nav br-entry-nav">
      <div className="wrap">
        <a href="#main" className="br-skip-link">Skip to content</a>
        <Brand />
        <Link href="/freelancer/login">Sign in</Link>
      </div>
    </header>
    <main id="main" className="br-workspace-entry">
      <section className="hero br-entry-hero" data-enter>
        <div className="wrap br-workspace-entry-content">
          <div className="hero-text">
            <div className="br-entry-intro">
              <div>
                <h1>Project collaboration for freelancers and clients</h1>
                <p>Clarify requirements, agree on scope, and track delivery together.</p>
              </div>
              <Image
                className="br-entry-visual"
                src="/project-workflow.svg"
                alt="BriefReady project workspace showing agreed scope, client questions, and a delivery plan"
                width={880}
                height={580}
                priority
              />
            </div>
            <ol className="br-entry-flow" aria-label="Project workflow">
              <li><MessagesSquare aria-hidden="true" size={20} /><div><strong>Clarify</strong><span>Resolve open questions with your team.</span></div></li>
              <li><ClipboardCheck aria-hidden="true" size={20} /><div><strong>Agree</strong><span>Review the brief and proposed changes.</span></div></li>
              <li><Milestone aria-hidden="true" size={20} /><div><strong>Deliver</strong><span>Follow implementation against confirmed scope.</span></div></li>
            </ol>
            <div className="br-workspace-choices">
              <Link href="/freelancer/login" className="br-workspace-choice"><BriefcaseBusiness aria-hidden="true" size={24} strokeWidth={1.5} /><div><strong>Continue as Freelancer</strong>
                <p>Create projects, clarify scope, and manage budgets and delivery.</p></div><ArrowUpRight aria-hidden="true" size={20} /></Link>
              <Link href="/client/login" className="br-workspace-choice"><Users aria-hidden="true" size={24} strokeWidth={1.5} /><div><strong>Continue as Client</strong>
                <p>Connect to projects, review briefs, and follow progress with your team.</p></div><ArrowUpRight aria-hidden="true" size={20} /></Link>
            </div>
          </div>
        </div>
      </section>
  </main></>;
}
