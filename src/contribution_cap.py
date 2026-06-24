"""
contribution_cap.py — Asymmetric thin-platform contribution cap (Interpretation B).

Decision 8.6 (2026-06-22): A risk-control layer on the blended guarantee.

PROBLEM: A thin-data platform (low quality score) may show a very low guaranteed
CPI — not because it is truly efficient, but because its model is extrapolating on
weak evidence. Including it in the blend can pull the headline number down more
than the evidence warrants.  Snapchat (74 days, 1 campaign) is the Subway example.

DESIGN — ASYMMETRIC CAP (Interpretation B):
  For each thin platform (quality score < threshold):
    1. Compute the blended CPI WITH and WITHOUT that platform.
    2. If the platform IMPROVES (reduces) the blend AND the improvement exceeds
       cap_max_improvement × blend_without, clip the improvement at that fraction.
       Resulting floor CPI = cpi_without × (1 − X).
    3. If the platform WORSENS (raises) the blend: conservatism passes through.
       No cap is applied — we never clip a conservative outcome.

  Final reported CPI = uncapped CPI if no cap binds.
  If multiple platforms bind, the most conservative (highest) floor wins.

TRANSPARENCY REQUIREMENT:
  When the cap binds, the report discloses:
    - which platform triggered it,
    - the uncapped vs capped CPI,
    - the improvement fraction vs the allowed maximum.
  A guarantee shaped by the cap must be flagged to the commercial team.
  Never silent.

Config params (per-client, from ClientConfig — never module-level constants):
  contribution_cap_threshold       — quality score below which = "thin"
  contribution_cap_max_improvement — X, max fraction a thin platform may improve the blend
  Both are PROVISIONAL, AWAITING SIGN-OFF (like sd_k/sd_cap).

This cap is one of several thin-data tools.  The standing V2 fix is a
hierarchical / pooled-prior model (reduces parameter uncertainty by sharing
information across platforms); the cap is a pragmatic interim control.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple


@dataclass
class PlatformCapDetail:
    """
    Contribution-cap assessment for one thin platform.

    Attributes
    ----------
    platform         : platform name.
    quality_score    : overall quality score (triggered the cap check).
    direction        : 'improves' if including this platform lowers the blended CPI;
                       'worsens' if it raises it (conservatism — cap never applied).
    cpi_without      : blended guaranteed CPI of ALL OTHER platforms (the baseline).
    cpi_uncapped     : full blended CPI including this platform (before cap).
    improvement_frac : (cpi_without − cpi_uncapped) / cpi_without.
                       Positive = platform improves the blend.
                       Negative = platform worsens the blend (cap never fires).
    max_improvement  : cap_max_improvement config value (X).
    cap_binds        : True only when direction='improves' AND
                       improvement_frac > max_improvement.
    cpi_floor        : floor CPI if cap binds: cpi_without × (1 − X).
                       None when cap does not bind.
    """
    platform:         str
    quality_score:    float
    direction:        str           # 'improves' | 'worsens'
    cpi_without:      float
    cpi_uncapped:     float
    improvement_frac: float
    max_improvement:  float
    cap_binds:        bool
    cpi_floor:        Optional[float]


@dataclass
class ContributionCapResult:
    """
    Result of the asymmetric thin-platform contribution cap.

    Attributes
    ----------
    cpi_uncapped      : blended guaranteed CPI before any cap.
    cpi_capped        : blended guaranteed CPI after applying the cap.
                        Equals cpi_uncapped when no cap binds.
    cap_applied       : True if any thin platform's floor is binding.
    thin_platforms    : platforms whose quality score triggered the cap check.
    platform_details  : {platform: PlatformCapDetail} for every thin platform.
    binding_platform  : platform whose floor is the active constraint.
                        None when cap does not bind.
    """
    cpi_uncapped:     float
    cpi_capped:       float
    cap_applied:      bool
    thin_platforms:   List[str]
    platform_details: Dict[str, PlatformCapDetail]
    binding_platform: Optional[str]

    def print_report(self) -> None:
        """Print a transparency disclosure for this cap result."""
        print("── Thin-Platform Contribution Cap ─────────────────────────────────")
        if not self.thin_platforms:
            print("  No thin platforms (all quality scores ≥ threshold).")
            print("  Cap not evaluated. Blended CPI: £{:.2f}".format(self.cpi_uncapped))
            print("───────────────────────────────────────────────────────────────────")
            return

        for p, det in self.platform_details.items():
            print(f"\n  {p}  (quality={det.quality_score:.2f} → THIN)")
            if det.direction == "worsens":
                print(f"    direction: WORSENS blend  (conservative — cap does NOT apply)")
                print(f"    blend without {p}: £{det.cpi_without:.2f}  "
                      f"blend with {p}: £{det.cpi_uncapped:.2f}  "
                      f"(blend RAISED by {abs(det.improvement_frac):.1%})")
            else:
                print(f"    direction: IMPROVES blend")
                print(f"    blend without {p}: £{det.cpi_without:.2f}  "
                      f"blend with {p}: £{det.cpi_uncapped:.2f}")
                print(f"    improvement: {det.improvement_frac:.1%}  "
                      f"(limit = {det.max_improvement:.1%})")
                if det.cap_binds:
                    print(f"    *** CAP BINDS ***  floor = £{det.cpi_floor:.2f} "
                          f"(£{det.cpi_without:.2f} × {1 - det.max_improvement:.2f})")
                else:
                    print(f"    cap does NOT bind  "
                          f"(improvement {det.improvement_frac:.1%} ≤ limit {det.max_improvement:.1%})")

        print()
        if self.cap_applied:
            print(f"  RESULT — CAP BINDS via '{self.binding_platform}':")
            print(f"    Uncapped blended CPI: £{self.cpi_uncapped:.2f}")
            print(f"    Capped  blended CPI:  £{self.cpi_capped:.2f}")
            print(f"    ⚠  Guarantee is shaped by the contribution cap.")
            print(f"       Disclose to commercial team before quoting.")
        else:
            print(f"  RESULT — cap does NOT bind.")
            print(f"    Blended CPI: £{self.cpi_uncapped:.2f}  (unmodified)")
        print("───────────────────────────────────────────────────────────────────")


def apply_contribution_cap(
    platform_results:       Dict[str, dict],
    quality_scores:         dict,
    cap_threshold:          float,
    cap_max_improvement:    float,
) -> ContributionCapResult:
    """
    Apply the asymmetric thin-platform contribution cap to a set of
    campaign_bootstrap_predict() results.

    Parameters
    ----------
    platform_results     : {platform: result_dict} from campaign_bootstrap_predict().
                           Each dict must have keys 'total_spend' and 'p20'.
    quality_scores       : {platform: QualityScore} from quality.py.
    cap_threshold        : quality score below which a platform is "thin".
    cap_max_improvement  : X — max fraction a thin platform may reduce the blended CPI.

    Returns
    -------
    ContributionCapResult
    """
    # Total spend and uncapped guarantee installs (uses p_guarantee if available, else p20)
    total_spend = sum(r["total_spend"]                    for r in platform_results.values())
    total_p20   = sum(r.get("p_guarantee", r["p20"])      for r in platform_results.values())

    if total_p20 <= 0 or total_spend <= 0:
        return ContributionCapResult(
            cpi_uncapped=float("nan"), cpi_capped=float("nan"),
            cap_applied=False, thin_platforms=[], platform_details={},
            binding_platform=None,
        )

    cpi_uncapped = total_spend / total_p20

    # Thin platforms: quality score below threshold
    thin_platforms = sorted(
        p for p in platform_results
        if p in quality_scores and quality_scores[p].score < cap_threshold
    )

    details: Dict[str, PlatformCapDetail] = {}
    binding_floors: List[Tuple[str, float]] = []   # (platform, floor_cpi) for binding caps

    for p in thin_platforms:
        r_p     = platform_results[p]
        p_spend = r_p["total_spend"]
        p_p20   = r_p.get("p_guarantee", r_p["p20"])
        q_score = quality_scores[p].score

        other_spend = total_spend - p_spend
        other_p20   = total_p20   - p_p20

        if other_p20 <= 0 or other_spend <= 0:
            # Cannot compute a meaningful "blend without p" — skip
            continue

        cpi_without = other_spend / other_p20

        # improvement_frac > 0  → p improves (lowers) the blend
        # improvement_frac < 0  → p worsens (raises) the blend
        improvement_frac = (cpi_without - cpi_uncapped) / cpi_without

        if improvement_frac > 0:
            # Platform IMPROVES the blend — check the cap
            direction = "improves"
            binds     = improvement_frac > cap_max_improvement
            floor_cpi = cpi_without * (1.0 - cap_max_improvement) if binds else None
            if binds and floor_cpi is not None:
                binding_floors.append((p, floor_cpi))
        else:
            # Platform WORSENS the blend — conservatism passes through, no cap
            direction = "worsens"
            binds     = False
            floor_cpi = None

        details[p] = PlatformCapDetail(
            platform=p,
            quality_score=q_score,
            direction=direction,
            cpi_without=cpi_without,
            cpi_uncapped=cpi_uncapped,
            improvement_frac=improvement_frac,
            max_improvement=cap_max_improvement,
            cap_binds=binds,
            cpi_floor=floor_cpi,
        )

    # Final CPI: take the most conservative (highest) floor if any bind
    if binding_floors:
        binding_platform, cpi_capped = max(binding_floors, key=lambda t: t[1])
        cap_applied = True
    else:
        binding_platform = None
        cpi_capped       = cpi_uncapped
        cap_applied      = False

    return ContributionCapResult(
        cpi_uncapped=cpi_uncapped,
        cpi_capped=cpi_capped,
        cap_applied=cap_applied,
        thin_platforms=thin_platforms,
        platform_details=details,
        binding_platform=binding_platform,
    )
