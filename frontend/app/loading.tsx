import { BrandLoader } from "@/components/brand-loader";

export default function Loading() {
  return (
    <div className="br-loader-view">
      <BrandLoader label="Loading workspace…" />
    </div>
  );
}
