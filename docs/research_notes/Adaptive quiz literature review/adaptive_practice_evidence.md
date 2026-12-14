# Adaptive practice and instructional sequencing: evidence for learning gains, target difficulty, and honest simulation-only evaluation (as of Dec 2026)

Verification note: every citation below was checked for title/authors/year/venue against at least one retrieved page (publisher, PubMed, PMC, ACL Anthology, Crossref, IES/WWC, university repository). Full texts of several key papers (Wilson 2019, Doroudi 2017/2019, Kulik & Fletcher, Ma 2014) were NOT retrievable (403/redirect/captcha/connection refused), so effect sizes for those come from abstracts or secondary summaries and are flagged. Items marked "from memory, unverified" are not cited and must be checked before use.

## 1. Real-student evidence: adaptive item selection/sequencing vs random/fixed (ITS meta-analyses, mastery learning, adaptive practice systems, RL sequencing, null results)

### Takeaway
Intelligent tutoring systems (ITS) beat conventional instruction on average (d roughly 0.4 to 0.7 depending on review and comparison), but these reviews bundle feedback, hints, and step-level tutoring with sequencing, so they do not isolate "which question comes next". Direct real-student comparisons of adaptive vs random/fixed item sequencing are comparatively few, with mixed results. Gains shrink on standardized tests, and a large ASSISTments RCT shows small effects (but for a homework feedback intervention, not item selection).

### Cited Findings
- VanLehn (2011), "The Relative Effectiveness of Human Tutoring, Intelligent Tutoring Systems, and Other Tutoring Systems", Educational Psychologist 46(4), 197-221: ITS effect size about 0.76 vs 0.79 for human tutoring; step-based systems near human tutoring; answer-based systems about 0.31. The review challenged the older belief that answer-based/ITS/human tutoring give about 0.3/1.0/2.0. Figures come from secondary sources, not the article page (DOI 10.1080/00461520.2011.611369) — [ERIC EJ946764](https://eric.ed.gov/?id=EJ946764); search summary of figures via [Duke repository copy](https://dukespace.lib.duke.edu/server/api/core/bitstreams/f123780d-7d60-48c2-928d-8a4c402366b0/content)
- Kulik & Fletcher (2016), "Effectiveness of Intelligent Tutoring Systems: A Meta-Analytic Review", Review of Educational Research 86(1), 42-78: 50 controlled evaluations, median effect 0.66 SD (50th to 75th percentile). Authors also caution that effects were small in some evaluations and depend on control treatment and implementation quality. A secondary source reports a much weaker effect (0.13) on standardized tests; unverified against the paper — [Sage abstract](https://journals.sagepub.com/doi/abs/10.3102/0034654315581420); [IDA copy](https://www.ida.org/research-and-publications/publications/all/e/ef/effectiveness-of-intelligent-tutoring-systems-a-meta-analytic-review)
- Ma, Adesope, Nesbit & Liu (2014), "Intelligent Tutoring Systems and Learning Outcomes: A Meta-Analysis", Journal of Educational Psychology 106(4), 901-918: g = 1.23 vs no-instruction controls; g = 0.41 across 107 comparisons with instructed controls; vs large-group teacher-led g = 0.44; no significant difference vs small-group instruction (g = 0.05) or one-to-one human tutoring (g = -0.11). Per APA summary; secondary review gives slightly different subgroup numbers (0.42/0.57/0.35) — [APA spotlight](https://www.apa.org/pubs/highlights/spotlight/issue-37); [paper PDF (Kentucky)](https://www.cs.uky.edu/~sgware/reading/papers/ma2014intelligent.pdf); [secondary survey arXiv 1812.09628](https://arxiv.org/pdf/1812.09628)
- Doroudi, Aleven & Brunskill (2019), "Where's the Reward? A Review of Reinforcement Learning for Instructional Sequencing", IJAIED 29(4), 568-620: reviews RL-for-sequencing studies in five clusters; reports that over half of the empirical studies comparing RL-induced policies to baseline sequencing found the RL policies significantly better (the abstract wording per a catalogue record; I could not read the full text, so which studies were null, and how many used simulation only, is not verified here) — [Crossref record](https://api.crossref.org/works/10.1007/s40593-019-00187-x); [DOI](https://dx.doi.org/10.1007/s40593-019-00187-x); abstract paraphrase via [catalogue record](https://vufind-test.katalog.k.utb.cz/SummonRecord/FETCH-LOGICAL-c264t-8aeb79a7c6d2e364fb5812877dcbb00228e65b0808218a8a7da491f99046224a3)
- Mastery learning: Kulik, Kulik & Bangert-Drowns (1990), "Effectiveness of Mastery Learning Programs: A Meta-Analysis", Review of Educational Research 60(2), 265-299: 108 controlled evaluations, average effect about 0.52 SD — [JSTOR-indexed record via academia mirror](https://www.academia.edu/81783373/Effectiveness_of_Mastery_Learning_Programs_A_Meta_Analysis). Slavin (1987), "Mastery Learning Reconsidered", argued effects are much smaller on standardized tests and inflated by experimenter-made tests/extra time; a secondary table attributes about 0.08-0.09 on standardized tests to the Kulik reply (UNVERIFIED) — [Slavin 1987 PDF](https://Www.Gwern.net/doc/psychology/1987-slavin.pdf); [secondary effect-size table](https://www.koji.so/visuals/mastery-learning-effect-sizes-by-source-table)
- Over-practice: Cen, Koedinger & Junker (2007), "Is Over Practice Necessary? Improving Learning Efficiency with the Cognitive Tutor through Educational Data Mining", AIED 2007 (Frontiers in AI and Applications 158): re-allocating practice away from already-mastered skills (via Learning Factors Analysis) gave equal learning in less time — per LearnLab summary — [LearnLab wiki](https://learnlab.org/research/wiki/index.php/Using_learning_curves_to_optimize_problem_assignment)
- ASSISTments (a real-student RCT, intervention = online homework with immediate feedback/hints, not adaptive item selection): Roschelle, Feng, Murphy & Mason (2016), "Online Mathematics Homework Increases Student Achievement", AERA Open 2(4); 2,850 seventh graders, 43 Maine schools; meets WWC standards without reservations; benefit larger for lower-prior-achievement students; a North Carolina replication reported effect size 0.1 a year later. (I could not confirm the headline effect size of the Maine trial; do not quote 0.18.) — [WWC study page](https://ies.ed.gov/ncee/wwc/Study/86375); [DOAJ record](https://doaj.org/article/dc037532ddfe4002a568a5f14411e4f1); [WestEd summary](https://www.wested.org/support/efficacy-of-assistments-online-homework-support-for-middle-school-mathematics-learning/)
- Math Garden: Klinkenberg, Straatemeier & van der Maas (2011), "Computer adaptive practice of Maths ability using a new item response model for on the fly ability and difficulty estimation", Computers & Education 57(2), 1813-1824: Elo-style on-the-fly updating of person ability and item difficulty, items selected to give mean success probability about 0.75. I found this paper describes the method; I did not find in these sources a randomized comparison of adaptive vs random item selection on learning gains — [UvA-DARE record](https://dare.uva.nl/id/de65bb65-d198-4dbc-ac7b-bc25ca23e627); later description in [Frontiers Psychology 2019](https://www.frontiersin.org/articles/10.3389/fpsyg.2019.00620)
- Duolingo half-life regression: Settles & Meeder (2016), ACL pp. 1848-1858: HLR reduced recall-prediction error by over 45% vs baselines (incl. Leitner), and an operational A/B test reported +12% daily engagement (abstract as quoted on a mailing list). This is engagement and prediction, not a learning-gain measure — [ACL Anthology P16-1174](https://aclanthology.org/P16-1174/); [Duolingo blog](https://blog.duolingo.com/how-we-learn-how-you-learn)

### Inferences
- The ITS meta-analyses support "intelligent tutoring helps", not "choosing the next item adaptively helps". The attributable share of sequencing is unknown; step-level feedback likely drives much of the effect.
- Against a weak baseline (random fixed-difficulty quizzes), a policy that targets weak chapters has plausible upside. Where gains are measured on locally written tests and experimenter-designed controls, expect inflation (Slavin critique).
- Realistic expectation for any adaptive-vs-random claim: small to moderate effect, strongly dependent on control condition and outcome test.

### Gaps
- Could not read the full texts of Kulik & Fletcher, Ma et al., VanLehn, or Doroudi et al. 2019; subgroup numbers and the list of null-result RL studies need checking in the papers.
- No retrieved randomized study directly comparing adaptive item selection vs random item selection holding content constant for Math Garden or Duolingo.
- Null/negative RL results (e.g., individual studies where RL policies did not beat baselines) not enumerated; consult Table/sections of the 2019 review directly.
- Not searched: Clement et al. ZPDES bandit field studies, Pelanek's work on difficulty targeting — worth checking if more evidence is needed (from memory, unverified).

## 2. Doroudi, Aleven & Brunskill: Robust Evaluation Matrix (L@S 2017) and "Where's the Reward?" (IJAIED 2019)

### Takeaway
REM is a framework for offline (simulation) evaluation of instructional policies that explicitly considers model mismatch between the student model used to derive the policy and the model used to simulate evaluation. The implication is to evaluate each candidate policy under several simulators, not only the one it was trained on.

### Cited Findings
- Title/venue confirmed: "Robust Evaluation Matrix: Towards a More Principled Offline Exploration of Instructional Policies", Doroudi, Aleven & Brunskill, Proceedings of the Fourth (2017) ACM Conference on Learning @ Scale, pp. 3-12, DOI 10.1145/3051457.3051463 — [Crossref](https://api.crossref.org/works/10.1145/3051457.3051463)
- Core idea per the abstract: the method "explicitly considers model mismatch between the student model used to derive the teaching strategy and that used as a simulator to evaluate the teaching strategy effectiveness" — [BibSonomy record](https://www.bibsonomy.org/bibtex/2cedfae44c81d73d4cf9dec7db45ea1ee/aho) (search-result paraphrase; full text not read)
- Related thesis: Doroudi (2019), CMU-CS-19-110, uses multiple models of learning to build policies robust to how students actually learn — [CMU thesis PDF](https://www.csd.cmu.edu/sites/default/files/phd-thesis/CMU-CS-19-110.pdf)
- IJAIED review: 5 clusters; over half of empirical comparisons favored RL (see section 1) — [Crossref](https://api.crossref.org/works/10.1007/s40593-019-00187-x)

### Inferences
- The matrix idea maps directly onto the team's design: policies (rows) x simulators (columns). Reporting only the diagonal (policy evaluated on its own model) is the pitfall REM exists to expose; report off-diagonal cells and the worst-case/average column.
- A simulation win says "policy is good if students resemble these models", never "students will learn more".
- Include a policy that is deliberately not trained on any of the four models (e.g., a held-out fifth simulator, or a model with different structure) to test robustness.

### Gaps
- Exact claims, matrix dimensions, and example numerical results in the 2017 paper could not be retrieved (ACM 403, NSF PAR connection refused). Quote only the abstract-level idea until the paper is read.
- The 2019 review's discussion of simulation-only studies and its recommendations were not retrieved; read directly before citing specifics.

## 3. Target success rate and desirable difficulty (85% rule, Lomas, Math Garden 75%, ZPD)

### Takeaway
The 85% rule is a theoretical result for gradient-descent learners on binary classification, with some animal-learning support; it is not demonstrated for human exam preparation. Math Garden uses about 75% as a design choice. Evidence on difficulty and motivation is mixed and suggests easier is not worse for engagement. A fixed ~70% target is defensible as a heuristic but not an evidence-based optimum for learning.

### Cited Findings
- Wilson, Shenhav, Straccia & Cohen (2019), "The Eighty Five Percent Rule for optimal learning", Nature Communications 10:4646, DOI 10.1038/s41467-019-12552-4: for the widely used class of stochastic gradient-descent learners on binary classification, learning is fastest when training accuracy is about 85% (optimal error 15.87% under Gaussian noise); the authors report consistency with earlier animal-learning studies — [PMC6831579](https://pmc.ncbi.nlm.nih.gov/articles/PMC6831579); [Arizona news release](https://news.arizona.edu/news/learning-optimized-when-we-fail-15-time)
- The result is derived for a specific model class and (per abstract) binary classification; its extension to human educational practice is conjecture, not shown — same sources
- Lomas, Patel, Forlizzi & Koedinger (2013), "Optimizing challenge in an educational game using large-scale design experiments", CHI 2013, pp. 89-98: tested the inverted-U hypothesis (engagement peaks at moderate challenge) with two online experiments (about 10K and 70K subjects) — [CMU PDF](https://www.stat.cmu.edu/~brian/463-663/project-part-one/Optimizing%20Challenge.pdf); [dblp](https://dblp1.uni-trier.de/rec/conf/chi/LomasPFK13.html)
- Lomas, Koedinger, Patel, Shodhan, Poonwala & Forlizzi (2017), "Is Difficulty Overrated? The Effects of Choice, Novelty and Suspense on Intrinsic Motivation in Educational Games", CHI 2017, pp. 1028-1039: when difficulty was randomly assigned, easiest conditions were most motivating; moderate difficulty was best only when players chose it; early experiences should minimize difficulty — [researchr](https://researchr.org/publication/LomasKPSPF17); [TU Delft record](https://repository.tudelft.nl/record/uuid:c8957097-737e-4587-9ec8-c42984c48957); [CMU HCII](https://hcii.cmu.edu/news/chi-preview-researchers-hcii-believe-difficulty-can-be-overrated-games). Note: these measure engagement/motivation (and in 2013 also learning in the game), not exam learning gains.
- Math Garden targets mean success probability about 0.75 (Klinkenberg et al. 2011, above) — [UvA-DARE](https://dare.uva.nl/id/de65bb65-d198-4dbc-ac7b-bc25ca23e627)

### Inferences
- Wilson's 85% assumptions (binary outcome, noise model, a gradient learner) do not match multiple-choice items with guessing floors, forgetting, or the team's four learner models; the optimal target depends on the learner model. In the simulation the optimum will be whatever the simulator implies, so the 70% target should be treated as a tunable hyperparameter and swept (e.g., 55-90%) per simulator.
- 70% sits between Math Garden's 75% and Wilson's 85%; justify it as a heuristic, not as "the optimal rate".
- Learning-vs-motivation: a target that maximizes learning rate may differ from the one that maximizes engagement; real students may quit at lower success rates. State which is being optimized.

### Gaps
- Zone-of-proximal-development operationalizations (e.g., ZPDES bandit systems) not searched; no retrieved human study validating a specific target success rate for learning gain.
- Details of Wilson's limitations section not read (PMC page blocked by captcha; abstract-level info only).

## 4. Spaced repetition and retrieval practice (Leitner, SM-2, HLR, FSRS; spacing and testing effects; exam relevance)

### Takeaway
Spacing and practice testing have strong, replicated evidence for retention, so a quiz platform should schedule reviews rather than only chase weakest-chapter difficulty. Personalized spacing improved retention in a real classroom study; scheduler-algorithm superiority (HLR/FSRS vs Leitner/SM-2) is mostly evidenced by recall-prediction accuracy, not by learning-gain RCTs.

### Cited Findings
- Cepeda, Pashler, Vul, Wixted & Rohrer (2006), "Distributed practice in verbal recall tasks: A review and quantitative synthesis", Psychological Bulletin 132(3), 354-380: 839 assessments, 317 experiments, 184 articles; the optimal inter-study interval grows with the retention interval — [PubMed 16719566](https://pubmed.ncbi.nlm.nih.gov/16719566/)
- Roediger & Karpicke (2006), "Test-Enhanced Learning: Taking Memory Tests Improves Long-Term Retention", Psychological Science 17(3), 249-255: restudy beat testing at 5 minutes, but testing was substantially better at 2 days and 1 week — [PubMed 16507066](https://pubmed.ncbi.nlm.nih.gov/16507066/)
- Rowland (2014), Psychological Bulletin 140(6), 1432-1463, meta-analysis of testing vs restudy (d about 0.50 per a secondary source) — [PubMed 25150680](https://pubmed.ncbi.nlm.nih.gov/25150680/); [Donoghue & Hattie 2021](https://www.frontiersin.org/articles/10.3389/feduc.2021.581216/full)
- Adesope, Trevisan & Sundararajan (2017), "Rethinking the Use of Tests: A Meta-Analysis of Practice Testing", Review of Educational Research 87(3), 659-701: practice tests beat restudy and other comparisons (118 articles, 272 effects per a secondary summary) — [WSU repository](https://rex.libraries.wsu.edu/esploro/outputs/journalArticle/Rethinking-the-Use-of-Tests-A/99900601154801842)
- Dunlosky, Rawson, Marsh, Nathan & Willingham (2013), Psychological Science in the Public Interest 14(1), 4-58: practice testing and distributed practice rated high utility; rereading and highlighting low — [Duke Scholars](https://scholars.duke.edu/publication/954654)
- Lindsey, Shroyer, Pashler & Mozer (2014), "Improving Students' Long-Term Knowledge Retention Through Personalized Review", Psychological Science 25(3), 639-647: in a middle-school course, personalized review gave +16.5% over massed review and +10.0% over generic spaced review on a cumulative exam one month after the semester — [Sage](https://journals.sagepub.com/doi/abs/10.1177/0956797613504302); [reprint](https://home.cs.colorado.edu/~mozer/Research/Selected%20Publications/reprints/LindseyShroyerPashlerMozer2014Published.pdf)
- Settles & Meeder (2016) HLR: error reduced over 45% vs baselines in predicting recall (Duolingo data, about 13M traces) — [ACL Anthology](https://aclanthology.org/P16-1174/); [code](https://www.github.com/duolingo/halflife-regression)

### Inferences
- For exam preparation (weeks to months horizon), retention interval is long, so spacing across sessions matters; the pre/post diagnostic gap in the project (probably days to weeks) is a retention interval, so a policy with a review component should look better on a delayed post-test than a pure "weakest chapter" policy, and the simulators need a forgetting term to show this (BKT without forgetting and basic IRT drift may not).
- Cepeda/Roediger/Rowland studies are mostly verbal recall or prose; transfer to multi-step engineering math/physics problems is an extrapolation.

### Gaps
- Leitner, SM-2, and FSRS: no peer-reviewed learning-gain evidence retrieved (FSRS documentation is community-maintained; not searched). Do not claim FSRS effect sizes.
- Effect sizes for Cepeda 2006 not extracted.

## 5. Mastery learning, over-practice, interleaving vs blocking

### Takeaway
Mastery learning has positive but contested effects; over-practice past mastery wastes time without learning benefit (supports moving on from a mastered chapter). Interleaving across problem types shows moderate effects, including classroom RCTs in math, but heterogeneity is high; this is a sequencing lever the team's "three weakest chapters" policy may suppress.

### Cited Findings
- Interleaving, Rohrer, Dedrick & Stershic (2015), Journal of Educational Psychology 107, 900-908: 126 seventh graders, same problems interleaved vs blocked: d = 0.42 on an immediate test and d = 0.79 on a delayed test — [IES/WWC listing](https://ies.ed.gov/ncee/WWC/Study/80702)
- Rohrer, Dedrick, Hartwig & Cheung (2020), "A Randomized Controlled Trial of Interleaved Mathematics Practice", Journal of Educational Psychology 112, 40-52: preregistered cluster RCT, 54 seventh-grade classes, 4 months; unannounced test 61% vs 38%, d = 0.83; meets WWC standards without reservations — [WWC study 88770](https://ies.ed.gov/ncee/wwc/Study/88770)
- Brunmair & Richter (2019), "Similarity matters: A meta-analysis of interleaved learning and its moderators", Psychological Bulletin 145(11), 1029-1052: 59 studies, 238 effect sizes, overall g = 0.42; stronger when categories are similar to each other; high heterogeneity (I2 = 77% per a secondary source); mathematics subgroup about g = 0.34 and reported to be more variable (secondary sources) — [PubMed 31556629](https://pubmed.ncbi.nlm.nih.gov/31556629/); [Frontiers corrigendum noting variable math results](https://www.ncbi.nlm.nih.gov/pmc/articles/PMC6813467/)
- Mastery learning and over-practice: see section 1 (Kulik et al. 1990; Slavin 1987; Cen et al. 2007)

### Inferences
- "Always practice the three weakest chapters" is blocked-by-weakness practice. Interleaving evidence suggests mixing chapters during practice and review, which the engineering entrance exam (mixed questions) also matches. Add an interleaved policy arm; check that simulators can represent a discrimination/interference benefit, otherwise they cannot reward it (a built-in bias against interleaving).
- Mastery thresholds in BKT (e.g., stop at P(known) > 0.95) are exactly where over-practice concerns arise; compare thresholds.

### Gaps
- No retrieved engineering-entrance-exam-specific or post-bac study.
- Mastery-learning-in-ITS (ALEKS, Cognitive Tutor) effectiveness evidence not retrieved.

## 6. Measuring pre/post progression (Hake gain, criticisms, alternatives, parallel forms, test-retest and practice effects)

### Takeaway
Hake's normalized gain is common but contested: whether it is biased with respect to pretest score is disputed, and alternatives (Marx & Cummings' normalized change, effect sizes, ANCOVA on posttest controlling for pretest) are available. Report more than one.

### Cited Findings
- Bao (2006), Am. J. Physics: compares Hake's class-level gain with the mean of individual normalized gains (usually within about 5%); argues a pretest bias in g — [Bao PDF](https://www.asc.ohio-state.edu/bao.15/Papers/AJP_2006-10-917-g-factor1.pdf); [secondary summary of critiques](https://physport.org/expert/gain)
- Marx & Cummings (2007), "Normalized change", Am. J. Physics: proposed normalized change c (gain over maximum possible gain, or loss over maximum possible loss) to avoid singularities in student-level g — via the same summaries; [PhysPort](https://physport.org/expert/gain)
- Other work compares g with Cohen's d for concept-inventory gains: [arXiv 1612.09180](https://arxiv.org/pdf/1612.09180); a recent defense of continuing to use normalized gain: [arXiv 2407.07730](https://arxiv.org/pdf/2407.07730)
- Individual-level g is unstable when pretest is near ceiling (singularities), noted in the Marx & Cummings motivation (per summaries above)

### Inferences
- With simulated students there is no noise-free "true" ability, so normalized gain should be computed on true latent knowledge (and separately on noisy test scores) to show the effect of measurement noise and ceiling.
- Because the professor's metric is gain between two diagnostics: use parallel forms of equal difficulty, counterbalance their order, and if only one form exists, model a practice/test-retest effect (items remembered) in the simulator, otherwise gain is overstated.
- Report distributions (mean, CI over simulated cohorts and seeds), paired differences vs baseline with the same simulated students, and Hake g alongside raw gain and standardized effect size.

### Gaps
- Original Hake (1998) paper not retrieved/verified here; Bao/Marx papers read only through summaries.
- No retrieved source quantifying test-retest/practice effects on parallel-form diagnostics for engineering entrance tests.

## 7. Reporting simulation-only results credibly (EDM/AIED norms, same-model pitfalls)

### Takeaway
Simulation-only evidence supports feasibility and robustness claims, not learning claims. The REM idea (cross-model evaluation) is the most cited remedy in this literature. I could not retrieve a source that states a formal EDM/AIED acceptance standard, so the checklist below is inference.

### Cited Findings
- REM explicitly targets mismatch between the policy-derivation model and the simulator (see section 2) — [BibSonomy](https://www.bibsonomy.org/bibtex/2cedfae44c81d73d4cf9dec7db45ea1ee/aho)
- The 2019 review organizes RL-sequencing studies by how they were evaluated and finds mixed success in impacting learning — [catalogue record](https://vufind-test.katalog.k.utb.cz/SummonRecord/FETCH-LOGICAL-c264t-8aeb79a7c6d2e364fb5812877dcbb00228e65b0808218a8a7da491f99046224a3) (abstract-level only)
- Real-world effect sizes on standardized tests are far smaller than on researcher-made tests (Kulik & Fletcher secondary report; Slavin critique), see section 1 — a reason not to extrapolate simulator gains

### Inferences
- Checklist: (1) policy x simulator matrix incl. at least one simulator not used to train; (2) matched random-seed students across policies, paired comparison; (3) sweep nuisance parameters (guess, slip, forgetting, ability spread, noise) and show where the ranking flips; (4) baselines: random fixed difficulty (professor's), random-with-same-ratios, plain "weakest chapter at easy", and an oracle upper bound; (5) ablation of the 70% target; (6) report null/negative cells; (7) never say "improves learning", say "improves simulated gain under models X-Y"; (8) distinguish training-model vs evaluation-model; (9) state that the four models share assumptions (monotone skill growth after practice), so agreement among them is weaker evidence than it looks; (10) state a pre-registered real-student evaluation plan (pilot, counterbalanced forms, RCT) as future work.
- Circularity risk: if the policy chooses items to hit 70% under the same IRT model used to simulate responses, it is evaluated in-distribution; the gain mostly reflects model assumptions (e.g., IRT-drift "learning when challenged").

### Gaps
- No retrieved explicit EDM/AIED reviewer guideline; no systematic study of how often sim-only claims transfer to real students found.
- Specific pitfalls from Doroudi's work (e.g., that policies fitted to one model can underperform under others, with numbers) not verified from full text.
