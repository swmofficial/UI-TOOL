# RESEARCH — where every threshold comes from

Each number in [`ui_audit/score.py`](ui_audit/score.py) is tagged **SOURCED** or
**CONVENTION**. This file is the evidence behind those tags.

The distinction is load-bearing. A CONVENTION threshold is our judgement: defensible,
tuned, worth arguing with, and **the finding built on it must not be worded as though a
study backs the number**. A SOURCED threshold cites a standard or a peer-reviewed
result, and the finding may say so.

Verified against primary sources on **2026-08-21**.

---

## The unit rule

**Every threshold states its unit. Angular ones state the assumed viewing distance.**

| Unit | Definition |
|---|---|
| CSS px | 1/96 in; subtends ~0.0213° at 96 dpi and ~28 in (CSS Values L4 reference pixel) |
| iOS pt | ~1/163 in |
| Android dp | 1/160 in |
| typographic pt | 1/72 in |
| degrees of visual angle | distance-dependent; the only perceptually meaningful unit |

These are **not interchangeable**, and the mistake is easy to make:

| Guideline | Stated | Physical |
|---|---|---|
| WCAG 2.2 SC 2.5.8 (AA) | 24×24 CSS px | **6.35 mm** |
| Apple HIG | 44×44 pt | **≈6.9 mm** |
| Material / Android | 48×48 dp | 7.62 mm nominal (Google's docs say "about 9mm") |
| WCAG 2.2 SC 2.5.5 (AAA) | 44×44 CSS px | **11.64 mm** |

Apple's famous "44" and WCAG's "44" differ by a factor of ~1.7 in the real world. They
share a number and nothing else. This module measures CSS px throughout.

---

## SOURCED

### `TARGET_MIN_CSS_PX = 24.0` · `TARGET_ENHANCED_CSS_PX = 44.0` · `TARGET_SPACING_CIRCLE_PX = 24.0`

- **Source:** W3C, *Web Content Accessibility Guidelines (WCAG) 2.2*, W3C Recommendation
  12 December 2024 — SC 2.5.8 Target Size (Minimum), Level AA; SC 2.5.5 Target Size
  (Enhanced), Level AAA. <https://www.w3.org/TR/WCAG22/>
- **Numbers:** 24×24 CSS px (AA); 44×44 CSS px (AAA); 24 CSS px circle **diameter** for
  the spacing exception.
- **Currency:** WCAG 2.2 is the current Recommendation. WCAG 3.0 remains a Working Draft
  with its contrast algorithm explicitly undetermined; APCA was removed from that draft
  in mid-2023 and has not returned. Nothing here is superseded.
- **Caveat we must not hide:** the *Understanding SC 2.5.8* document gives **no
  empirical derivation** for 24. It cites no studies for the figure and lists Parhi et
  al. 2006 only as a related resource. So 24 is a **normative standard**, authoritative
  because it is the standard — not because a study produced it. We treat it as SOURCED
  in the sense that matters (it is the conformance bar, and Level AA is what the
  European Accessibility Act requires), not as an empirical optimum.

### `TARGET_USABILITY_CSS_PX = 35.0`

- **Source:** Parhi, P., Karlson, A. K., & Bederson, B. B. (2006). *Target size study
  for one-handed thumb use on small touchscreen devices.* MobileHCI '06, 203–210.
- **Number:** 9.2 mm recommended for discrete taps (9.6 mm serial). Error rate stopped
  improving above 9.6 mm — no significant difference between 9.6 and 11.5 mm. 9.2 mm
  ≈ **35 CSS px** (our arithmetic: 9.2 ÷ 25.4 × 96).
- **Type:** EMPIRICAL. Reported as context; never flagged against.
- **Limits:** n=20, all right-handed, one university department, 2006 resistive hardware
  with lift-off selection. Best available, not definitive.
- **Corroboration:** Google's Android accessibility guidance states "the recommended
  target size for touchscreen objects is 7–10mm" — consistent, though it cites no
  research of its own.

### `BODY_MIN_CPS_PX = 18` — SOURCED (angle) + DERIVED (conversion)

- **Source:** Legge, G. E., & Bigelow, C. A. (2011). *Does print size matter for
  reading? A review of findings from vision science and typography.* Journal of Vision,
  11(5):8, 1–22. doi:10.1167/11.5.8
- **Number:** critical print size — the smallest text at which reading still runs at
  maximum speed — has a **consensus value of 0.2° of visual angle, measured as
  x-height**. At 40 cm in Times New Roman that is a 9-point body size. The *fluent
  range* runs 0.2°–2° x-height.
- **Converging evidence inside that review:** Huey (1908) recommended x-height ≥1.5 mm
  (0.21° at 40 cm); Tinker (1963) found fastest reading at 0.21°, with a significant
  decline by 0.15° (8 pt body).
- **DERIVED — our arithmetic, not stated by any source:**
  `0.2° ÷ 0.0213° per CSS px ÷ 0.52 x-height fraction ≈ 18 CSS px`.
  The CSS reference pixel figure is from W3C, *CSS Values and Units Module Level 4*:
  "the visual angle of one pixel on a device with a device pixel density of 96dpi and a
  distance from the reader of an arm's length… about 0.0213 degrees."
  **Assumed viewing distance: the CSS reference (~28 in / 96 dpi).** The threshold is
  angular in origin, so it is meaningless without that assumption — a phone at 35 cm and
  a monitor at 60 cm need different physical sizes.
  The 0.52 x-height fraction is itself CONVENTION (Arial ≈0.52, Times ≈0.45); computed
  style does not expose a font's real x-height.
- **Independent corroboration:** Rello, L., Pielot, M., & Marcos, M.-C. (2016). *Make It
  Big! The Effect of Font Size and Line Spacing on Online Readability.* CHI '16, 89–96.
  With n=104 and eye-tracking, readability improved with size and **flattened at 18 pt**;
  comprehension was significantly better at 18 and 26; subjective readability peaked at
  18. Their recommendation: 18+ for text-heavy pages.
  **Caveat:** their display was 1024×768 on 17″ (≈75 PPI), below the 96 dpi CSS
  reference, so their rendered "18 points" was physically smaller than 18 CSS-pt today.
  This makes the agreement conservative rather than exact.
- **Severity is capped at medium on purpose.** 16px is the browser default and sits just
  under the line. Falling below CPS costs reading speed; it is not a failure.

### Contrast — for the accessibility tool, sourced here

Not currently computed by this module (we count distinct colours, we do not measure
contrast). Recorded so the number is not re-derived later.

- **Source:** W3C, WCAG 2.2 — SC 1.4.3 Contrast (Minimum), AA: **4.5:1**, or **3:1** for
  large text (≥18 pt, or ≥14 pt bold). SC 1.4.11 Non-text Contrast, AA: **3:1**.
- **This one has a real derivation**, unlike target size. Per *Understanding SC 1.4.3*:
  ANSI-HFES-100-1988 sets 3:1 as the minimum for normal observers (on ISO-9241-3
  foundations); Arditi & Faye establish that 20/40 acuity carries a contrast-sensitivity
  loss of ~1.5×; Gittings & Fozard give 20/40 as typical acuity at ~age 80. Hence
  3 × 1.5 = **4.5:1**.

---

## CONVENTION

### `TYPE_SCALE_BANDS` · `NEAR_DUPLICATE_PX`

- **Canonical source:** Bringhurst, R. *The Elements of Typographic Style* (1992; 4th ed.
  2012), via Brown, T. *More Meaningful Typography*, A List Apart, 3 May 2011 — the
  modular scale, argued explicitly by analogy to a musical scale ("a prearranged set of
  harmonious proportions").
- **Searched for, and did not find:** any empirical study on how many distinct font
  sizes an interface may carry, or on which ratio reads better. The argument is
  aesthetic. Our bands (7/10/15) are judgement.
- **`NEAR_DUPLICATE_PX` is a different kind of claim** and stands on its own: a 15px/16px
  pair is evidence about **process** — nobody designs that pair deliberately, so it
  indicates an absent scale. It asserts no perceptual effect, so it needs no perceptual
  study.

### `TEXT_COLOUR_BANDS`

- **Nearest evidence:** Bhatia, S. K., Samal, A., Rajan, N., & Kiviniemi, M. T. (2011).
  *Effect of font size, italics, and colour count on web usability.* International
  Journal of Computational Vision and Robotics, 2(2), 156–179.
- **What it found:** with n=180 undergraduates and identical 315-word content, pages
  using **one** text colour were rated significantly higher than pages using **four** or
  **six** — on the subjective "organisation" (t=2.22, p<.05) and "ease of use" (t=2.99,
  p<.05) subscales **only**. **No significant effect on task performance or response
  time.**
- **Why this is still CONVENTION:**
  1. Its ceiling was 6 colours. Our bands begin flagging at 7 and run to 17, so the
     study says nothing about the range we actually operate in.
  2. Our bands are therefore **more permissive** than the only direct study.
  3. The effect was satisfaction-only. **The impact string must not claim a performance
     cost**, and it does not.
- **Limits the authors state:** psychology undergraduates only, content pages only,
  small text sample.
- **Not applicable:** Cowan, N. (2001), *The magical number 4 in short-term memory*
  (BBS 24(1), 87–114) establishes a 3–5 chunk capacity and correctly displaces Miller's
  7±2 — but it measures **recall** under conditions that block rehearsal. A palette is
  perceived in place, with the page present. There is no bridging study, so Cowan is
  **not** cited as a basis for any palette size here.

### `BUTTON_STYLE_BANDS`

- **No source exists.** Searched; found nothing on how many button treatments an
  interface may carry. Pure craft judgement.
- The *rationale* in the impact string ("users cannot learn what is clickable") is
  well-grounded — Krug, *Don't Make Me Think* (make clickable things look clickable) and
  Nielsen's consistency-and-standards heuristic. The **rationale is sourced; the numbers
  are not.**

### `TIGHT_LINE_HEIGHT = 1.4` · `TIGHT_LINE_HEIGHT_SEVERITY = "low"`

The most-corrected threshold in this pass. Kept, deliberately relabelled.

- **What the evidence says:** Rello, Pielot & Marcos 2016 (n=104, eye-tracking) found
  **no significant effect of line spacing on reading speed** — F(3,89)=0.064, p=.978.
  They *did* find a significant comprehension penalty at their tightest condition, and a
  subjective preference for their 1.4 condition over 1.8.
- **The unit conversion matters, and the paper states it:** their scale is relative to
  Firefox's default, where "1.0 … equals 120% of the font size" — so 0.8=96%, 1.0=120%,
  1.4=168%, 1.8=216%. **In CSS `line-height` terms they tested 0.96, 1.20, 1.68 and
  2.16.** The condition that hurt comprehension was **CSS ≈0.96**. CSS 1.20 tested fine
  on every measure.
- **Therefore the evidenced cliff is near CSS 1.0, not 1.4.** Our 1.4 flags a band
  (1.0–1.4) the only direct experiment found unproblematic.
- **Decision:** keep 1.4 as a **comfort and consistency convention**, pinned to **low**
  severity and no longer escalating on share. The previous impact string called tight
  leading "the most common reason a page feels dense and unreadable on a phone" — an
  unsourced causal claim, now removed.
- **Also relevant, and commonly misquoted:** WCAG SC 1.4.12 Text Spacing does **not**
  require authors to set 1.5. Per its Understanding document: *"Content is not required
  to use these text spacing values. The requirement is to ensure that when a user
  overrides the authored text spacing, content or functionality is not lost."* It is a
  **resilience** criterion. (Its 1.5 figure traces to Wayne E. Dick's recommendation
  based on McLeish 2007 — a **letter-spacing** study.) A genuine, currently-unbuilt check
  hides in there: *does the layout break when spacing is forced to 1.5?*
- **Older corroboration, same direction:** Paterson & Tinker (n=400, print) found 1.2 and
  1.4 faster than 1.1 — a gradient, not a cliff.

### `PADDING_SCALE_BANDS`

- **Canonical source:** Material Design (2014), which codified the 8dp baseline grid;
  named and popularised outside Google by Jackson, B. *The 8-Point Grid* (2015).
- **The rationale for 8 is technical, not perceptual:** 8 divides cleanly across
  1×/1.5×/2×/3× display densities without fractional pixels. No study establishes that
  an 8pt grid reads better than a 6pt or 10pt one.
- Nothing at all supports our band values (16/31/51 distinct padding tuples). Judgement.

### `CRAMPED_RATIO = 0.3` — relabelled this pass

- Measures **vertical padding relative to font size**. That is a **visual density**
  signal and nothing more. It was previously worded as though it answered whether a
  control was big enough to hit; it does not, and cannot — it is a ratio, not a size.
- The absolute question is now answered properly by `score_target_size` (SC 2.5.8).
  A control can pass one and fail the other. The two findings cross-reference each other
  so neither is mistaken for the other.

### `INLINE_TARGET_HEIGHT_RATIO = 1.6`

- A heuristic for WCAG 2.5.8's **inline** exception (a target within a sentence, or one
  constrained by the line-height of non-target text). A flat element record carries no
  parentage, so we approximate: a text-bearing anchor no taller than 1.6× its own font
  size is almost certainly in running text.
- **Errs toward exempting** — it under-reports rather than crying wolf.
- The **user agent control** and **essential** exceptions cannot be detected from
  rendered geometry at all. The finding says so in its own evidence rather than implying
  a complete answer.

---

## Removed

**The "MIT Touch Lab" finger-size citation** — deleted, do not reintroduce.

Dandekar, K., Raju, B. I., & Srinivasan, M. A. (2003), *3-D finite-element models of
human and monkey fingertips to investigate the mechanics of tactile sense*, Journal of
Biomechanical Engineering 125(5), 682–691, is a **finite-element modelling paper about
tactile mechanoreceptor mechanics**. It is not an anthropometric survey. The widely
repeated "MIT Touch Lab found the average index finger is 16–20 mm wide" traces to a
*Smashing Magazine* article (Feb 2012) that attached an anthropometric figure to that
neuroscience paper.

We could not verify the figure exists in it (ASME 403; PubMed cookie-walled). If finger
anthropometry is ever needed, get a real source (e.g. ANSUR II) — not this one.

---

## Reserved for the UX tool — do not implement here

**CTA competition and flow-depth checks must be structural, and must never cite Hick's
Law or choice overload for a threshold.**

- **Hick's Law** (Hick, W. E., 1952, *On the rate of gain of information*, Quarterly
  Journal of Experimental Psychology, 4(1), 11–26) governs choice reaction time among
  **known, equiprobable alternatives**. Searching an unordered list produces reaction
  time that grows **linearly**, which the law does not cover. A page's calls to action
  are exactly that scanning case. Citing Hick for a CTA count is a **misapplication of
  the mechanism**, not merely an unsourced number.
- **Choice overload does not replicate.** Scheibehenne, B., Greifeneder, R., & Todd, P.
  M. (2010), *Can there ever be too many options? A meta-analytic review of choice
  overload*, Journal of Consumer Research, 37(3), 409–425: 63 conditions, 50 experiments,
  N=5,036, **mean effect size virtually zero**. Iyengar & Lepper's jam study is a single
  famous experiment that this meta-analysis failed to confirm as a general effect.
- **Conclusion:** there is no defensible per-viewport CTA count and no defensible
  per-level nav-breadth number. Any such check must assert something structural —
  competing same-weight actions, a high-traffic action buried deep — and must not imply
  a magic number.

## Target size across two tools — RESOLVED

Target size is per-element and static, so it sits inside this tool's UI boundary. It is
also squarely accessibility territory. That looked like a conflict. It is not, and the
resolution is: **the two tools ask different questions of the same measurement.**

| | UI tool (here) | Accessibility tool (later) |
|---|---|---|
| Question | *Does this look and feel broken?* | *Does this pass SC 2.5.8?* |
| Framing | **Pitfall signal** — visitor-facing | **Conformance verdict** |
| Headline | "cramped / sub-minimum tap targets" | "SC 2.5.8, Level AA" |
| Exceptions | approximate; narrows the list | must be exhaustive to be a verdict |
| Output | a thing to fix | a pass or a fail |

**UI owns 2.5.8 as a pitfall signal.** The 24 CSS px floor is the ruler — the
best-specified one available — and the finding cites it in evidence, not in the
headline. It says "these are 20px and the floor is 24", which is checkable and
persuasive, and it does not say "you fail WCAG", which is a claim this tool's
approximated exception handling cannot fully stand behind.

**The accessibility tool may later own the same geometry as conformance.** Same
measurement, different question, so both can exist without duplicating. The rule that
prevents drift: only one of the two may issue a pass/fail verdict, and it is not this
one.

This also settles the framing question inside this module. Because UI is asking whether
something *feels* broken, the finding is worded as a usability cost — targets get missed,
the interface feels fiddly — and the standards citation moves to the evidence where
someone checking the work will look for it.

---

## Primary sources

- W3C — [WCAG 2.2](https://www.w3.org/TR/WCAG22/) (Rec. 12 Dec 2024) ·
  [Understanding 2.5.8](https://www.w3.org/WAI/WCAG22/Understanding/target-size-minimum.html) ·
  [Understanding 1.4.12](https://www.w3.org/WAI/WCAG22/Understanding/text-spacing.html) ·
  [Understanding 1.4.3](https://www.w3.org/WAI/WCAG22/Understanding/contrast-minimum.html)
- W3C — [CSS Values and Units Module Level 4](https://www.w3.org/TR/css-values-4/) (reference pixel)
- Parhi, Karlson & Bederson 2006 — [Target size study for one-handed thumb use](https://www.microsoft.com/en-us/research/wp-content/uploads/2006/01/parhi-mobileHCI06.pdf) (MobileHCI '06)
- Rello, Pielot & Marcos 2016 — [Make It Big!](https://pielot.org/pubs/Rello2016-Fontsize.pdf) (CHI '16)
- Legge & Bigelow 2011 — [Does print size matter for reading?](https://jov.arvojournals.org/article.aspx?articleid=2191906) (J. Vision 11(5):8)
- Bhatia, Samal, Rajan & Kiviniemi 2011 — [Effect of font size, italics, and colour count on web usability](https://pmc.ncbi.nlm.nih.gov/articles/PMC3866130/)
- Cowan 2001 — [The magical number 4 in short-term memory](https://www.cambridge.org/core/services/aop-cambridge-core/content/view/44023F1147D4A1D44BDC0AD226838496/S0140525X01003922a.pdf/the-magical-number-4-in-short-term-memory-a-reconsideration-of-mental-storage-capacity.pdf) (BBS 24(1))
- Hick 1952 — [On the rate of gain of information](https://www2.psychology.uiowa.edu/faculty/mordkoff/InfoProc/pdfs/Hick%201952.pdf) (QJEP 4(1))
- Scheibehenne, Greifeneder & Todd 2010 — [Can there ever be too many options?](https://scheibehenne.com/ScheibehenneGreifenederTodd2010.pdf) (JCR 37(3))
- Google — [Touch target size](https://support.google.com/accessibility/android/answer/7101858?hl=en) (Android Accessibility Help)
- Brown 2011 — [More Meaningful Typography](https://alistapart.com/article/more-meaningful-typography/) (A List Apart)
