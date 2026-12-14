# IRT and CAT fundamentals for a small question bank with poorly known item difficulties

Scope note: research done 2026-12-14 with about 18 web calls. Where I only saw a search snippet (not the full text), the finding is marked "(snippet only)". Several full PDFs (Pelanek 2016, Klinkenberg 2011 and the AIME-Con 2026 priors paper) could not be decoded by the fetch tool, so I report only what their abstracts or secondary pages say.

## 1PL vs 2PL vs 3PL: which is defensible with little or no data, and calibration sample sizes

### Takeaway
Published rules of thumb are: Rasch/1PL needs the fewest respondents, 2PL "several hundred", 3PL "several thousand". These are loose, and a review of power analysis in IRT says they are imprecise. With zero real responses, 3PL with fixed a=1 and c=1/k is effectively a Rasch model plus a fixed guessing floor, which is the only defensible choice; freeing a or c needs far more data than you will have per item.

### Cited Findings
- "Calibration samples of at least several hundred examinees are recommended" for 1PL and 2PL (citing Drasgow 1989, Applied Psychological Measurement 13, 77-90); "several thousand" for the 3PL (citing Thissen & Wainer 1982, Psychometrika 47, 397-412). Source is Feuerstahler, "Sources of Error in IRT Trait Estimation", Applied Psychological Measurement 42(5), 359-375 (2018) — [PMC6023095](https://pmc.ncbi.nlm.nih.gov/articles/PMC6023095)
- Published minimums for 2PL vary, some authors suggesting 200 and others 500 — [arXiv 1709.00437](https://arxiv.org/pdf/1709.00437) (snippet only)
- Rasch rule: at least 8 correct and 8 incorrect responses per item for reasonable confidence that its calibration is within 1 logit of a stable value; 30 participants cited as a Rasch minimum (original source of the table not shown) — [Rasch Measurement Transactions 7(4)? page rmt74m](https://www.rasch.org/rmt/rmt74m.htm) (snippet only)
- A review of power analysis in IRT says these rules of thumb are relatively imprecise and should not be treated as hard rules; formal power analysis or simulation is the more rigorous route — [PMC10656348](https://pmc.ncbi.nlm.nih.gov/articles/PMC10656348) (snippet only)
- Informative priors help the guessing parameter c in particular, whose likelihood surface is flat at small N (Swaminathan & Gifford 1985, 1986) — reported via the AIME-Con 2026 search result, not checked in the originals (snippet only)
- pyirt-style Bayesian tools: py-irt implements 1PL, 2PL and 4PL (3PL "in the pipeline"), by variational inference with vague or hierarchical priors, MIT license — [py-irt GitHub](https://github.com/nd-ball/py-irt)

### Inferences
- Your engine (a=1 fixed, c=1/options fixed, b from a rating) is a 1PL with a known guessing asymptote. That is the most defensible structure while you have no data. The c=1/k value is an upper-bound style guess for MC items (real guessing is usually below 1/k because distractors are rarely uniformly attractive) — this is my reasoning, not a sourced claim.
- For free-response items the 3PL's c should be 0, not 1/k; check that the engine does this (about half the bank).
- Rough planning: you could try freeing b per item (Rasch-style) after about 30-100 responses per item, and consider a 2PL only after several hundred per item, which a 1,866-item bank at student-project scale will not reach. These numbers are interpolations from the cited rules, not published thresholds.

### Gaps
- Did not find a primary-source study giving item-level N for 3PL c-parameter recovery at small N; the Thissen & Wainer 1982 and Drasgow 1989 originals were not opened.
- The origin and empirical backing of the "8 correct and 8 incorrect" Rasch rule was not verified beyond the rasch.org page.

## Online calibration and pretest-item seeding

### Takeaway
The classic comparison (Ban et al. 2001) found MEM best, OEM close but less accurate, Method B good but needing anchors, and Method A (treating estimated ability as true) worst; tested at N = 300, 1,000, 3,000 per item. No published threshold for "how many responses per item" is cleaner than this range.

### Cited Findings
- Ban, J.-C., Hanson, B. A., Wang, T., Yi, Q., & Harris, D. J. (2001). "A Comparative Study of On-line Pretest Item-Calibration/Scaling Methods in Computerized Adaptive Testing." Journal of Educational Measurement 38(3), 191-212. Compared OEM, MEM, Stocking's Method A, Method B and BILOG/Prior at sample sizes of 300, 1,000 and 3,000. MEM had the smallest errors at every sample size; OEM is mathematically similar but less accurate; Method B performed well but needs anchor items (longer tests or larger samples); BILOG/Prior may not be reasonable for small samples; Method A had the largest weighted total error and treats estimated ability as if it were true — [Iowa repository record](https://iro.uiowa.edu/esploro/outputs/journalArticle/A-Comparative-Study-of-On-line-Pretest/9984627201002771)
- Ranking of OEM, MEM and Method A depends on sample size, dimensionality and inter-dimension correlation in later work — [Behavior Research Methods article, Springer s13428-022-02036-7](https://link.springer.com/content/pdf/10.3758/s13428-022-02036-7.pdf) (snippet only; I did not open it)

### Inferences
- Seeding new or poorly known items among well-known ones is the standard design (pretest items answered by students whose ability is estimated from operational items). In your setting every item is "pretest", so ability estimates come from priors-driven items; Method A-like errors (ignoring ability error) are the main risk, hence prefer a joint/Bayesian update (OEM/MEM-style or a full Bayesian model) over naive plug-in.
- Ban et al. used samples of 300+ per item; your per-item volumes will be far smaller, so treat their error numbers as optimistic for you.

### Gaps
- No source found on operational "pretest item" counts per item at large programs (e.g. how many responses ETS/ACT seed per item). No information on how many items are introduced per test. Not verified: Wainer & Mislevy / Stocking 1988 originals for Methods A and B.

## Robustness to error in item difficulty and CAT efficiency

### Takeaway
Calibration error matters most when calibration samples are small and selection is information-maximizing: the selection capitalizes on error, inflates apparent information and shrinks reported standard errors. A strong, informative bank cushions the effect.

### Cited Findings
- Fink, König & Frey (2025), "Accounting for item calibration error in computerized adaptive testing", Behavior Research Methods 57, article 126: treating calibrated parameters as known biases ability estimates and underestimates standard errors; bias up to 40% of the SD of the simulated sample in extreme cases; error was largest at calibration N = 100 and shrank at 300 and 500. Maximum-information selection favors items whose discrimination is overestimated (information scales with a squared). A fully Bayesian CAT (posterior sampling via Stan NUTS) reduced bias most (about 84% in the most extreme case vs about 69% for cWLE+BMI and 33% for cWLE), with next-item time under 0.5 s — [PMC11947018](https://www.ncbi.nlm.nih.gov/pmc/articles/PMC11947018/)
- Capitalization on chance can overstate test information by up to 40% in one cited simulation; a Monte Carlo study of adaptive measurement of change found item parameter error had at most a small effect on false positives and trait recovery, largely explained by bank information — [search summary of PMC9228691 and related](https://pmc.ncbi.nlm.nih.gov/articles/PMC9228691) (snippet only)

### Inferences
- With a fixed at 1 there is no discrimination-overestimation channel, so the dominant capitalization risk is removed in your design; the remaining risk is b error. Difficulty error under a=1 acts mostly as extra noise (items are not at the stated difficulty), reducing selection efficiency rather than systematically biasing, but I found no study that quantifies this specific case.
- Only five distinct b values: practically, this makes the bank five difficulty tiers. Max-information selection then reduces to picking tier nearest to current theta and breaking ties arbitrarily (hence need for randomesque). The ability estimate resolution is limited by that coarseness plus the noise in the LLM rating. I found no paper studying coarse (5-level) difficulty in CAT.

### Gaps
- No primary study found on CAT with expert/LLM difficulty ratings that are coarse (5 categories). No numeric degradation curve for b-error SD vs CAT efficiency was found.
- Bolsinova-type results on Elo (below) are the nearest evidence for how noisy difficulties interact with adaptive selection.

## Small-bank issues: exposure control, bank size, stopping, content balancing

### Takeaway
No universal bank-size rule exists; precision rises with pool size with diminishing returns. Exposure control costs precision, and in small pools the main tradeoff is overuse of few items.

### Cited Findings
- Leroux, Lopez, Hembry & Dodd (2013), Educational and Psychological Measurement 73, 857-874, compared PR-SE, randomesque, Sympson-Hetter and no control under 3PL, small vs large pools, fixed vs variable length; PR-SE used almost the whole pool while the others used at most about 52% of the large bank and 80% of the small bank, with acceptable precision — [BL catalogue / search record](https://eld.bl.uk/catalog/100185033393_0x000001) (snippet only)
- Sympson-Hetter gives direct control of exposure rates but needs one exposure parameter per item set by simulation; randomesque picks at random among the 5 (a common choice) most informative items — Revuelta & Ponsoda (1998), via [search summary](https://www.academia.edu/4841110/A_Comparison_of_Item_Exposure_Control_Methods_in_Computerized_Adaptive_Testing) (snippet only)
- Stocking (1993), ETS report on controlling exposure rates in a realistic adaptive testing paradigm — [ETS](https://www.ets.org/research/policy_research_reports/publications/report/1993/hxkn.html) (snippet only)
- No consensus on pool size; precision improves with pool size up to a point — [dergipark simulation study](https://dergipark.org.tr/en/download/article-file/2243292) (snippet only). A 500-item bank study found that a 200-item bank pre-calibrated with as few as 150 examinees could serve some purposes if it had enough information at target ability levels (snippet only).
- General reference: van der Linden & Glas (Eds.), "Elements of Adaptive Testing", Springer 2010 (DOI 10.1007/978-0-387-85461-8), covers item selection, estimation, multistage testing, pool design, calibration — [Springer](https://www.springer.com/us/book/9780387854595)

### Inferences
- With 1,866 items over 37 chapters (about 50 per chapter, split into five difficulty tiers = about 10 per tier per chapter) a per-chapter CAT is very thin. Randomesque (top-k, k=3-5) is the simplest sensible exposure control and needs no simulation; Sympson-Hetter needs simulated tuning that is not worth it at this scale. Also, the professor's pre/post design needs two parallel diagnostics, so items used in test 1 should probably be excluded from test 2.
- Fixed-length stopping (or SE threshold with a cap) is more predictable for a school study; I found no source specific to short quizzes.

### Gaps
- No source on content balancing methods (e.g. Kingsbury & Zara 1989 / Weighted Deviations) was fetched; not verified. No primary study of CAT with about 50 items per content area.

## Elo and other lightweight alternatives

### Takeaway
Elo is a cheap online approximation to the Rasch model, widely used in practice, but recent work shows it is biased and that variance can grow under adaptive selection with simultaneous item updating.

### Cited Findings
- Klinkenberg, Straatemeier & van der Maas (2011), "Computer adaptive practice of Maths ability using a new item response model for on the fly ability and difficulty estimation", Computers & Education 57(2), 1813-1824: Elo-based model behind Math Garden, updates ability and item difficulty after each answer — [search result, UvA repository](https://dare.uva.nl/id/de65bb65-d198-4dbc-ac7b-bc25ca23e627) (abstract level only)
- Pelanek (2016), "Applications of the Elo rating system in adaptive educational systems", Computers & Education (DOI 10.1016/j.compedu.2016.03.017): reviews Elo variants, compares with alternatives, geography case study, argues Elo is simple, robust, effective, with guidelines — [MUNI publication page](https://www.muni.cz/en/research/publications/1376317)
- Bolsinova, Gergely & Brinkhuis (2025/2026), "Keeping Elo alive: Evaluating and improving measurement properties of learning systems based on Elo ratings", British Journal of Mathematical and Statistical Psychology 79(1), 95-110 (online 2025, DOI 10.1111/bmsp.12395): ratings are generally biased; with adaptive selection plus item updating the variance keeps growing and ratings do not converge; larger K increases bias and variance but speeds convergence; decreasing K over time may help; proposes "parallel Elo" (two independent chains) at the cost of roughly twice the responses; Elo variance is largest near average difficulty, opposite to EAP SEs — [PMC12784335](https://pmc.ncbi.nlm.nih.gov/articles/PMC12784335)
- A 2024 arXiv study on medical-student data reported Elo accuracy comparable to logistic regression for predicting final exam outcomes — [arXiv 2403.07908](https://arxiv.org/html/2403.07908v1) (snippet only)

### Inferences
- A hybrid is natural for you: keep the IRT/EAP ability for scoring (defensible, SEs available) and use an Elo-style or Bayesian update only for the item difficulty b, starting from the LLM rating, with a shrinking step size. Pelanek/Klinkenberg report Elo works with few responses per item, but I could not read the full text to cite numbers.

### Gaps
- Could not read the Pelanek 2016 or Klinkenberg 2011 full texts (PDFs undecodable), so no numbers on uncertainty functions, K values or responses needed. No direct head-to-head Elo vs 3PL study at small N found.

## Multidimensional / per-chapter ability

### Takeaway
Sparse data favour hierarchical (partial pooling) models over independent per-dimension estimates; priors strongly affect results at small N.

### Cited Findings
- Hierarchical (adaptive informative) priors give more accurate parameter estimates in small samples than non-hierarchical counterparts by pooling information; uninformative priors can cause severe bias at small N; mis-estimated variance components give wrong shrinkage — [search summaries, Springer HBMIRT / PMC10700496](https://www.ncbi.nlm.nih.gov/pmc/articles/PMC10700496/) (snippet only)
- One study reports an optimized hierarchical 2PL gives unbiased estimates with samples as small as N = 50 — same sources (snippet only)
- HBMIRT SAS macro and Fujimoto & Neugebauer's Bayesian MIRT (two-tier, bifactor, between-item) target small samples — [Springer s13428-024-02366-8](https://link.springer.com/10.3758/s13428-024-02366-8) (snippet only)

### Inferences
- A per-chapter theta_c = theta_global + deviation, with deviation shrunk by a prior (variance estimated or set conservatively), is the lightweight analogue of these models; a full MIRT is not supported by your data volume. This is my recommendation, consistent with but not directly demonstrated by the sources.

### Gaps
- The Wainer/Thissen augmented-subscore literature did not surface; not verified. No study specific to chapter-level abilities in short adaptive practice.

## Priors on difficulty and how fast data override them

### Takeaway
Informative priors can cut required calibration N, but gains depend on prior accuracy; the one rigorous 2026 study found state-of-the-art predicted parameters gave negligible gains over simply using the historical item-parameter distribution. LLM difficulty ratings are moderately correlated with empirical difficulty.

### Cited Findings
- Ulitzsch, Belov, Lüdtke & Robitzsch (2026), "Using item parameter predictions for reducing calibration sample requirements: A case study based on high-stakes admission test", Journal of Educational Measurement 63(1), e12426 (DOI 10.1111/jedm.12426): predictions used as informative priors for 3PL; penalized ML performed comparably to the best MCMC approach; current predictions gave negligible sample-size gains over the historical distribution of item parameters; sample size can fall if either difficulty predictions are highly accurate or discrimination and guessing predictions are good — [Leibniz IPN record](https://www.leibniz-ipn.de/en/research/publications/using-item-parameter-predictions-for-reducing-calibration-sample-requirements-a-case-study-based-on-high-stakes-admission-test-1)
- A 2026 AIME-Con paper reported that 6 of 27 prior-quality configurations (N from 400 to 1,600) matched a 2,000-respondent baseline — [ACL Anthology 2026.aimecon-main.5](https://aclanthology.org/2026.aimecon-main.5.pdf) (snippet only; PDF not decodable; authors/title not verified)
- LLM difficulty estimates: one study reports correlations near .70 with empirical difficulty on Grade 6 ELA items; another says LLM consensus is useful for provisional ordering but cannot substitute for respondent calibration — [AIME-Con 2026 results listing](https://aclanthology.org/2026.aimecon-wip.4.pdf) (snippet only; not verified individually)

### Inferences
- No source gives a "responses needed to override the prior" curve. In a Bayesian model it depends on prior SD for b: with a prior SD of about 1 logit around the LLM rating, 20-50 responses per item should dominate it (rough Bayesian arithmetic, not sourced). Pick the prior SD from how well the LLM rating correlates with real difficulty once your first data arrive, and report it as an assumption.

### Gaps
- No evidence found for math/physics/chemistry LLM difficulty rating accuracy in Moroccan bac context; need to measure after first responses.

## Open-source tools

### Takeaway
catsim (Python) for simulating CATs; mirt/catR/mirtCAT (R) are the mature choices; py-irt and girth are Python calibrators with different coverage.

### Cited Findings
- catsim: Python package for CAT simulation covering initialization, item selection, ability estimation, stopping; paper Meneghetti & Aquino Junior, arXiv:1707.03012; does not do item parameter estimation; latest PyPI release in the results was 0.21.0 — [arXiv](https://arxiv.org/pdf/1707.03012), [GitHub](https://github.com/douglasrizzo/catsim/blob/master/README.md)
- girth (Sanchez): Rasch, 1PL, 2PL by JML/MML; 3PL MML only with "no optimization and minimal support"; limited SEs (bootstrap, not for 3PL); multidimensional slow beyond about 3 factors; MIT — [GitHub](https://github.com/eribean/girth)
- py-irt: 1PL/2PL/4PL, variational inference, hierarchical priors, based on Natesan et al. 2016 (Frontiers in Psychology 7:1422), MIT — [GitHub](https://github.com/nd-ball/py-irt)
- catR (Magis & Raiche) and mirt/mirtCAT (Chalmers) are referenced by the catsim paper as established R tooling — [arXiv](https://arxiv.org/pdf/1707.03012)

### Inferences
- Use catsim to simulate your own pipeline (true b perturbed from the LLM rating, five tiers) before touching students; this directly answers the efficiency question that the literature does not.

### Gaps
- mirt/catR documentation pages and versions not fetched; no check of py-irt maintenance status or 3PL support in 2026.
