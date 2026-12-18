import Image from "next/image";

export function Brand({ compact = false }: { compact?: boolean }) {
  return (
    <span className={compact ? "studio-brand studio-brand-compact" : "studio-brand"}>
      <Image
        src="/briefready-logo.png"
        alt="BriefReady"
        width={2172}
        height={724}
        sizes={compact ? "108px" : "(max-width: 640px) 144px, 208px"}
      />
    </span>
  );
}
