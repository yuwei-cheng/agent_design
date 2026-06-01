# Campaign-3 Stage II-B Integration Plan (P0-regression rules: vintage + flow-basis conventions)

> Derived from the campaign-3 Stage II-B rules workflow: 4 verified rule drafts (R-WINDOW-4C,
> R-ENDPOINT-4B, R-PCTSCALE, R-FLOW-BASIS), each adversarially verified by an independent
> break-finder + fix-verifier pair, integrated here under the campaign-2 decision policy.
> Targets: UID0093 (R-WINDOW-4C), UID0059 (R-ENDPOINT-4B), UID0124 (R-FLOW-BASIS),
> UID0113 (R-PCTSCALE — KILLED/DEFERRED this stage, see §4).
>
> Inputs: `output/campaign3/p0_regression_diagnosis.md`, `output/campaign3/p0_regression_diagnosis_full.json`
> (including the adversarial `verification` key — its corrections are incorporated, see §2),
> `output/campaign3/RULES_INTEGRATION_PLAN.md` (house style), `output/campaign3/full_run_48max.jsonl`
> (P0 baseline, 97/133), `output/campaign2/full_run_campaign2.jsonl` (4.7 baseline, 96/133).
>
> **Preconditions (do not apply any edit before these hold):**
> 1. The in-flight Stage II validation (R-SERIES + R-ROUND bundle) completes and its gate passes.
>    If Stage III (P2-PLANCHECK) lands first, that is fine — its edit regions (Phase 1 Step 1b,
>    Phase 4.6, `computed_interest_charge` entry) are disjoint from every Stage II-B anchor.
> 2. Every OLD-text block in §3 still matches `agent/skills/system_prompt.md` byte-for-byte at
>    apply time (offline check, $0). Anchors below are verified against the current working tree
>    (which already contains the Stage-II rule-7 June-anchor and FINAL_ANSWER Rule-3 edits).
> 3. The §6 ledger entries are written BEFORE the edits land.
>
> Date: 2026-06-01. All edits apply by **anchor text**, never by line number.

---

## 1. Decision summary

Decision policy (campaign discipline): ship only if the fix-verifier confirms `would_fix_targets`
AND the break-finder found no certain breaks; incorporate all required amendments from `amend`
verdicts; kill where either skeptic says kill or the amendments cannot be reconciled.

| Rule | Break-finder | Fix-verifier | Decision | Target | Expected Δ/run |
|---|---|---|---|---|---|
| R-WINDOW-4C | amend, fixes=true, **1 certain break (UID0036) in the as-drafted text** | amend, fixes=true, 1 likely break (UID0036) | **SHIP AMENDED** — both skeptics' text amendments incorporated and reconciled (§3 Edit 2); the certain break is closed by the single-period/multi-period split + terminal-settlement extension; paper re-verification of the combined text passes for all 9 named questions (§3.2.3) | UID0093 (90.83) | +0.7 |
| R-ENDPOINT-4B | amend, fixes=true, 0 certain/likely breaks | **ship**, fixes=true, 0 certain/likely breaks | **SHIP AS DRAFTED** + control-set and documentation amendments (no rule-text change required by either skeptic) | UID0059 (108.01) | +0.8 |
| R-PCTSCALE | amend, fixes=**false** standalone, **1 likely break (UID0085)** requiring a mandatory unverified rewrite | amend, fixes=**false** standalone; required companion (AVG-OUTSTANDING) does not exist | **KILL for Stage II-B (defer)** — fails the would_fix_targets policy gate standalone; the bundle that would satisfy it cannot be verified in this stage (§4) | UID0113 | +0 this stage |
| R-FLOW-BASIS | amend, fixes=true, 0 certain/likely breaks (2 possible: UID0042, UID0085) | amend, fixes=true, 0 certain/likely breaks | **SHIP AMENDED** — tightened CUMULATIVE definition + reported_per_year_series deference guard + control additions (§3 Edit 3) | UID0124 ([7.1, 82]) | +0.7 |

**Shipped: 3 (R-WINDOW-4C amended, R-ENDPOINT-4B amended, R-FLOW-BASIS amended). Killed/deferred: 1 (R-PCTSCALE).**

Why R-WINDOW-4C ships despite a "certain" break-finder finding: the certain break applies to the
**as-drafted** text only. The break-finder's own verdict was `amend` (not kill), its CRITICAL
amendment 1 (single-period vs multi-period split) closes the break by mechanism, and the
fix-verifier's amendments (terminal-settlement extension + pinned window edge) close the same
break by an independent mechanism. The combined text gives UID0036 **redundant** protection (it is
correct under BOTH the multi-period branch AND a misclassified single-period reading — §3.2.3),
which is strictly safer than either skeptic's amendment alone. The unamended draft is dead and
must never be applied.

---

## 2. Adversarial-verification corrections incorporated (from `p0_regression_diagnosis_full.json` → `verification`)

Every correction in the verification key that touches Stage II-B is incorporated as follows:

| Verification finding | How it is incorporated |
|---|---|
| **Overturned disposition — UID0124**: the "same basis / same table family" constraint is NOT invented; it is Printed-figure grounding rule 2; the fix must amend that rule, not add a standalone dictionary entry (two contradictory live rules = the UID0113 conflict pattern) | R-FLOW-BASIS is implemented as an amendment to rule 2 itself (§3 Edit 3); the standalone `time_period.dated_period_flow_basis` dictionary entry is intentionally NOT staged (kept only as a conditional follow-up if the Stage II-B fix check shows `write_plan` still imposing a grand-total constraint) |
| **Overturned disposition — UID0182** (R-SCOPE must become a no-full-match-gate amendment validated against UID0214) | R-SCOPE is not one of the 4 Stage II-B concepts; this remains an open item for a later stage. Recorded in §6 ledger requirements so it is not lost |
| R-WINDOW-4C controls mis-specified (phantom UID0033; UID0111 not a 4c user; real controls = UID0133 + UID0036; the age-out fallback must be retained or UID0133 breaks) | Final control set contains UID0133 and UID0036 (×3, hard gate) and no phantoms (all 35 runlist UIDs verified present in `officeqa_pro.csv`); the age-out fallback is retained and explicitly subordinated in the amended text |
| R-WINDOW-4C must also subordinate the "retroactive restatement / publisher's last printing" bullet (it independently mandates the UID0093 wrong answer) | The amended text replaces that bullet: restatements stay in the revision history everywhere, but a post-window restatement "never overturns a window-edge plateau" (single-period); the publisher's-last-printing clause is re-scoped to the multi-period branch where it is the GT convention |
| R-PCTSCALE control gaps (UID0207/UID0245/UID0085/UID0122) + missing decimal-request clause | Moot for this stage (R-PCTSCALE killed); recorded in §4 as mandatory inputs to any future revival |
| R-FLOW-BASIS: UID0218 must be a control | UID0218 is in the R-FLOW-BASIS control set |
| Flipper caveats: UID0121 (preds 2/6/2) and UID0036 (9.89/9.89/10.86) are 4.8 flippers; single-run breaks on them are not attributable | UID0036 runs ×3 with a ≥2/3 must-pass gate (it is now a *mechanistic* control, not a noise control — see §3.2.4); UID0121 runs ×1 with a mandatory ≥2-repeat re-run before any break is attributed |
| n=1 determinism: none of the regression UIDs appears in any 4.8 repeat runlist; UID0093's and UID0124's wrong answers have 4.7-era precedents | Expected gains use the verifier-discounted values (+0.7 / +0.8 / +0.7, not +0.8 each); all fix checks are ×3 with ≥2/3 gates |
| Aggregate risk band for new rules editing load-bearing prompt text: −1.0 to −2.0 for six rules | Stage II-B ships 3 of those 6 (two of which edit load-bearing rules); proportional risk band −0.5 to −1.0 used in §7 |
| P0 McNemar is a model+prompt comparison (no-full-match gate + atomic PDF writes are between-runs deltas) | Recorded in §6 ledger requirements; any campaign-3 report must state the two non-model deltas |

---

## 3. Final rule set + exact staged edits (implementation-ready)

> Apply in the order below (Edit 1 → Edit 2 → Edit 3). All three anchors are in
> `agent/skills/system_prompt.md`, are mutually disjoint, and are verified unique in the current
> working tree. Edit 1 is a pure append inside vintage rule 4b; Edit 2 replaces the rule-4c
> settlement block; Edit 3 is a pure append inside Printed-figure grounding rule 2. No dictionary
> edit lands in Stage II-B.

### 3.1 Edit 1 — R-ENDPOINT-4B: endpoint-representation consistency for multi-endpoint computations

**Decision: SHIP AS DRAFTED** (fix-verifier: ship; break-finder: amend with control/documentation
additions only — no rule-text change). | Fixes UID0059 (112.53% → 108.01%) | Risk: low

**Convention:** When a computation combines two or more endpoint values (CAGR, growth/change
between periods, ratio or difference of disjoint periods), every endpoint must be read in the same
representation — the metric's recurring table column, as printed, each endpoint from the earliest
bulletin whose column prints it. A footnote/prose disclosure of the same quantity at finer
precision is corroboration, never the sourceable endpoint. A later edition's coarser column print
of a number an earlier edition disclosed only in a footnote is a rounded representation, not a
"later revision". Inert when the question pins editions, when only one period's value is needed,
or when no footnote-vs-column split exists. Never weakens the publisher-flagged-revision rule or
the 4c/4d carve-outs. Footnote/prose-only series remain sourceable from their only printed form.

**Fix evidence (trace-verified by both skeptics):** UID0059's 4.8 trace computed both candidates
(A = footnote 0.375 → 112.53%; B = column 0.4 → 108.01% = GT) and rejected B by quoting rule 4b
verbatim. The new text contradicts each of the three rejection arguments in the model's own
vocabulary (it even reuses the model's phrase "rounded representation" and inverts its
conclusion). Corpus-verified: every column print of the FY1947 endpoint reads .4 (earliest =
1948_10); FY1950 = 3.6 → (3.6/0.4)^(1/3)−1 = 108.01% = GT exactly.

**EDIT — `agent/skills/system_prompt.md`, vintage rule 4b (currently lines 121–125). Pure append:
the 5 OLD lines are reproduced verbatim at the start of NEW; nothing is removed.**

OLD TEXT (must match verbatim, unique in file):

```markdown
   b. **Disjoint periods** (the computation needs only isolated periods separated by gaps —
      comparison endpoints, CAGR start/end values, two survey dates years apart): take each
      period's value from the EARLIEST bulletin that covers THAT period (its own
      contemporaneous first-print edition), even if a later bulletin prints several of the
      requested periods together. Do not adopt later revisions of any endpoint.
```

NEW TEXT:

```markdown
   b. **Disjoint periods** (the computation needs only isolated periods separated by gaps —
      comparison endpoints, CAGR start/end values, two survey dates years apart): take each
      period's value from the EARLIEST bulletin that covers THAT period (its own
      contemporaneous first-print edition), even if a later bulletin prints several of the
      requested periods together. Do not adopt later revisions of any endpoint.

      **Endpoint-representation consistency (multi-endpoint computations only).** When the
      computation combines two or more endpoint values (CAGR, growth or change between two
      periods, a ratio or difference of disjoint periods' values), every endpoint must be read
      in the SAME REPRESENTATION: the metric's recurring table column, as printed. Two
      clarifications of the first-print rule above:
      - "EARLIEST bulletin that covers THAT period" means the earliest bulletin whose recurring
        TABLE COLUMN prints that period's value for the metric. Whenever any covering edition
        prints the period's value in the recurring column, the endpoint is that column figure
        (taken from the earliest column-printing edition); a footnote or prose disclosure of
        the same quantity at finer precision (e.g. an exact-dollar footnote behind a
        one-decimal millions column) is corroboration of the column figure, never the
        sourceable endpoint — in particular, never the source for one endpoint while another
        endpoint of the same computation is read from a table column.
      - When a later edition's column prints, at coarser precision, the same number an earlier
        edition disclosed only in a footnote (the values agree up to the column's printed
        rounding), the column figure is a ROUNDED REPRESENTATION of that number, not a "later
        revision" — reading the endpoint from its earliest column print therefore does not
        violate the do-not-adopt-later-revisions sentence above. (Same agreement-up-to-rounding
        logic as Printed-figure grounding tie-breaker 4.)
      Scope guards: "representation" here means printed FORM (recurring column vs footnote or
      prose disclosure) — it is never a definitional or reporting-basis constraint (each
      endpoint keeps its own contemporaneous reported basis, including across a methodology
      change), and it never requires sourcing all endpoints from one single edition or table
      instance. This sub-rule is inert when the question pins specific editions, documents, or
      publications for the inputs, when the computation needs only one period's value, or when
      no endpoint has a footnote-vs-column representation split. It never weakens the
      publisher-flagged-revision rule (a flagged "r" / "final figures" revision of a column
      value still supersedes that column's first print) and never touches the 4c/4d carve-outs.
      If a period's value is never printed in any recurring table column (a footnote/prose-only
      series), that disclosure is its only printed form and is the endpoint.
```

**Amendments incorporated (all from the two skeptics; none change the rule text):**

- **Break-finder A1/A2**: UID0065 (prose-only endpoints + cross-methodology basis pair, 1.8) and
  UID0215 (prose-sourced auction amounts with a live competing table, 1016) added to controls —
  they exercise the prose-only fallback sentence and the basis-consistency guard in the two
  directions the original control set did not test.
- **Break-finder A3**: UID0133 and UID0036 listed as shared controls for THIS rule too (not only
  for R-WINDOW-4C), so a Stage II-B failure on them can be attributed by trace-diff.
- **Fix-verifier amendment**: UID0025 (footnote-as-definition + rule-2-hierarchy direction, 142)
  added to controls.
- **Break-finder A4 (documentation correction)**: the improvement-protection scan claim is
  restated as: zero currently-correct questions source a multi-endpoint value from a FOOTNOTE;
  three source multi-endpoint values from PROSE (UID0065, UID0215 — protected only by the
  fallback sentence and scope guards; UID0136 — numeric no-op). The original "footnote" wording
  understated the rule's prose surface.
- **Break-finder A5 (watched risk, no text change)**: UID0174 and UID0212 are currently correct
  only via cross-edition-consensus repair of first-print column cells. The consensus rules
  (untouched detectors) define what an edition actually prints, so no text change is needed — but
  if either flips in Stage II-B validation, attribute to the consensus rules first, never revert
  this edit on their account alone.
- **Fix-verifier factual correction**: UID0224's trace value is 2.61 (not 2.60); the protection
  arithmetic (2.64 vs GT 2.65) is unchanged.

**Improvement protection (verified):** UID0062 (flagged-revision rule explicitly preserved),
UID0237 (no footnote/column split), UID0219 (pinned edition → inert), UID0058 (single-period →
trigger absent), UID0013/UID0084/UID0121/UID0180 (no disjoint-endpoint trigger surface).

---

### 3.2 Edit 2 — R-WINDOW-4C (AMENDED): rule-4c settlement = single-period window-edge plateau / multi-period consistent-basis last printings

**Decision: SHIP AMENDED.** Both skeptics: amend, fixes=true. The as-drafted text is DEAD (it
deterministically breaks UID0036, a question correct on both models). The amended text below
incorporates and reconciles ALL required amendments from both skeptics. | Fixes UID0093
(90.82 → 90.83) | Risk: medium (load-bearing edit site)

#### 3.2.1 The reconciled convention

The dataset's GT convention for rule-4c survey series is NOT uniform "citation-era value" (the
draft's claim — falsified by the break-finder) and NOT uniform "publisher's final restatement". It
splits by an objective criterion both skeptics converged on:

- **Single-period extractions** (UID0093, UID0058): GT = the value settled at the ~2-year
  window edge. A window-edge plateau (≥3 consecutive identical in-window printings) is final;
  post-window benchmark restatements never overturn it. When no plateau exists at the edge,
  tracking extends to terminal settlement (old semantics).
- **Multi-period comparisons of the same survey series** (UID0036, UID0133): GT = the
  publisher's latest printings of every compared period, on a consistent reporting basis —
  including post-window benchmark restatements.

#### 3.2.2 Amendments incorporated and how they reconcile

| Amendment | Source | How incorporated |
|---|---|---|
| Single-period vs multi-period split; re-add the publisher's-last-printing sentence as the multi-period operative clause | Break-finder A1 (CRITICAL) | Dedicated MULTI-PERIOD bullet; plateau bullets open with "For a question that needs the series at a single period" |
| Extension (no-plateau case) must track to TERMINAL settlement (old semantics), never stop at the first 3-run | Fix-verifier A1 | The single-period extension bullet uses the old "longest unbroken terminal run, never revised again afterward" definition; runs revised again (incl. by benchmark restatements) are local plateaus |
| Pin the window edge to the publication-date reading: editions through `(Y+2)_12` for post-1983 data; state that this governs settlement even though the candidate-list table ends at `(Y+2)_03` | Fix-verifier A2 | Dedicated "settlement window" bullet. **Load-bearing**: under a `(Y+2)_03` edge, UID0093's 90,833 has 1 in-window printing → extension → terminal 90,815 → fix fails |
| Restatements stay in the revision history during extensions; only their power to overturn a window-edge plateau is removed | Fix-verifier A3 | "Within the window, the latest revision wins" bullet: restatements are part of the revision history "inside the window or beyond it"; their ONLY limitation is the single-period plateau rule |
| Fix the self-contradictory extension parenthetical ("the value is still changing" is false for stable-but-short histories) | Break-finder A4 | Parenthetical reads "the printed history is too short or still changing" |
| Retain and subordinate the age-out fallback (UID0133/UID0019/UID0044 depend on it) | Verification key + both skeptics | Dedicated fallback bullet, explicitly subordinate to the plateau test for single-period questions |
| UID0036 reclassified from noise-flipper control to must-pass mechanistic control (×3, ≥2/3 gate at 9.89; any 10.86 must be trace-checked for which 4c branch was cited) | Break-finder A2 + Fix-verifier A5 | §5 runlist + gates |
| Add UID0019 and UID0044 to controls (UID0168 optional, omitted for cost) | Break-finder A3 + Fix-verifier A4 | §5 runlist |
| Correct the UID0133 factual description (CY2002 endpoint: 3-printing in-window plateau per the fix-verifier's corpus grep / 2-printing age-out per the break-finder; the two accounts disagree, but ALL routes — plateau, age-out, multi-period — converge on 2,066,131, so the disagreement is not load-bearing) | Fix-verifier A6 | Recorded here; UID0133 is a control either way |
| Correct the convention-basis claim before it reaches LEDGER.md (recording "GT never derives from post-benchmark restatements" would propagate a falsified claim) | Break-finder A5 | §6 ledger entry records the SPLIT convention of §3.2.1 |
| Re-verify the anchor byte-for-byte at apply time | Both | §0 preconditions + apply script requirement |

#### 3.2.3 Paper re-verification of the combined text (mandated by fix-verifier A5)

Performed against the revision histories the skeptics established from traces and corpus greps:

| Question | Branch taken under the amended text | Outcome |
|---|---|---|
| UID0093 (fix, single-period CY1986) | Window edge `1988_12`; 90,833 prints 1988_03/06/09/12 → 4-printing window-edge plateau → settled; 90,815 (1989_06, +2.5y) never overturns | **90.83 = GT** ✓ |
| UID0058 (improvement, single-period Dec-2000) | Window edge `2002_12`; the silent 2002_03 revision holds 2002_03→2002_12 (≥3 in-window printings) → plateau → revised value adopted | **44,174 = GT** ✓ |
| UID0036 (control, multi-period 2001 vs 2008) | Multi-period branch → publisher's latest printings → 923,501. Redundant: even misclassified as single-period, no plateau at the 2003_12 edge (895,406 ×1) → extension → terminal settlement (895,406 revised again 2006_06 → local plateau) → 923,501 | **9.89 = GT** ✓ (the as-drafted break is closed by BOTH branches) |
| UID0133 (control, multi-period 2002 vs 2012) | Multi-period branch → last printings 2,066,131 / 4,526,138. Redundant: single-period reading also converges (plateau or age-out → 2,066,131; age-out → 4,526,138) | **78.42 = GT** ✓ |
| UID0019 (control, single-period, 2 printings) | No plateau (history too short) → extension → ages out → age-out fallback → last printing | **1169.41 = GT** ✓ |
| UID0044 (control, single printing) | Age-out fallback | **1461 = GT** ✓ |
| UID0062 (improvement) | Ledger data → untouched 4c scope clause excludes it; flagged-revision rule (consensus rule 4, untouched) decides | **6244 = GT** ✓ |
| UID0237 (improvement) | Ledger data → untouched scope clause excludes it | **0.03 = GT** ✓ |
| UID0219 (improvement) | Pinned edition → vintage rule 1 governs before rule 4 | **4.2 = GT** ✓ |

#### 3.2.4 The edit

**EDIT — `agent/skills/system_prompt.md`, vintage rule 4c settlement block (currently lines
150–169: the "When the carve-out fires..." lead paragraph + its four bullets). The carve-out's
scope/trigger clauses (lines 127–148), the Operational requirement paragraph (lines 171–175), the
4d carve-out, and Cross-edition consensus rule 4 (lines 286–291) are NOT touched.**

OLD TEXT (must match verbatim, unique in file):

```markdown
      **When the carve-out fires, use the SETTLED value**, determined by tracking the period's
      printed value forward edition-by-edition until settlement — extending PAST the standard
      candidate window if needed (the window bounds where to search for data, never how far to
      follow a preliminary or revised figure to settlement; non-convergence at the window edge is
      not evidence of non-convergence):
      - **Settled** = the value the LATEST editions still reprinting the period agree on (the
        longest unbroken run of consecutive identical printings, never revised again afterward).
        A figure that repeats across two editions but is subsequently revised again is a local
        plateau, not settlement.
      - If the period STOPS being printed (it ages out of the table's columns or the table is
        discontinued from the Bulletin), the figure in the LAST edition that prints the period is
        the settled value — including when only a single revised printing exists.
      - A retroactive restatement of the period printed by the publisher in the same table family
        (including reporting-scope or coverage changes applied retroactively to that period) is
        part of the revision history; never use the structural-reclassification rule to exclude
        it. The publisher's last printing of a period is its final characterization of that
        period's value, and using it keeps multi-period comparisons on a consistent reporting
        basis.
      - If later editions never revise the first print, or revisions never settle while the series
        is still being republished, keep the first print.
```

NEW TEXT:

```markdown
      **When the carve-out fires, use the SETTLED value.** Settlement is determined by tracking
      the period's printed value forward edition-by-edition; how far to track and where to stop
      depend on whether the question needs the series at a SINGLE period or COMPARES the same
      series across MULTIPLE periods:
      - **The settlement window.** For settlement judgment, "in-window" means editions published
        up to ~2 years after the END of the data period — for post-1983 data on a period ending
        in year Y, editions through `(Y+2)_12`; for pre-1983 data, the monthly issues published
        within ~2 years of the period end. This definition governs how settlement is JUDGED even
        though the candidate-list table's sweep prescription ends earlier (at `(Y+2)_03`):
        revision sweeps for series in this class must reach at least this window edge.
      - **Within the window, the latest revision wins.** A figure that repeats across in-window
        editions but is revised again by a LATER in-window edition is a local plateau, not
        settlement — track to the window edge before judging. Retroactive restatements and
        reporting-scope/coverage changes the publisher applies to the period — silent or flagged,
        inside the window or beyond it — are always part of the revision history; never use the
        structural-reclassification rule to exclude them. Their ONLY limitation is the
        single-period plateau rule below: a post-window restatement never overturns a
        window-edge plateau.
      - **SINGLE-PERIOD questions — a window-edge plateau IS the settled value.** For a question
        that needs the series at a single period: if, at the window edge, the latest 3 or more
        consecutive in-window editions print identical values, that value is settled — stop; do
        NOT continue tracking past the window. A revision that first appears in an edition
        published MORE than ~2 years after the end of the data period (a post-benchmark
        restatement) never overturns a plateau that was stable at the window edge — no matter
        how long the later value persists or whether it is the last value the publisher ever
        prints for the period.
      - **SINGLE-PERIOD questions — extension to terminal settlement when unsettled at the
        edge.** When no window-edge plateau exists (fewer than 3 consecutive identical printings
        at the window edge — the printed history is too short or still changing), keep tracking
        forward past the window to terminal settlement: the value the LATEST editions still
        reprinting the period agree on (the longest unbroken terminal run of consecutive
        identical printings, never revised again afterward). During such an extension, a run
        that is subsequently revised again — including by a post-window benchmark restatement —
        is a local plateau, not settlement. An extension never re-opens a value that already met
        the window-edge plateau test.
      - **MULTI-PERIOD comparisons of the same survey series** (a change, difference, ratio,
        growth rate, CAGR, or regression across two or more periods of the same
        externally-reported series): track EACH compared period to the publisher's latest
        printings (terminal settlement, exactly as in the extension bullet above). The
        publisher's last printing of a period is its final characterization of that period's
        value, and using it keeps multi-period comparisons on a consistent reporting basis —
        when one late edition prints all compared periods, prefer taking them all from it. A
        post-window benchmark restatement applied to the compared periods IS adopted here; the
        single-period window-edge plateau rule never applies to multi-period comparisons.
      - **Age-out fallback (subordinate to the rules above).** If the period STOPS being printed
        (it ages out of the table's columns or the table is discontinued from the Bulletin)
        before settlement is reached under the applicable rule above, the figure in the LAST
        edition that prints the period is the settled value — including when only a single
        revised printing exists. For a single-period question this fallback applies ONLY when no
        window-edge plateau exists; it never overrides one.
      - If later editions never revise the first print, or revisions never settle while the series
        is still being republished, keep the first print.
```

**Residual risks (carried forward, with mitigations):**

1. **Load-bearing edit site.** This replaces a 20-line block that 7 currently-correct questions'
   traces cite (UID0036, UID0058, UID0062, UID0133, UID0019, UID0044, UID0168 are the complete
   set where 4c fires, per the break-finder's 133-trace sweep). All 7 except optional UID0168 are
   controls; all are protected by mechanism (§3.2.3), not by control luck.
2. **Window-edge dependency.** The UID0093 fix requires the model to honor the `(Y+2)_12` edge
   pinning. Fix-check failures must be trace-checked for which edge the model used before any
   redesign.
3. **Single/multi-period classification.** A model that misclassifies a multi-period question as
   single-period still converges (redundant protection, §3.2.3); a model that misclassifies a
   single-period question as multi-period would track UID0093 to 90,815 (wrong). The bullet
   wording defines multi-period narrowly ("two or more periods of the same externally-reported
   series" in a change/ratio/CAGR/regression) so single-period extractions cannot match it.
4. **Flagged post-window restatement vs plateau** (no dev question hits this combination): the
   plateau now wins. Watch Stage II-B traces for any question citing consensus rule 4 to defeat a
   plateau.
5. **Operational requirement untouched** (minimal-edit discipline): its sweep mandate ("beyond
   the window if the value is still changing at the edge") is a minimum, not a stop order; the
   multi-period bullet itself licenses the further sweep that UID0036/UID0133 need. If Stage II-B
   traces show searchers refusing to sweep past the window for multi-period questions, the
   prepared follow-up is one sentence in the Operational requirement ("...or the question
   compares multiple periods of the series").

---

### 3.3 Edit 3 — R-FLOW-BASIS (AMENDED): flow-vs-cumulative basis carve-out inside Printed-figure grounding rule 2

**Decision: SHIP AMENDED.** Both skeptics: amend, fixes=true, 0 certain/likely breaks. The
amendments close the two `possible` breaks (UID0042, UID0085 — FY-rows-read-for-CY-requests
misclassified as "cumulative") and the Stage-II dictionary-entry conflict. | Fixes UID0124
([0.4, 1967] → [7.1, 82]) | Risk: medium (load-bearing edit site)

**Fix evidence (trace-verified by both skeptics):** UID0124's 4.8 trace cites rule 2 by name at
the exact wrong decision ("SBN-1 (by-series + grand Total) beats combining SBN-2+SBN-3 —
same-table-family rule"); the searchers labeled SBN-1 as cumulative and never extracted the
monthly flows. The carve-out negates that sentence verbatim and names the exact sibling-table
pattern (by-series breakdown + all-series total). All four GT inputs exist in the two bulletins
the 4.8 run already selected; the 4.7 trace proves the post-fix pipeline end-to-end. The
implementation amends rule 2 itself per the verification key's overturned UID0124 disposition (a
standalone dictionary entry would leave two contradictory rules live).

**Amendments incorporated:**

- **Break-finder A1 (text)**: the CUMULATIVE definition is now exhaustive — ONLY (a) life-to-date
  / since-inception / cumulative-through-date accumulation, or (b) a year-to-date column read for
  a single-month request. A printed annual total on the publisher's own reporting basis (e.g. an
  FY-labeled row read for a CY request) is NEVER cumulative under this carve-out. Closes the
  UID0042 / UID0085 break path (their only sources are FY-basis FFO-5 rows, which the draft's
  "accumulation span starts before the requested period" wording would have rejected).
- **Break-finder A3 (text)**: explicit deference guard (iv) for the Stage-II entry
  `time_period.reported_per_year_series` — when its CY/FY clause applies, this carve-out is
  silent and is never a "do not use fiscal-year data" prohibition. Prevents recreating the
  two-contradictory-rules pattern on UID0216-class questions.
- **Break-finder A2 (controls)**: UID0042 and UID0085 added to controls (the only two
  currently-correct questions whose winning answers read FY rows for CY-worded flow requests).
- **Break-finder A4 (controls, optional → included)**: UID0211 added as the cheapest
  over-application canary inside the exact SBN table family.
- **Fix-verifier amendment (controls)**: UID0053, UID0103, UID0233 added — with UID0094, UID0101,
  UID0190 already present, ALL SIX currently-correct rule-2 citers are now controls (the
  proposal's own risk list named them as the real break surface but controlled only three).
- **Conditional follow-up retained (no edit now)**: if the UID0124 fix check passes the gate but
  traces show `write_plan` still imposing a single-table grand-total constraint, stage the
  `time_period.dated_period_flow_basis` dictionary entry restating this carve-out — as a separate
  later edit with its own controls, never in Stage II-B.

**EDIT — `agent/skills/system_prompt.md`, Printed-figure grounding rule 2 "Calendar/fiscal basis"
(closing lines, currently lines 735–737). Pure append: the 3 OLD lines are reproduced verbatim at
the start of NEW; nothing is removed.**

OLD TEXT (must match verbatim, unique in file; note it ends at the end of line 737 — the
following section "3. \"As reported\" narrative figures..." is untouched):

```markdown
     with a printed total from a different table family, and never mix bases across the series
     of one computation. Source each period's values via the existing vintage precedence.
   For ratios, the numerator and denominator must always be on the same basis.
```

NEW TEXT:

```markdown
     with a printed total from a different table family, and never mix bases across the series
     of one computation. Source each period's values via the existing vintage precedence.
   For ratios, the numerator and denominator must always be on the same basis.
   - Flow-vs-cumulative basis carve-out (limits the same-table-family preference and the
     same-basis requirements above). "Basis" also distinguishes period flows from cumulative
     totals: a printed value is on the PERIOD-FLOW basis when the span it accumulates over is
     exactly the requested period; a printed value is CUMULATIVE under this carve-out ONLY when
     it is (a) a life-to-date / since-inception / cumulative-through-date accumulation, or (b) a
     year-to-date column read for a question whose requested period is a single month. Nothing
     else is cumulative here: in particular, a printed annual total on the publisher's own
     reporting basis (e.g. a fiscal-year-labeled row read for a calendar-year request) is NEVER
     cumulative under this carve-out — cross-basis annual rows remain governed by the existing
     preferences (a)-(c), the single-series published-basis fallback above, and the "reported
     per-year values" dictionary entry (time_period.reported_per_year_series). When a question
     asks for a FLOW metric (redemptions, sales, issues, receipts, outlays, expenditures —
     activity measures) "in/for/during [a dated period]", or for a change or share of such a
     metric "from [period] to [period]", the dated periods denote PERIOD FLOWS — never
     cumulative totals as of those dates — unless the question itself says "cumulative",
     "through", "as of", or "to date". A cumulative table is therefore on the WRONG basis for
     such a question: it can never satisfy preference (a), and the same-table-family preference
     NEVER justifies switching a flow metric from a by-period table to a cumulative table. When
     the by-period flows exist only across sibling tables of one recurring section (e.g. a
     by-series breakdown table plus an all-series-total table), a part/total share takes its
     numerator and denominator from those two sibling tables — both as printed period flows for
     the same period; this pairing counts as same-table-family sourcing under preference (b) and
     beats any single cumulative table. Sibling pairing is a fallback only: when one table
     prints all required series as period flows, use that single table. Never construct a
     period flow by differencing cumulative snapshots when any by-period table prints the flow.
     Inapplicability guards: (i) STOCK/level metrics (holdings, amounts outstanding, positions,
     balances, "held by" quantities) as of a date are point-in-time snapshots, not flows — this
     carve-out never applies to them and never converts a stock reading into a flow reading.
     (ii) When the question itself pairs a flow numerator with a stock denominator (e.g. a
     redemption or turnover rate measured against an amount outstanding), honor the question's
     own pairing; the same-basis requirement then means both components refer to the same
     period(s), never that the stock component must be re-sourced as a flow. (iii) When no
     candidate source is cumulative (all candidates print by-period values, or the only
     available source prints published-basis annual rows), this carve-out is silent — the
     existing preferences, the published-basis fallback, term-of-art dictionary entries, and
     verbatim-label rules govern which source wins unchanged. (iv) When the "reported per-year
     values" entry (time_period.reported_per_year_series) applies — the question carries the
     publisher "reported" qualifier and the recurring table's only one-row-per-year series is on
     the publisher's basis — that entry governs and this carve-out is silent; this carve-out is
     never a "do not use fiscal-year data" prohibition.
```

**Paper re-verification of the amended text:**

| Question | Behavior under the amended text | Outcome |
|---|---|---|
| UID0124 (fix) | SBN-1 is "Cumulative through Mar. 31" = definition (a) → cumulative → can never win; sibling pairing SBN-3 + SBN-2 licensed and preferred | **[7.1, 82] = GT** ✓ |
| UID0042 (new control) | FFO-5 FY2020 row read for "calendar year 2020" = published-basis annual row → NEVER cumulative → existing fallback governs | **1.172** stays ✓ |
| UID0085 (new control) | FY-basis FFO-5 rows for CY2018/CY2019 share change → never cumulative → fallback governs | **0.068** stays ✓ |
| UID0218 / UID0211 (controls) | Carve-out reinforces the existing rejection of the cumulative tables | **14.04% / 4965.8** stay ✓ |
| UID0216 (watch-only, currently wrong) | Guard (iv): reported_per_year_series governs; no contradictory mandate | possible upside, not counted |
| 8 P0 improvements | 5 stock questions → guard (i); UID0062/UID0013 → FY rows for FY requests = period flows (mandates existing behavior); UID0084 → guard (iii) silent | all protected ✓ |

**Improvement protection:** structural, not control luck — guard (i) excludes the five stock
improvements; the carve-out's definition classifies UID0062/UID0013's printed annual FY totals as
period flows (their accumulation span IS the requested period); guard (iii) keeps it silent for
UID0084. Per the cross-analysis §3 Group 2, no improvement is produced by switching a flow metric
to a cumulative table — this 4.8 face is purely net-negative, so constraining it cannot pay back
any win.

---

## 4. Killed this stage: R-PCTSCALE (deferred, with revival path)

**Decision: KILL for Stage II-B.** The decision policy requires the fix-verifier to confirm
`would_fix_targets`; both skeptics returned **false** (standalone). Three independent blockers:

1. **Standalone it fixes nothing.** Forced onto the percent scale, 4.8's committed averaging
   (12-month mean) yields −18.24, not GT −17.69. Reaching GT requires the AVG-OUTSTANDING
   companion ((begin+end)/2 construction). UID0113's score stays 0.0.
2. **The required companion does not exist.** `output/campaign3/` contains no staged, drafted, or
   skeptic-verified AVG-OUTSTANDING edit. The house policy (R-ROUND precedent) ships
   fixes-nothing-standalone rules ONLY inside a verified bundle; the bundle cannot be verified in
   this stage.
3. **A likely break with a mandatory unverified rewrite.** The break-finder found UID0085
   (7/7 stable-correct, GT 0.068 = the pp-scale value despite an "as a decimal" phrase) is likely
   broken by the drafted decimal-wins clause, and requires a rewrite (its amendment A1) that
   inverts part of the drafted text. That rewrite has not been through any skeptic pass.

Additional defects that must be fixed before revival (recorded so they are not rediscovered):

- The improvement-protection claim "the entry does not surface for UID0237/UID0219" is **false**
  (verified with the real `finance_terminology.lookup()`); protection is gate-based only. UID0237
  ×3 and UID0219 must be controls of any revival.
- Three of the drafted controls (UID0086, UID0101, UID0148) never surface the entry and give zero
  signal; replace with UID0220, UID0004, UID0134; add UID0184 (strongest unlisted double-scaling
  surface).
- The exposure scan undercounts: the entry surfaces for 37/133 questions (28 currently correct),
  including bare-"difference" questions with no percent wording.
- The verification key's risk item also mandates UID0207, UID0245, UID0122 as controls and an
  explicit decimal-request-defeats-×100 clause.

**Pre-staged file `output/campaign3/staged_edit_R-PCTSCALE.yaml` must NOT be applied.** It is the
unamended draft. Mark it superseded (do not delete — it documents the draft the skeptics reviewed).

**Revival path (a later stage, after Stage II-B settles):** (1) draft + verify the AVG-OUTSTANDING
companion (guards: applies only to a time series of end-of-period balances across the requested
year; never to maturity-distribution snapshots — protects UID0121); (2) apply the UID0085 A1
rewrite to R-PCTSCALE; (3) run BOTH skeptics on the two-edit bundle; (4) ship only as the bundle,
gated on UID0113 ×3 ≥2/3 at −17.69, with the corrected control set. Expected gain if revived: +0.6.
Until then, UID0113 stays a watch-only control in Stage II-B (R-FLOW-BASIS risk: its basis
expansion must not block the future fix — the −17.69 fix check doubles as the interference
detector).

---

## 5. Combined validation runlist, gates, and attribution

> Runlist JSON: `output/campaign3/runlist_stage2b.json`. All runs on opus-4-8, effort=max (the P0
> config), via `python3 agent/run.py --uids ... --concurrency ...`. Baseline for every
> stay-correct expectation = `output/campaign3/full_run_48max.jsonl`.

### 5.1 Application + run order

1. Offline ($0): re-verify all three OLD-text anchors byte-for-byte; write §6 ledger entries.
2. Apply Edit 1 (R-ENDPOINT-4B), Edit 2 (R-WINDOW-4C), Edit 3 (R-FLOW-BASIS) — anchor-text
   replacement, in that order.
3. Smoke pair (UID0001, UID0003) ×1 — must be 2/2 with 100% parsing before anything else runs.
4. Fix checks ×3 each: UID0093, UID0059, UID0124. Hard mechanistic control ×3: UID0036.
5. All other controls ×1 (31 questions).

The three rules land as ONE stage (deviation from one-rule-at-a-time, same justification as the
campaign's Stage-II bundle): their trigger surfaces are textually disjoint (4c settlement language
vs 4b endpoint-representation language vs rule-2 flow/cumulative language), every control failure
is attributable by trace-diff (§5.4), and 6 controls are shared across rules so the combined run
is ~30% cheaper than three sequential stages. Fallback if attribution ever fails in practice:
revert ALL of Stage II-B, then re-land sequentially (Edit 1+2 first, Edit 3 second).

### 5.2 Fix gates

| UID | Runs | Gate | Wrong answer to watch (diagnosis) |
|---|---|---|---|
| UID0093 | ×3 | ≥2/3 print FINAL_ANSWER 90.83 | 90.82 = post-window restatement adopted → trace-check which window edge the model used |
| UID0059 | ×3 | ≥2/3 print 108.01 | 112.53 = footnote endpoint → trace-check whether rule 4b or the new sub-block was cited |
| UID0124 | ×3 | ≥2/3 print [7.1, 82] | [0.4, 1967] = cumulative SBN-1 → trace-check whether the carve-out reached `write_plan` |

### 5.3 Control gates

| Class | UIDs | Gate |
|---|---|---|
| Hard mechanistic control (R-WINDOW-4C) | UID0036 ×3 | ≥2/3 print 9.89. Any 10.86 → trace-check which 4c branch was cited (multi-period vs single-period extension) BEFORE any verdict |
| 8 P0 improvements (anti-overfit discipline) | UID0013, UID0058, UID0062, UID0084, UID0121, UID0180, UID0219, UID0237 ×1 | 0 breaks. UID0121 is a known 4.8 flipper: a single-run miss requires ≥2 re-runs before it counts |
| Rule-4c users (R-WINDOW-4C surface) | UID0133, UID0019, UID0044 ×1 | must stay 78.42 / 1169.41 / 1461 |
| Rule-4b users (R-ENDPOINT-4B surface) | UID0213, UID0224, UID0025, UID0065, UID0215 ×1 | must stay −550.3 / 2.65 / 142 / 1.8 / 1016 |
| Rule-2 citers (R-FLOW-BASIS surface) | UID0053, UID0094, UID0101, UID0103, UID0190, UID0233 ×1 | 0 breaks (all six currently-correct rule-2 citers) |
| Flow-trigger surface (R-FLOW-BASIS) | UID0042, UID0077, UID0085, UID0111, UID0211, UID0218, UID0222 ×1 | 0 breaks (UID0042/UID0085 are the FY-for-CY class; UID0218/UID0211 the SBN class) |
| Watch-only (already wrong on 4.8 — cannot break, watch for damage/upside) | UID0113, UID0216 ×1 | UID0113: must not show new flow-basis interference with its future R-PCTSCALE fix; UID0216: possible reported_per_year_series upside, not counted |
| Smoke | UID0001, UID0003 ×1 | 2/2 correct, parsing 100% |

**Stage gate:** all three fix gates pass AND UID0036 gate passes AND 0 systematic control breaks.
A single non-flipper control flip → re-run that control once (≥2 repeats for UID0121/UID0036
class); 2+ breaks attributable to one rule, or any repeated break → revert that rule's edit only
(see §5.4), keep the others, re-run that rule's controls.

### 5.4 Attribution protocol (trace-diff before any revert)

For any control failure, diff the failing trace against its `full_run_48max` trace
(`output/campaign2/regression_diagnosis_workflow.js` workflow) and attribute by which NEW text is
cited at the diverging decision:

| Cited language | Attribute to | Revert |
|---|---|---|
| Settlement window / window-edge plateau / terminal settlement / multi-period comparison (4c) | R-WINDOW-4C | Edit 2 |
| Endpoint representation / column vs footnote / rounded representation (4b sub-block) | R-ENDPOINT-4B | Edit 1 |
| Flow vs cumulative basis / sibling pairing / carve-out guards (rule 2) | R-FLOW-BASIS | Edit 3 |
| None of the new text (e.g. consensus-repair change on UID0174/UID0212-class, search variance) | Pre-existing behavior / noise | nothing — re-run |

Shared controls and their primary exposure: UID0058/UID0062/UID0219/UID0237 (W4C + E4B + FLB),
UID0133/UID0036 (W4C + E4B), UID0013/UID0084/UID0121/UID0180 (FLB only among Stage II-B rules).

### 5.5 Run accounting

| What | Question-runs |
|---|---|
| Smoke (UID0001, UID0003) ×1 | 2 |
| Fix checks (UID0093, UID0059, UID0124) ×3 | 9 |
| Hard mechanistic control UID0036 ×3 | 3 |
| Remaining 31 controls ×1 | 31 |
| **Total** | **45** |

---

## 6. Ledger requirements (write to `output/campaign3/LEDGER.md` BEFORE the edits land)

1. **R-WINDOW-4C convention basis (corrected — do NOT record the draft's claim):** the dataset GT
   convention for rule-4c survey series is SPLIT: single-period extractions use the value settled
   at the ~2-year window edge (UID0093: the +2.5-year restatement is rejected); multi-period
   comparisons use the publisher's latest consistent-basis printings (UID0036: the +4.5-year
   benchmark restatement is REQUIRED; UID0133 same). The draft's uniform "GT never derives from
   post-benchmark restatements" claim is falsified by UID0036/UID0133 and must never enter the
   ledger. If a future/competition single-period question's GT genuinely derives from a
   post-benchmark restatement, this rule locks in the wrong answer — re-examine the split before
   adding exceptions.
2. **R-WINDOW-4C edit-history note:** this edit re-scopes (for single-period questions only) the
   track-past-window semantics that the campaign-1 B1 edit introduced; UID0058/UID0133/UID0036
   (that edit's targets) remain protected by mechanism — see §3.2.3.
3. **R-ENDPOINT-4B convention basis:** column-over-footnote endpoint representation; complementary
   to (never weakening) the publisher-flagged-revision rule. Scan result recorded honestly: zero
   footnote-sourced multi-endpoint questions among currently-correct; three prose-sourced
   (UID0065/UID0215/UID0136) protected by the fallback sentence.
4. **R-FLOW-BASIS implementation note:** implements the verification key's overturned UID0124
   disposition (rule-2 amendment, NOT a standalone dictionary entry). The conditional
   `time_period.dated_period_flow_basis` follow-up entry exists only as a contingency and must
   never be staged while the rule-2 carve-out is live without removing one of them.
5. **R-PCTSCALE deferral record:** killed this stage (fails would_fix_targets standalone; companion
   unstaged; UID0085 likely break). `staged_edit_R-PCTSCALE.yaml` marked superseded. Revival
   requires the §4 path. Standalone score contribution if ever applied alone: ~0 (must never be
   counted as +0.6).
6. **P0 attribution caveat (from the verification key):** the P0 McNemar (+8/−7) is a model+prompt
   comparison — the no-full-match gate (commit 496f753) and the atomic-PDF-write change landed
   between the two runs. Any campaign-3 report built on the P0 diff must state this. The UID0182
   regression in particular is confounded; its R-SCOPE fix (not in Stage II-B) must be designed as
   a no-full-match-gate amendment validated against UID0214 + UID0182.

---

## 7. Estimated validation cost and expected gain

**Cost** (house basis: A-class ~$2.31–2.66, C-class ~$3.01–3.37, smoke ~$2.10 per question-run):

| Item | Runs | Est. cost |
|---|---|---|
| Smoke | 2 | ~$4 |
| Fix checks (×3 ×3 UIDs) | 9 | ~$29 |
| UID0036 hard control ×3 | 3 | ~$10 |
| Controls ×1 | 31 | ~$92 |
| Offline anchor checks + ledger | 0 | $0 |
| **Stage II-B total** | **45** | **~$135 (range $105–155)** |

(The eventual confirmation full run is shared with campaign measurement, as in the house plan, and
is not Stage II-B validation overhead.)

**Expected gain per full run:**

| Source | Δ questions |
|---|---|
| UID0093 (R-WINDOW-4C; n=1-determinism discounted) | +0.7 |
| UID0059 (R-ENDPOINT-4B) | +0.8 |
| UID0124 (R-FLOW-BASIS; n=1-determinism discounted, 4.7-era precedent exists) | +0.7 |
| UID0113 (R-PCTSCALE killed) | +0 |
| UID0216 upside (R-FLOW-BASIS guard iv + Stage-II entry; unverified) | +0 to +1 (not counted) |
| Misapplication risk (3 gated rules, 2 at load-bearing edit sites; proportional share of the verifier's −1.0 to −2.0 six-rule band) | −0.5 to −1.0 |
| **Net expectation** | **+1.2 to +1.7 questions (~+0.9 to +1.3pp); point estimate +1.5** |

Equally important (campaign-2 lesson): all three rules convert arbitration coin-flips into
deterministic rule-following, so post-integration consistency on the repeat runlists should rise —
the better predictor of unseen-set transfer than the headline number.

---

## 8. What was explicitly REJECTED during Stage II-B integration (do not resurrect without new evidence)

- **R-WINDOW-4C as drafted** — deterministically breaks UID0036 (its extension-termination clause
  mandates the known wrong answer 10.86); both skeptics' amendments are mandatory.
- **The draft's "GT never derives from post-benchmark restatements" convention claim** —
  falsified (UID0036/UID0133 GTs require post-benchmark restatements). The split convention
  (§3.2.1) is the recorded basis.
- **R-PCTSCALE in any standalone form** — provably fixes nothing alone; ships only as a verified
  bundle with a (not yet existing) AVG-OUTSTANDING companion, after the UID0085 rewrite.
- **A standalone `time_period.dated_period_flow_basis` dictionary entry** (the original UID0124
  disposition) — overturned by the adversarial verification: it would leave two contradictory
  rules live (the UID0113 conflict pattern). The rule-2 amendment is the single authority.
- **The draft R-FLOW-BASIS cumulative definition** ("accumulation span starts before the requested
  period") — literally classifies FY-rows-read-for-CY-requests as cumulative and would break
  UID0042/UID0085; the exhaustive two-case definition replaces it.
- **Treating UID0036 as a noisy flipper control** — under the unamended W4C draft its
  rule-mandated answer is deterministic-wrong; it is a mechanistic ≥2/3 must-pass control.
- **Dropping the age-out fallback or the keep-first-print bullet from rule 4c** — UID0133 (CY2012),
  UID0019, UID0044 depend on them.
