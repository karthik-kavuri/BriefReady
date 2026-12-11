"""Live 30-case evaluation script for BriefReady.

Evaluates the frozen ground-truth dataset (docs/evaluation/ground_truth_dataset.json)
against the live extraction pipeline (Adaption AI + deterministic evidence/semantic gates).
Saves raw outputs and computed metrics to docs/evaluation/results_gemma.json.
"""
from __future__ import annotations

import json
import pathlib
import re
import sys
import time
from collections import Counter

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

from app.services import ai, evidence, extraction  # noqa: E402

DATASET_PATH = ROOT / "docs" / "evaluation" / "ground_truth_dataset.json"
OUT_PATH = ROOT / "docs" / "evaluation" / "results_gemma.json"

CONCEPT_SYNONYMS: dict[str, set[str]] = {
    "website": {"website", "site", "web", "brochure", "studio"},
    "ecommerce": {"ecommerce", "e-commerce", "store", "shop", "online store"},
    "product_catalogue": {"catalogue", "catalog", "browse products", "product"},
    "checkout_orders": {"checkout", "place orders", "orders", "cart"},
    "checkout": {"checkout", "cart"},
    "online_payments": {"online payments", "payments", "pay", "stripe", "razorpay"},
    "razorpay_future": {"razorpay", "payment"},
    "payment_gateway": {"razorpay", "stripe", "payment"},
    "admin_dashboard": {"admin", "dashboard", "panel"},
    "live_chat": {"live chat", "chat"},
    "booking": {"booking", "reservation", "reservations", "appointment"},
    "google_login": {"google login", "google"},
    "user_accounts": {"login", "user accounts", "member profiles", "profiles", "account"},
    "analytics": {"analytics", "charts", "dashboard", "reporting"},
    "mobile_app": {"mobile app", "android", "ios"},
    "mobile_app_cond": {"mobile app", "app"},
    "mobile_support": {"mobile support", "mobile"},
    "desktop_app": {"desktop", "application"},
    "barcode_scanning": {"barcode", "scanning"},
    "csv_export": {"csv", "export"},
    "whatsapp_bot": {"whatsapp", "bot"},
    "notifications": {"notifications", "reminders", "alerts", "sms", "email"},
    "crm": {"crm"},
    "landing_page": {"landing page"},
    "saas": {"saas"},
    "portfolio": {"portfolio"},
    "blog": {"blog"},
    "blog_excluded": {"blog"},
    "contact_form": {"contact form", "contact"},
    "search": {"search", "filters"},
    "subscriptions": {"subscriptions", "recurring"},
    "third_party_api": {"erp", "api"},
    "home_page": {"home page", "homepage"},
    "inventory_excluded": {"inventory"},
    "website_excluded": {"public website", "website"},
    "hosting_excluded": {"web hosting", "hosting"},
    "ml_pipeline": {"anomaly", "model", "pipeline"},
    "video_lessons": {"video lessons", "video"},
    "live_classes_cond": {"live classes"},
    "live_tracking_cond": {"live order tracking", "tracking"},
    "dark_mode_optional": {"dark mode"},
    "loyalty_optional": {"loyalty"},
    "gallery_pref": {"gallery"},
    "gift_cards_cond": {"gift cards"},
    "app_generic": {"app", "mobile"},
    "vague_modern": {"modern"},
    "vague_quickly": {"quickly"},
    "vague_asap": {"asap"},
    "vague_simple": {"simple"},
    "vague_perf": {"high-performance", "performance"},
    "vague_secure": {"secure", "security"},
    "vague_scalable": {"scalable"},
    "vague_uf": {"user-friendly"},
    "vague_intuitive": {"intuitive"},
    "vague_seamless": {"seamless"},
    "vague_soon": {"soon"},
    "vague_clean": {"clean"},
    "vague_prof": {"professional"},
}


def _matches(exp: dict, f) -> bool:
    concept = exp["concept"]
    exp_field = exp["field"]
    blob = f"{f.title} {f.value} {f.quote}".lower()
    if exp_field in {"budget", "deadline", "page_count", "content_ownership", "hosting", "acceptance_criteria", "payment_gateway"}:
        if f.field == exp_field:
            return True
    if f.field != exp_field and not (exp_field == "feature" and f.field in {"feature", "other", "integrations", "admin_scope", "mobile_platform"}):
        return False
    syns = CONCEPT_SYNONYMS.get(concept, {concept.replace("_", " ")})
    return any(s in blob for s in syns)


def main() -> None:
    dataset = json.loads(DATASET_PATH.read_text())
    cases = dataset["cases"]

    tp = fp = fn = 0
    case_f1s: list[float] = []
    class_correct = 0
    class_total = 0
    confusion: dict[str, dict[str, int]] = {
        c: {c2: 0 for c2 in ("confirmed", "unclear", "excluded", "missing")}
        for c in ("confirmed", "unclear", "excluded")
    }

    total_evidence_claims = 0
    valid_exact_quotes = 0
    valid_offsets = 0
    semantic_supported = 0
    unsupported_confirmed = 0
    total_confirmed = 0

    latencies_s: list[float] = []
    ai_ok = ai_failed = ai_timeout = fallback_count = 0
    raw_cases: list[dict] = []

    for case in cases:
        text = case["request_text"]
        t0 = time.perf_counter()
        ex, diag = extraction.analyze(text, use_ai=True)
        elapsed = time.perf_counter() - t0
        latencies_s.append(elapsed)

        if diag["ai_status"] == "ok":
            ai_ok += 1
        else:
            ai_failed += 1
            fallback_count += 1
            if "timeout" in diag.get("ai_detail", "").lower():
                ai_timeout += 1

        extracted_claims = [f for f in ex.findings if f.category in {"confirmed", "unclear", "excluded"}]
        expected = case["expected"]

        # Evidence & semantic checks on all extracted claims
        for f in extracted_claims:
            if f.category in {"confirmed", "unclear"}:
                total_evidence_claims += 1
                offset_ok = 0 <= f.start < f.end <= len(text)
                exact_ok = bool(f.quote) and offset_ok and text[f.start:f.end] == f.quote
                sem_ok = bool(f.quote) and evidence.supports_claim(f.title, f.field, f.value, f.quote)
                if offset_ok:
                    valid_offsets += 1
                if exact_ok:
                    valid_exact_quotes += 1
                if sem_ok:
                    semantic_supported += 1
                if f.category == "confirmed":
                    total_confirmed += 1
                    if not (exact_ok and sem_ok):
                        unsupported_confirmed += 1

        # 1-to-1 matching between expected and extracted evidence-bearing claims
        used_extracted: set[int] = set()
        c_tp = 0
        for exp in expected:
            best_idx = None
            for i, f in enumerate(extracted_claims):
                if i in used_extracted:
                    continue
                if _matches(exp, f):
                    best_idx = i
                    if f.category == exp["category"]:
                        break
            if best_idx is not None:
                used_extracted.add(best_idx)
                c_tp += 1
                matched_f = extracted_claims[best_idx]
                class_total += 1
                confusion[exp["category"]][matched_f.category] = confusion[exp["category"]].get(matched_f.category, 0) + 1
                if matched_f.category == exp["category"]:
                    class_correct += 1
        c_fn = len(expected) - c_tp
        c_fp = len(extracted_claims) - len(used_extracted)
        tp += c_tp
        fn += c_fn
        fp += c_fp
        p = c_tp / (c_tp + c_fp) if (c_tp + c_fp) else 1.0
        r = c_tp / (c_tp + c_fn) if (c_tp + c_fn) else 1.0
        case_f1s.append((2 * p * r / (p + r)) if (p + r) else 0.0)

        raw_cases.append({
            "id": case["id"],
            "category_tag": case["category_tag"],
            "elapsed_s": round(elapsed, 3),
            "diagnostic": diag,
            "expected_count": len(expected),
            "extracted_count": len(extracted_claims),
            "tp": c_tp,
            "fp": c_fp,
            "fn": c_fn,
            "findings": [
                {
                    "field": f.field,
                    "title": f.title,
                    "value": f.value,
                    "category": f.category,
                    "quote": f.quote,
                    "start": f.start,
                    "end": f.end,
                    "origin": f.origin,
                }
                for f in ex.findings
            ],
        })

    precision = tp / (tp + fp) if (tp + fp) else 0.0
    recall = tp / (tp + fn) if (tp + fn) else 0.0
    micro_f1 = (2 * precision * recall / (precision + recall)) if (precision + recall) else 0.0
    macro_f1 = sum(case_f1s) / len(case_f1s) if case_f1s else 0.0

    lat_sorted = sorted(latencies_s)
    p95_idx = min(len(lat_sorted) - 1, int(0.95 * len(lat_sorted)))

    summary = {
        "model": ai.model_name(),
        "provider": "adaption",
        "dataset_size": len(cases),
        "total_expected_requirements": tp + fn,
        "total_extracted_requirements": tp + fp,
        "tp": tp,
        "fp": fp,
        "fn": fn,
        "precision": round(precision, 4),
        "recall": round(recall, 4),
        "micro_f1": round(micro_f1, 4),
        "macro_f1": round(macro_f1, 4),
        "classification_matched": class_total,
        "classification_correct": class_correct,
        "classification_accuracy": round(class_correct / class_total, 4) if class_total else 0.0,
        "confusion_matrix": confusion,
        "evidence": {
            "total_evidence_claims": total_evidence_claims,
            "valid_exact_quotes": valid_exact_quotes,
            "exact_quote_validity": round(valid_exact_quotes / total_evidence_claims, 4) if total_evidence_claims else 0.0,
            "valid_offsets": valid_offsets,
            "semantic_supported": semantic_supported,
            "semantic_support_rate": round(semantic_supported / total_evidence_claims, 4) if total_evidence_claims else 0.0,
            "total_confirmed": total_confirmed,
            "unsupported_confirmed": unsupported_confirmed,
        },
        "live_performance": {
            "requests_attempted": len(cases),
            "ai_ok": ai_ok,
            "ai_failed": ai_failed,
            "ai_timeout": ai_timeout,
            "fallback_activations": fallback_count,
            "ai_success_rate": round(ai_ok / len(cases), 4),
            "min_latency_s": round(min(lat_sorted), 3),
            "avg_latency_s": round(sum(lat_sorted) / len(lat_sorted), 3),
            "median_latency_s": round(lat_sorted[len(lat_sorted) // 2], 3),
            "p95_latency_s": round(lat_sorted[p95_idx], 3),
            "max_latency_s": round(max(lat_sorted), 3),
        },
        "cases": raw_cases,
    }
    OUT_PATH.write_text(json.dumps(summary, indent=2))
    print(json.dumps({k: v for k, v in summary.items() if k != "cases"}, indent=2))


if __name__ == "__main__":
    main()
