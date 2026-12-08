"""Funnel Binary Decompiler Adapter.

Decompiles public marketing & ad funnels from:
- Meta Ad Library JSON exports (ranks ads by active longevity days, extracts
  headline/hook/qualifier patterns like `$2M+`, CTA type, format, video hook
  timestamps `0-3s`, `3-15s`, `15-45s`).
- Landing page HTML / DOM files (strips nav link counts, detects form/calendar
  friction, counts competing CTAs, checks headline/proof message-match, flags
  escape hatches).
- Video transcript / frame-cut JSON or TXT files.
"""

from __future__ import annotations

from datetime import date, datetime
from html.parser import HTMLParser
import json
from pathlib import Path
import re
from typing import Any

from engine.adapters.base import BinaryAdapter, register_adapter, stable_id
from engine.schema import Observation, SourceArtifact

QUALIFIER_RE = re.compile(
    r"(\$\s?\d+(?:\.\d+)?\s?[kKmMbB]\+?|turnover|revenue|homeowner|commercial|fleet|"
    r"bill\s*(?:over|>|\$)\s?\$?\d+|roof\s*owner|\d+\+?\s*(?:staff|employees|kw)|"
    r"\b(?:cfo|ceo|managing\s+director|business\s+owners?|power\s+users?|engineering\s+firm|"
    r"in[- ]person\s+in\s+[a-z]+|no\s+juniors|no\s+vendor\s+lock[- ]?in|money\s+back|"
    r"guarantee\s+results|keeps?\s+your\s+data\s+in|\d+\+\s*years?\s+(?:building|shipping|experience))\b)",
    re.IGNORECASE,
)
TIMESTAMP_RE = re.compile(r"\b(\d{1,2}\s*[-–]\s*\d{1,2}\s*s|\d{1,2}:\d{2})\b", re.IGNORECASE)
PROOF_RE = re.compile(
    r"(\d+\+?\s*(?:installs|clients|reviews|projects|homes|businesses)|"
    r"(?:4\.[5-9]|5\.0)\s*/?\s*5|5\.0\s*stars?|case\s+study|testimonial|cec\s+approved|"
    r"warranty|guarantee|iso\s*\d+)",
    re.IGNORECASE,
)
ESCAPE_HATCH_RE = re.compile(
    r"(blog|careers|about\s+us|instagram|facebook|linkedin|youtube|faq|news)",
    re.IGNORECASE,
)
BOOKING_SCRIPT_RE = re.compile(
    r"https?://(?:[\w.-]+\.)?(?:calendly\.com|cal\.com|tidycal\.com|meetings\.hubspot\.com)/[^\s\"'<>]+",
    re.IGNORECASE,
)


def _parse_iso_date(raw: str | None) -> date | None:
    if not raw:
        return None
    text = str(raw).strip()
    for fmt in ("%Y-%m-%d", "%Y/%m/%d", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%dT%H:%M:%SZ"):
        try:
            return datetime.strptime(text[:19], fmt).date()
        except ValueError:
            continue
    return None


def _compute_longevity_days(ad: dict[str, Any], reference_date: date | None = None) -> int:
    if "active_days" in ad and ad["active_days"] is not None:
        return int(ad["active_days"])
    start = _parse_iso_date(ad.get("start_date") or ad.get("ad_delivery_start_time"))
    end = _parse_iso_date(ad.get("end_date") or ad.get("ad_delivery_stop_time"))
    if start is None:
        return 0
    if end is None:
        end = reference_date or date.today()
    return max(0, (end - start).days)


class _LandingPageParser(HTMLParser):
    """Pure-stdlib HTML analyzer for landing page friction & conversion signals."""

    def __init__(self) -> None:
        super().__init__()
        self.in_nav = False
        self.in_header = False
        self.in_footer = False
        self.in_h1 = False
        self.in_title = False
        self.in_a = False
        self.in_button = False
        self.in_script_or_style = False

        self.title_chunks: list[str] = []
        self.h1_chunks: list[str] = []
        self.text_chunks: list[str] = []
        self.nav_links: list[dict[str, str]] = []
        self.all_links: list[dict[str, str]] = []
        self.cta_labels: list[str] = []
        self.form_count = 0
        self.input_count = 0
        self.calendar_embeds = 0
        self.escape_hatches: list[str] = []
        self._current_link_href = ""
        self._current_link_text: list[str] = []
        self._current_btn_text: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        tag = tag.lower()
        attr_map = {k.lower(): (v or "") for k, v in attrs}
        if tag in ("script", "style"):
            self.in_script_or_style = True
            return
        if tag == "nav":
            self.in_nav = True
        elif tag == "header":
            self.in_header = True
        elif tag == "footer":
            self.in_footer = True
        elif tag == "h1":
            self.in_h1 = True
        elif tag == "title":
            self.in_title = True
        elif tag == "form":
            self.form_count += 1
        elif tag in ("input", "select", "textarea"):
            if attr_map.get("type", "").lower() not in ("hidden", "submit", "button"):
                self.input_count += 1
            if attr_map.get("type", "").lower() == "submit" and attr_map.get("value"):
                self.cta_labels.append(attr_map["value"].strip())
        elif tag == "iframe":
            src = attr_map.get("src", "").lower()
            if any(cal in src for cal in ("calendly", "cal.com", "hubspot", "acuity", "schedule", "booking")):
                self.calendar_embeds += 1
        elif tag == "a":
            self.in_a = True
            self._current_link_href = attr_map.get("href", "")
            self._current_link_text = []
            cls = attr_map.get("class", "").lower()
            if "cta" in cls or "btn" in cls or "button" in cls:
                self._current_btn_text = []
                self.in_button = True
        elif tag == "button":
            self.in_button = True
            self._current_btn_text = []

        if "data-calendar" in attr_map or "calendly" in attr_map.get("class", "").lower():
            self.calendar_embeds += 1

    def handle_endtag(self, tag: str) -> None:
        tag = tag.lower()
        if tag in ("script", "style"):
            self.in_script_or_style = False
            return
        if tag == "nav":
            self.in_nav = False
        elif tag == "header":
            self.in_header = False
        elif tag == "footer":
            self.in_footer = False
        elif tag == "h1":
            self.in_h1 = False
        elif tag == "title":
            self.in_title = False
        elif tag == "a":
            label = " ".join("".join(self._current_link_text).split())
            entry = {"text": label, "href": self._current_link_href}
            self.all_links.append(entry)
            if self.in_nav or self.in_header:
                self.nav_links.append(entry)
            if ESCAPE_HATCH_RE.search(label) or ESCAPE_HATCH_RE.search(self._current_link_href):
                if label or self._current_link_href:
                    self.escape_hatches.append(label or self._current_link_href)
            if self.in_button:
                btn_label = " ".join("".join(self._current_btn_text).split()) or label
                if btn_label:
                    self.cta_labels.append(btn_label)
                self.in_button = False
            self.in_a = False
        elif tag == "button":
            label = " ".join("".join(self._current_btn_text).split())
            if label:
                self.cta_labels.append(label)
            self.in_button = False

    def handle_data(self, data: str) -> None:
        if self.in_script_or_style:
            return
        text = data.strip()
        if not text:
            return
        self.text_chunks.append(text)
        if self.in_h1:
            self.h1_chunks.append(text)
        if self.in_title:
            self.title_chunks.append(text)
        if self.in_a:
            self._current_link_text.append(text)
        if self.in_button:
            self._current_btn_text.append(text)


class FunnelBinaryAdapter(BinaryAdapter):
    """Decompile Meta Ad Library JSON, landing page HTML, and video hook scripts."""

    name = "funnel_binary"
    description = (
        "Decompiles marketing & ad funnels: Meta Ad Library longevity rankings, "
        "landing page friction/DOM structure, and video hook cut scripts."
    )

    def can_handle(self, path: Path, case_dir: Path) -> bool:
        suffix = path.suffix.lower()
        name = path.name.lower()
        tokens = set(re.split(r"[^a-z0-9]+", path.stem.lower()))
        if suffix in (".html", ".htm"):
            return True
        if suffix == ".json":
            if tokens & {"ad", "ads", "meta", "funnel", "video", "hook", "creative"}:
                return True
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
                if isinstance(data, dict) and (
                    "ads" in data or "ad_library" in data or "segments" in data or "frame_cuts" in data
                ):
                    return True
            except Exception:
                return False
        if suffix == ".txt" and (tokens & {"video", "hook", "frame", "ad", "ads", "storyboard"}):
            return True
        return False

    def decompile_file(
        self, path: Path, case_dir: Path
    ) -> tuple[SourceArtifact | None, list[Observation]]:
        suffix = path.suffix.lower()
        if suffix in (".html", ".htm"):
            return self._decompile_landing_page(path, case_dir)
        if suffix == ".json":
            data = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(data, dict) and ("ads" in data or "ad_library" in data):
                return self._decompile_meta_ads(path, case_dir, data)
            if isinstance(data, dict) and ("segments" in data or "frame_cuts" in data or "transcript" in data):
                return self._decompile_video_json(path, case_dir, data)
        if suffix == ".txt":
            return self._decompile_video_txt(path, case_dir)
        return None, []

    def _decompile_meta_ads(
        self, path: Path, case_dir: Path, data: dict[str, Any]
    ) -> tuple[SourceArtifact, list[Observation]]:
        raw_ads = data.get("ads") or data.get("ad_library") or []
        ref_date = _parse_iso_date(data.get("snapshot_date"))
        ranked: list[dict[str, Any]] = []
        for idx, ad in enumerate(raw_ads):
            days = _compute_longevity_days(ad, ref_date)
            headline = str(ad.get("headline") or ad.get("title") or "")
            body = str(ad.get("body") or ad.get("primary_text") or "")
            hook = str(ad.get("hook") or "")
            script = ad.get("video_script") or {}
            combined = " ".join([headline, body, hook, json.dumps(script)])
            qualifiers = sorted({m.group(0).strip() for m in QUALIFIER_RE.finditer(combined)})
            cta = str(ad.get("cta_type") or ad.get("cta") or "unknown")
            fmt = str(ad.get("format") or "unknown")
            status = str(ad.get("status") or ("active" if ad.get("is_active", True) else "inactive"))

            timestamps: dict[str, str] = {}
            if isinstance(script, dict):
                for bucket in ("0-3s", "3-15s", "15-45s"):
                    if bucket in script:
                        timestamps[bucket] = str(script[bucket])
            else:
                for match in TIMESTAMP_RE.finditer(combined):
                    timestamps[match.group(1)] = "detected"

            ranked.append(
                {
                    "ad_id": str(ad.get("id") or f"ad_{idx + 1}"),
                    "active_days": days,
                    "status": status,
                    "format": fmt,
                    "cta_type": cta,
                    "headline": headline,
                    "hook": hook,
                    "qualifiers": qualifiers,
                    "video_timestamps": timestamps,
                }
            )

        ranked.sort(key=lambda item: (-item["active_days"], item["ad_id"]))
        winners = [a for a in ranked if a["active_days"] >= 30]
        losers = [a for a in ranked if a["status"].lower() != "active" and a["active_days"] <= 14]

        artifact = self.build_artifact(
            adapter=self.name,
            path=path,
            case_dir=case_dir,
            kind="meta_ad_library",
            metadata={
                "advertiser": data.get("advertiser", "unknown"),
                "snapshot_date": data.get("snapshot_date", ""),
                "total_ads": len(ranked),
            },
            excerpt=(
                f"Meta Ad Library ({len(ranked)} ads): top ad "
                f"{ranked[0]['ad_id']} ran {ranked[0]['active_days']}d"
                if ranked
                else "Empty Meta Ad Library export"
            ),
            extracted_signals={
                "ranked_ads": ranked,
                "winner_count": len(winners),
                "loser_count": len(losers),
                "top_longevity_days": ranked[0]["active_days"] if ranked else 0,
                "winner_qualifiers": sorted(
                    {q for a in winners for q in a["qualifiers"]}
                ),
            },
        )

        observations: list[Observation] = []
        for idx, ad in enumerate(ranked, start=1):
            days = ad["active_days"]
            has_qualifier = bool(ad["qualifiers"])
            has_hook_buckets = bool(ad["video_timestamps"])
            if days >= 30:
                polarity = "win"
                outcome = f"long_running_winner ({days}d {ad['status']})"
            elif ad["status"].lower() != "active" and days <= 14:
                polarity = "loss"
                outcome = f"short_lived_loser ({days}d inactive)"
            elif days <= 14:
                polarity = "neutral"
                outcome = f"newly_launched_active ({days}d active)"
            else:
                polarity = "neutral"
                outcome = f"mid_longevity ({days}d {ad['status']})"

            cue_parts = []
            if has_qualifier:
                cue_parts.append("explicit_qualifier")
            else:
                cue_parts.append("missing_qualifier")
            if has_hook_buckets:
                cue_parts.append("structured_video_hook")
            cue = "+".join(cue_parts)

            observations.append(
                Observation(
                    id=stable_id("obs_ad", f"{ad['ad_id']}", idx),
                    artifact_id=artifact.id,
                    span=f"ad:{ad['ad_id']} ({days}d, {ad['format']})",
                    actor="ad_buyer",
                    cue=cue,
                    action=f"cta={ad['cta_type']}; qualifiers={ad['qualifiers']}; headline={ad['headline'][:80]}",
                    outcome=outcome,
                    polarity=polarity,
                )
            )
        return artifact, observations

    def _decompile_landing_page(
        self, path: Path, case_dir: Path
    ) -> tuple[SourceArtifact, list[Observation]]:
        html = path.read_text(encoding="utf-8", errors="replace")
        parser = _LandingPageParser()
        parser.feed(html)

        h1_text = " ".join(" ".join(parser.h1_chunks).split())
        title_text = " ".join(" ".join(parser.title_chunks).split())
        full_text = " ".join(parser.text_chunks)
        proof_hits = sorted({m.group(0).strip() for m in PROOF_RE.finditer(full_text)})
        qualifier_hits = sorted({m.group(0).strip() for m in QUALIFIER_RE.finditer(full_text)})
        unique_ctas = sorted({c for c in parser.cta_labels if c})
        js_booking_urls = sorted({m.group(0) for m in BOOKING_SCRIPT_RE.finditer(html)})
        calendar_embed_count = max(parser.calendar_embeds, len(js_booking_urls))

        signals = {
            "title": title_text,
            "h1": h1_text,
            "nav_link_count": len(parser.nav_links),
            "total_link_count": len(parser.all_links),
            "form_count": parser.form_count,
            "input_field_count": parser.input_count,
            "calendar_embed_count": calendar_embed_count,
            "booking_urls": js_booking_urls,
            "competing_cta_count": len(unique_ctas),
            "cta_labels": unique_ctas,
            "proof_markers": proof_hits,
            "qualifier_markers": qualifier_hits,
            "escape_hatch_count": len(parser.escape_hatches),
            "escape_hatches": parser.escape_hatches,
            "has_headline_proof_match": bool(h1_text and proof_hits),
        }

        artifact = self.build_artifact(
            adapter=self.name,
            path=path,
            case_dir=case_dir,
            kind="landing_page_html",
            metadata={"title": title_text, "h1": h1_text},
            excerpt=f"H1: {h1_text} | nav_links={len(parser.nav_links)} | forms={parser.form_count} | ctas={len(unique_ctas)}",
            extracted_signals=signals,
        )

        observations: list[Observation] = []
        # Navigation / escape hatch observation
        nav_clean = len(parser.nav_links) <= 2 and len(parser.escape_hatches) == 0
        observations.append(
            Observation(
                id=stable_id("obs_lp", f"{path.stem}_nav", 1),
                artifact_id=artifact.id,
                span="dom:header/nav",
                actor="funnel_architect",
                cue="zero_escape_nav" if nav_clean else "nav_escape_hatches",
                action=f"nav_links={len(parser.nav_links)}, escape_hatches={len(parser.escape_hatches)}",
                outcome="focused_conversion_path" if nav_clean else "traffic_leak_risk",
                polarity="win" if nav_clean else "loss",
            )
        )
        # Form / calendar friction observation
        low_friction = (parser.form_count > 0 or calendar_embed_count > 0) and parser.input_count <= 5
        observations.append(
            Observation(
                id=stable_id("obs_lp", f"{path.stem}_form", 2),
                artifact_id=artifact.id,
                span="dom:form/calendar",
                actor="funnel_architect",
                cue="low_friction_capture" if low_friction else "high_friction_form",
                action=f"forms={parser.form_count}, inputs={parser.input_count}, calendars={calendar_embed_count}",
                outcome="qualified_lead_capture" if low_friction else "form_abandonment_risk",
                polarity="win" if low_friction else "loss",
            )
        )
        # Proof & CTA focus observation
        focused_cta = len(unique_ctas) <= 2 and bool(proof_hits)
        observations.append(
            Observation(
                id=stable_id("obs_lp", f"{path.stem}_proof", 3),
                artifact_id=artifact.id,
                span="dom:hero/proof",
                actor="funnel_architect",
                cue="headline_proof_match" if focused_cta else "weak_proof_or_cta_split",
                action=f"ctas={len(unique_ctas)}, proof_markers={len(proof_hits)}",
                outcome="high_message_match" if focused_cta else "diluted_conversion_intent",
                polarity="win" if focused_cta else "loss",
            )
        )
        return artifact, observations

    def _decompile_video_json(
        self, path: Path, case_dir: Path, data: dict[str, Any]
    ) -> tuple[SourceArtifact, list[Observation]]:
        segments = data.get("segments") or data.get("frame_cuts") or []
        buckets_seen: list[str] = []
        observations: list[Observation] = []

        artifact = self.build_artifact(
            adapter=self.name,
            path=path,
            case_dir=case_dir,
            kind="video_hook_script",
            metadata={"video_id": data.get("video_id", path.stem), "segment_count": len(segments)},
            excerpt=str(data.get("summary") or f"Video script with {len(segments)} timed cuts"),
            extracted_signals={"segments": segments},
        )

        for idx, seg in enumerate(segments, start=1):
            window = str(seg.get("window") or seg.get("timestamp") or f"cut_{idx}")
            text = str(seg.get("text") or seg.get("voiceover") or "")
            visual = str(seg.get("visual") or "")
            buckets_seen.append(window)
            qualifiers = [m.group(0) for m in QUALIFIER_RE.finditer(text)]
            cue = "hook_qualifier_in_3s" if ("0-3" in window and qualifiers) else f"video_cut_{window}"
            observations.append(
                Observation(
                    id=stable_id("obs_vid", f"{path.stem}_{window}", idx),
                    artifact_id=artifact.id,
                    span=f"video:{window}",
                    actor="creative_director",
                    cue=cue,
                    action=f"vo={text[:100]} | visual={visual[:60]}",
                    outcome="attention_retained" if qualifiers or "proof" in text.lower() else "pacing_cut",
                    polarity="win" if qualifiers else "neutral",
                )
            )
        artifact.extracted_signals["windows"] = buckets_seen
        return artifact, observations

    def _decompile_video_txt(
        self, path: Path, case_dir: Path
    ) -> tuple[SourceArtifact, list[Observation]]:
        text = path.read_text(encoding="utf-8", errors="replace")
        lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
        cuts = []
        for ln in lines:
            m = TIMESTAMP_RE.search(ln)
            if m:
                cuts.append({"window": m.group(1), "line": ln})
        artifact = self.build_artifact(
            adapter=self.name,
            path=path,
            case_dir=case_dir,
            kind="video_transcript",
            metadata={"line_count": len(lines)},
            excerpt=" ".join(lines[:3]),
            extracted_signals={
                "cut_count": len(cuts),
                "cuts": cuts,
                "qualifiers": sorted({m.group(0) for m in QUALIFIER_RE.finditer(text)}),
            },
        )
        observations: list[Observation] = []
        for idx, cut in enumerate(cuts, start=1):
            has_qual = bool(QUALIFIER_RE.search(cut["line"]))
            observations.append(
                Observation(
                    id=stable_id("obs_vtxt", f"{path.stem}", idx),
                    artifact_id=artifact.id,
                    span=f"timestamp:{cut['window']}",
                    actor="creative_director",
                    cue="hook_qualifier_in_3s" if ("0-3" in cut["window"] and has_qual) else "timed_hook_cut",
                    action=cut["line"][:120],
                    outcome="qualified_hook" if has_qual else "script_beat",
                    polarity="win" if has_qual else "neutral",
                )
            )
        return artifact, observations


register_adapter(FunnelBinaryAdapter())
