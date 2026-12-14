# Learner modelling and knowledge tracing (KT): what is established, and what matters with zero data (as of December 2026)

Conventions: "preprint" = arXiv only, not peer reviewed. "Abstract-only" = I read the abstract or landing page, not the full text, so numbers inside the paper were not checked. Several PDF fetches failed (binary PDFs), so any number not shown below was not verified. A few 2026-dated arXiv IDs (26xx.xxxxx) were fetched and exist, but are single preprints and are treated as weak evidence.

## 1. Model families, and what careful benchmarks conclude about deep vs well-tuned simple models

### Takeaway
The careful comparisons agree on a pattern: deep KT (DKT and descendants) beats classical models only modestly, and only reliably when data are large; logistic/IRT-style models with good features win at moderate size, and BKT trails. Most post-2015 "improvements" over vanilla DKT are small, and some of the apparent progress came from evaluation flaws.

### Cited Findings
- Origin of BKT: Corbett & Anderson, "Knowledge tracing: Modeling the acquisition of procedural knowledge", User Modeling and User-Adapted Interaction 4(4):253-278 (Springer dates it 1994, other sources 1995); used for mastery learning in the ACT Programming Tutor — [Springer](https://link.springer.com/doi/10.1007/BF01099821)
- Pelánek (2017), "Bayesian knowledge tracing, logistic models, and beyond: an overview of learner modeling techniques", UMUAI 27:313-350: reviews BKT and logistic models plus neural networks; stresses that the modelling context determines the right model; discusses evaluation — [Springer](https://link.springer.com/10.1007/s11257-017-9193-2), [author preprint](https://www.fi.muni.cz/~xpelanek/publications/umuai-overview.pdf) (abstract/snippet level only)
- Deep families (originals): DKT, Piech et al., NeurIPS 2015, pp. 505-513 — [Stanford copy](https://stanford.edu/~cpiech/bio/papers/deepKnowledgeTracing.pdf); DKVMN, Zhang et al., WWW 2017 — [arXiv 1611.08108](https://arxiv.org/abs/1611.08108); SAKT, Pandey & Karypis, EDM 2019, pp. 384-389 (reported average AUC +4.43% over prior models) — [arXiv 1907.06837](https://arxiv.org/pdf/1907.06837v1.pdf); AKT, Ghosh, Heffernan & Lan, KDD 2020, pp. 2330-2339 (attention with exponential decay, context-aware distance, Rasch-regularised embeddings) — [arXiv 2007.12324](https://arxiv.org/abs/2007.12324); SAINT, Choi et al., "Towards an Appropriate Query, Key, and Value Computation for Knowledge Tracing", L@S 2020 (Transformer encoder-decoder; reports +1.8% AUC on one large dataset; authors' own claim) — [arXiv 2002.07033](https://arxiv.org/abs/2002.07033)
- Gervet, Koedinger, Schneider & Mitchell (2020), "When is Deep Learning the Best Approach to Knowledge Tracing?", JEDM 12(3):31-54, nine real datasets: logistic regression with well-chosen features performs best on moderate-sized datasets and on datasets with many interactions per student; DKT performs best on large datasets or where precise timing information matters; Markov-process methods such as BKT trail; the paper also does ablations and a calibration analysis — [JEDM](https://jedm.educationaldatamining.org/index.php/JEDM/article/view/451), [Zenodo](https://zenodo.org/records/4143614) (abstract-only; I could not read dataset sizes or thresholds)
- Khajah, Lindsey & Mozer (2016), "How Deep is Knowledge Tracing?", EDM 2016: when BKT is extended to capture four regularities (recency, contextualised trial sequence, inter-skill similarity, individual ability variation) using extensions already in the literature, it performs indistinguishably from DKT; DKT's gains are not from discovering novel representations — [arXiv 1604.02416](https://arxiv.org/abs/1604.02416v2) (search-summary level)
- Wilson, Karklin, Han & Ekanadham (2016), "Back to the Basics: Bayesian extensions of IRT outperform neural networks for proficiency estimation", EDM 2016, pp. 539-544 (Knewton): IRT-based methods matched or beat DKT on two public datasets and one proprietary dataset at the finest content granularity tractable for them; a temporal IRT extension helped on autocorrelated data while the RNN did not — [arXiv 1604.02336](https://arxiv.org/abs/1604.02336v1)
- Vie & Kashima (2019), "Knowledge Tracing Machines: Factorization Machines for Knowledge Tracing", AAAI 33(1):750-757: factorization machines subsume the additive factor model, the performance factor model and multidimensional IRT, work with sparse data and accept side information (multiple KCs, attempt counts) — [AAAI](https://ojs.aaai.org/index.php/AAAI/article/view/3853)
- Pavlik, Eglington & Harrell-Williams (2021), "Logistic Knowledge Tracing: A Constrained Framework for Learner Modeling", IEEE Trans. Learning Technologies 14(5):624-639: no single learner model is best in all cases; modelling recent learning matters across datasets, memory terms especially for fact-learning data — [arXiv 2005.00869](https://arxiv.org/abs/2005.00869)
- pyKT benchmark: Liu et al., "pyKT: A Python Library to Benchmark Deep Learning based Knowledge Tracing Models", NeurIPS 2022 Datasets & Benchmarks; 7 datasets, 10 models; improvement of many DLKT approaches is minimal vs vanilla DKT; "The majority of recently proposed DLKT approaches cannot beat the vanilla DKT model" — [NeurIPS](https://proceedings.neurips.cc/paper_files/paper/2022/hash/75ca2b23d9794f02a92449af65a57556-Abstract.html), [arXiv 2206.11460](https://arxiv.org/abs/2206.11460)
- pyKT question-level overall AUC (5-fold means), DKT vs AKT: AS2009 0.7541 vs 0.7853; AL2005 0.8149 vs 0.8306; BD2006 0.8015 vs 0.8208; NIPS34 0.7689 vs 0.8033; Statics2011 0.8222 vs 0.8309; AS2015 0.7271 vs 0.7281; POJ 0.6089 vs 0.6281. AKT's margin is 0.3-3% depending on dataset — [ar5iv of pyKT](https://ar5iv.labs.arxiv.org/html/2206.11460)
- simpleKT (Liu et al., ICLR 2023): Rasch-style question-specific variation plus plain dot-product attention; the arXiv abstract reports 57 wins, 3 ties, 16 losses against 12 DLKT baselines on 7 datasets (a secondary site gives different tallies; trust arXiv) — [arXiv 2302.06881](https://arxiv.org/abs/2302.06881v2)
- Sarsa, Leinonen & Hellas (2022), "Empirical Evaluation of Deep Learning Models for Knowledge Tracing: Of Hyperparameters and Metrics on Performance and Replicability", JEDM 14(2): DLKT generally beats traditional models but often by a small margin and not always; simple baselines (e.g. mean prediction) sometimes win on accuracy; the metric used to select hyperparameters changes model rankings; replicability problems in prior work — [JEDM](https://jedm.educationaldatamining.org/index.php/JEDM/article/view/553), [arXiv 2112.15072](https://arxiv.org/abs/2112.15072v4)
- 2024-2026 models: DKT2 (xLSTM, Rasch input module, IRT output module; reports beating 18 baselines on three large datasets; accepted to ECML-PKDD 2025; arXiv preprint) — [arXiv 2501.14256](https://arxiv.org/abs/2501.14256). Mamba-based and other models report XES3G5M AUC around 0.83-0.87 (e.g. CDFKT 0.8688), but with different splits and baselines, self-reported and unreplicated — [IJCAI 2025 DenoiseKT](https://ijcai.org/proceedings/2025/1069.pdf) (from a search summary; CDFKT/MCKT numbers not independently opened)
- A single-author preprint (Nov 2026) finds that on ASSISTments 2015, with matched history windows, an order-aware logistic model slightly beat a GRU on Brier score (0.17389 vs 0.17514 at a 20-event window; count-based logistic 0.17667), and that 817 of 4,148 shared learners had different ordered sequences between a pinned ASSISTments 2009 mirror and the official release. The author says results are cohort-specific — [arXiv 2611.32489 (preprint)](https://arxiv.org/abs/2611.32489)
- Eedi 2026 EDM poster (Bhattacharyya, Mitton, Abboud, Woodhead): on student-held-out data (12,800 training students, 1,600 validation students), SAKT 72.7% accuracy and DKT 71.8%; a text-embedding model (SemKT) 72.8%; zero-shot LLMs (GPT-4o-mini 58.6%, Qwen2.5-7B 64.6%, Gemini-2.5-flash-lite 66.5%) fail to beat the 66.5% item-mean baseline — [EDM 2026 poster](https://educationaldatamining.org/edm2026/proceedings/2026.EDM.poster-demo-papers.379/index.html)

### Inferences
- The team's reproduced AUCs (DKT 0.79, SAKT 0.77, AKT 0.82 on XES3G5M) are consistent with the independent table in the LKT paper (DKT 0.7852, SAKT 0.7693, AKT 0.8207 on a translated XES3G5M; see section 2). So the reproduction looks sane.
- XES3G5M has 5.5M interactions and 18k students (see section 2). The team's regime (zero real answers; likely hundreds to a few thousand students at launch) is the regime in which Gervet and Wilson found simple/IRT-style models equal or better. Reproducing deep-KT AUCs on a big dataset says little about expected performance on a small one.
- A gap of 0.3-3 AUC points between DKT and AKT, under protocols where leakage is easy (section 5), is small relative to the effect of features, split and metric choices.

### Gaps
- Gervet's concrete size thresholds (students/interactions at which DKT overtakes logistic regression) were not retrievable (PDF fetch failed); only the abstract-level statement is cited.
- No independent replication found for the 2025-26 models (DKT2, Mamba variants) or their XES3G5M numbers.
- Khajah et al. details (datasets, magnitudes) are from search summaries, not the paper text.

## 2. Cold start for new items and students: content-aware KT, text embeddings, LLM-based KT

### Takeaway
Text helps item cold start in several recent papers, but gains are dataset- and protocol-dependent, often come without numbers in the abstracts, and are small or absent when data are small or the baseline is strong. The team's null result (0.711 vs 0.717) is plausible, not an anomaly. Zero-shot LLM prediction of student responses is poor; fine-tuned LMs or cached embeddings feeding a specialised model are what work.

### Cited Findings
- XES3G5M (Liu et al., NeurIPS 2023 Datasets & Benchmarks): 7,652 questions, 865 KCs, 5,549,635 interactions, 18,066 students; includes question text (original Chinese), answers and KC auxiliary information; benchmarks 19 DLKT models — [NeurIPS abstract](https://proceedings.neurips.cc/paper_files/paper/2023/hash/67fc628f17c2ad53621fb961c6bafcaf-Abstract.html), [GitHub](https://github.com/ai4ed/XES3G5M)
- LKT (Lee et al., "Language Model Can Do Knowledge Tracing", June 2024, arXiv preprint): on the GPT-4-translated XES3G5M-T, 5-fold AUC: LKT variants 0.825-0.851 (DeBERTa-v3 0.8513, RoBERTa 0.8508) vs DKT 0.7852, DKVMN 0.7792, SAKT 0.7693, GKT 0.7727, AKT 0.8207. On the small DBE-KT22 dataset the order reverses: DKT 0.7819, DKVMN 0.7831, SAKT 0.7782, AKT 0.7984 vs LKT 0.69-0.76 (best RoBERTa 0.7643). The authors say LMs win on the large dataset and DLKT wins on the small one; they also claim LKT handles cold start (pre-train on one dataset, transfer to small subsets or zero-shot; shown in figures, no numbers in the text I could read) — [arXiv 2406.02893 (preprint)](https://arxiv.org/abs/2406.02893), [HTML](https://arxiv.org/html/2406.02893)
- Text-LENS (Khan, Li, Shen, Rafferty; EDM 2025 poster): swapping item IDs for text embeddings in a partial VAE matches LENS on seen items and "improves upon it in a variety of conditions involving unseen items"; tested on Eedi and an LLM-generated dataset; no numbers in the abstract; the authors say further evaluation is needed before deployment — [arXiv 2507.08154](https://arxiv.org/abs/2507.08154)
- PICKT (Lee, Lee, Sohn, Cho; arXiv Dec 2025, revised Sep 2026, preprint): fused question text, knowledge map and difficulty features improve robustness on new questions; difficulty feature especially informative for very hard questions; abstract gives no numbers — [arXiv 2512.07179](https://arxiv.org/abs/2512.07179)
- SINKT (preprint): reports that existing KT models struggle on unseen questions with AUC below 0.6 and that an LLM-aided inductive model does better — [arXiv 2407.01245](https://arxiv.org/pdf/2407.01245) (from a search snippet; not read in full)
- A cold-question MathBERT study (MDPI Applied Sciences) reports gains only in a skill-preserved setting and says its results do not establish generalisation to unseen students, skills or datasets — [MDPI](https://www.mdpi.com/2076-3417/16/17/8351) (search summary)
- Eedi 2026 poster (above): a specialised KT model using cached Qwen3-0.6B embeddings of question, construct, explanation and misconception text reached 72.8% vs SAKT 72.7% (a 0.1-point difference); zero-shot LLMs were worse than the item-mean baseline; the authors skip each student's first 10 questions to "avoid cold-start issues" — [EDM 2026 poster](https://educationaldatamining.org/edm2026/proceedings/2026.EDM.poster-demo-papers.379/index.html)
- New-student cold start: Bhattacharjee & Wayllace (AIED 2025) train on past students and test on entirely new students with DKT, DKVMN and SAKT on ASSISTments 2009/2015/2017: all models struggle initially and improve with more interactions; SAKT has higher initial accuracy — [arXiv 2505.21517](https://arxiv.org/abs/2505.21517). Zhang, Das, Baker & Scruggs (EDM 2021, pp. 625-629) found deep KT's edge came partly from stronger predictions when a student starts a skill; a 2026 replication on FoundationalASSIST says performance varies by practice trajectory and problem type — [arXiv 2606.11004 (preprint)](https://arxiv.org/abs/2606.11004)
- Text-only LLM estimates of item difficulty are modest: roughly r about 0.3-0.4 against IRT difficulty (best BEA 2024 shared-task system about 0.27 Pearson on medical items; pairwise zero-shot ChatGPT-3.5 Spearman 0.404 on reading items); simulated-respondent methods and added non-text features reach higher (0.77 reported with embeddings plus linguistic and test features) — [medical items, arXiv 2610.38402](https://arxiv.org/pdf/2610.38402), [reading comprehension, arXiv 2502.20663](https://arxiv.org/pdf/2502.20663) (search-summary level; mostly preprints)

### Inferences
- Where text helps (LKT on XES3G5M-T), the model is a fine-tuned LM that sees 5.5M interactions; the advantage disappears on the small DBE-KT22. A frozen-embedding add-on to a small ID-based model trained on little data is the weakest form of the idea, which fits the team's 0.711 vs 0.717.
- Text can help item cold start only if the embedding captures what drives difficulty. For maths and physics exam items, difficulty depends on multi-step reasoning, not surface wording; the LLM-difficulty literature (r about 0.3-0.4) supports a weak prior at best.
- With 1,866 questions in 37 chapters, chapter membership (a categorical hierarchy) is probably a stronger and cheaper cold-start signal than a text embedding. This is my inference; none of the sources tested it.

### Gaps
- I found no peer-reviewed paper reporting a clean null or negative result for question-text embeddings on unseen questions, nor a controlled with/without-text unseen-question comparison on XES3G5M with numbers. The "text did not help" evidence is the team's own run plus the weak signals above.
- The LKT cold-start figures had no extractable numbers; the DKT bar at 0.5 in its zero-shot figure reflects that DKT cannot transfer, not a measured result.
- Whether 0.711 vs 0.717 is within seed noise is unknown (the LKT table shows SDs from 0.001 to 0.04 depending on model).

## 3. Forgetting and time: half-life regression, DAS3H, memory models

### Takeaway
Time-aware models (HLR, DAS3H, ACT-R-style) predict recall better than time-blind ones, and a randomised classroom study showed that model-based personalised review improved retention. But the evidence is strongest for fact learning (vocabulary); for problem-solving skills it is thinner.

### Cited Findings
- Settles & Meeder (2016), "A Trainable Spaced Repetition Model for Language Learning", ACL 2016, pp. 1848-1858: half-life regression (HLR) combines memory-decay theory with ML on Duolingo logs. The abstract-level claims (error reduced by over 45% vs baselines at predicting recall; 12% engagement gain in an operational study) reached me only through a mailing-list quote of the abstract, so check the PDF before citing — [ACL Anthology](https://aclanthology.org/P16-1174/), [code and data](https://www.github.com/duolingo/halflife-regression)
- Choffin, Popineau, Bourda & Vie (2019), "DAS3H: Modeling Student Learning and Forgetting for Optimally Scheduling Distributed Practice of Skills", EDM 2019: extends the additive factor model with a representation of how past practice per skill is distributed over time; allows skill-specific learning and forgetting curves; reported to outperform other state-of-the-art EDM models on three real datasets — [arXiv 1905.06873](https://arxiv.org/abs/1905.06873)
- Pavlik et al. (LKT): modelling recent learning matters across datasets, memory terms especially for fact learning — [arXiv 2005.00869](https://arxiv.org/abs/2005.00869)
- AKT's attention uses exponential decay with a context-aware distance, a forgetting-flavoured mechanism — [arXiv 2007.12324](https://arxiv.org/abs/2007.12324)
- Gervet et al.: DKT does best where precise temporal information matters most — [Zenodo](https://zenodo.org/records/4143614)
- Randomised classroom evidence: Lindsey, Shroyer, Pashler & Mozer (2014), Psychological Science 25(3):639-647. In a semester-long middle-school foreign-language course, personalised review (individual-difference inference plus a memory theory) gave a 16.5% gain over massed study and 10.0% over a one-size-fits-all spaced schedule on a cumulative exam a month after the semester — [reprint](https://home.cs.colorado.edu/~mozer/Research/Selected%20Publications/reprints/LindseyShroyerPashlerMozer2014Published.pdf)
- Tabibian et al. (2019), "Enhancing human learning via spaced repetition optimization", PNAS 116(10):3988-3993: MEMORIZE schedules derived by stochastic optimal control; the evidence is a large natural experiment on a language-learning platform, which the authors report favours their algorithm — [PMC](https://pmc.ncbi.nlm.nih.gov/articles/PMC6410796)
- Caution on spaced-repetition evaluation: a Sept 2026 preprint argues that test-set accuracy is weak evidence of memory-model quality, because logs come from existing schedulers and new models must extrapolate beyond them — [arXiv 2610.10548 (preprint)](https://arxiv.org/abs/2610.10548)

### Inferences
- For a quiz platform preparing students for a fixed exam date, a per-chapter recency/decay term (as in DAS3H, or exponential decay on chapter ability) is the cheap, defensible form of "time drift"; full half-life machinery needs repeated exposure to the same item or skill with long gaps, which the team will not have initially.
- The team's optional time drift is on the right side of the evidence, but its value can only be validated with real timestamps.

### Gaps
- No evidence found that forgetting terms improve outcomes for multi-step maths and physics problem solving (as opposed to vocabulary and facts). DAS3H's three datasets and their domains were not checked.
- Settles & Meeder figures unverified at the PDF level.

## 4. Does better next-answer prediction translate into better learning?

### Takeaway
Weakly and indirectly at best. Prediction accuracy and learning gains are different targets; mastery-criterion design (threshold, data used) matters more than the learner model; randomised evidence exists mostly at the whole-tutor or scheduling level, not for comparing prediction models.

### Cited Findings
- Pelánek & Řihák (2017), "Experimental Analysis of Mastery Learning Criteria", UMAP 2017, pp. 156-163: the data used for the mastery decision and the threshold settings matter more than the choice of learner-modelling technique; a simple exponential moving average is a suitable criterion; ways to choose the threshold are proposed — [Masaryk Univ. record](https://is.muni.cz/publication/1392193/en/Experimental-Analysis-of-Mastery-Learning-Criteria/Pelanek-Rihak). A 2018 journal follow-up exists: "Analysis and design of mastery learning criteria", New Review of Hypermedia and Multimedia (same record family)
- Pane, Griffin, McCaffrey & Karam (2014), "Effectiveness of Cognitive Tutor Algebra I at Scale", Educational Evaluation and Policy Analysis 36(2):127-144: a randomised trial of matched school pairs found no first-year effect and positive second-year effects, about 8 percentile points for the median student; WWC rates it as meeting standards without reservations — [RAND](https://www.rand.org/pubs/external_publications/EP50410.html), [WWC](https://ies.ed.gov/ncee/WWC/study/82197). This tests a tutoring curriculum, not a prediction model
- Lindsey et al. (2014) (section 3) is a randomised classroom test where a student model used for scheduling improved retention — [reprint](https://home.cs.colorado.edu/~mozer/Research/Selected%20Publications/reprints/LindseyShroyerPashlerMozer2014Published.pdf)
- A JEDM 2018 paper titled "Deep Learning vs. Bayesian Knowledge Tracing: Student Models for Interventions" (ERIC EJ1195512; authors not confirmed by me) is reported in a search summary to find that BKT variants were best at predicting post-test scores while LSTM variants were best at predicting learning gains, so the "best" model depends on the outcome — [ERIC](https://eric.ed.gov/?id=EJ1195512) (secondary summary only; the page failed to load for me)
- Pelánek (2015), "Metrics for Evaluation of Student Models", JEDM 7(2):1-19: argues MAE should not be used and AUC should be used more critically, depending on the intended use of the model; RMSE uses absolute probabilities, AUC only their ordering — [JEDM](https://jedm.educationaldatamining.org/index.php/JEDM/article/view/JEDM087), [PDF](https://www.fi.muni.cz/~xpelanek/publications/metrics.pdf)
- Doroudi & Brunskill (2017), "The Misidentified Identifiability Problem of Bayesian Knowledge Tracing", EDM 2017: BKT is identifiable under mild parameter conditions; the real issue is "semantic model degeneracy" (best-fit parameters contradicting the model's meaning) — [BibTeX record](https://bibtex.github.io/EDM-2017-DoroudiB.html), [catalog abstract](https://searchworks.jioinstitute.edu.in/articles/eric__ED596611)

### Inferences
- AUC measures ranking of answers, which a mastery decision does not use directly; mastery decisions depend on calibration and the stopping threshold. An AUC gain of 0.01-0.03 from a deeper model does not imply less over- or under-practice.
- For an exam-prep platform the useful outcomes are score on a held-out exam-like test, time to reach a given proficiency, and retention at the exam date. None can be measured with zero answers; plan an A/B or pre/post design as soon as real students arrive.

### Gaps
- I did not find a peer-reviewed randomised comparison of two knowledge-tracing models on learning outcomes. Evidence is indirect (tutor-level RCTs, scheduling RCTs).
- Over-/under-practice quantification (e.g. Lee & Brunskill 2012; Beck & Gong on wheel-spinning) was not retrieved; I did not verify those papers.
- A blog-only claim that BKT systematically underestimates mastery of above-average learners was not verified and is not cited as fact.

## 5. Evaluation pitfalls: leakage, splits, metrics, duplicated records

### Takeaway
Leakage and protocol differences have inflated published KT results (8-13% mean gains from one specific mistake in pyKT's measurement). Student-level splits, question-level (not KC-expanded) evaluation, calibration reporting and clean data are the minimum.

### Cited Findings
- Label leakage in KC-expanded sequences: pyKT shows one-by-one evaluation of multi-KC questions leaks the answer. DKT AUC on AS2009 rises from 0.7419 (all-in-one) to 0.8262 (one-by-one) and on AL2005 from 0.8146 to 0.9218; mean gains across models are 8.38% and 13.09%; the authors "do not recommend" KC-level one-by-one evaluation — [ar5iv pyKT](https://ar5iv.labs.arxiv.org/html/2206.11460)
- pyKT split protocol: 20% of students randomly withheld as the test set; the remaining 80% split into 5 folds (4 train, 1 validation), by student sequence — [ar5iv pyKT](https://ar5iv.labs.arxiv.org/html/2206.11460)
- Question-level and KC-level AUC differ: AS2009 AKT 0.7853 (question level) vs 0.7650 (KC level); on AL2005 DKT (0.8146) slightly beats AKT (0.8091) at KC level — [ar5iv pyKT](https://ar5iv.labs.arxiv.org/html/2206.11460)
- Xiong, Zhao, Van Inwegen & Beck (2016), "Going Deeper with Deep Knowledge Tracing", EDM 2016, pp. 545-550: reports data problems in the commonly used ASSISTments 2009 release (including duplicated rows and inconsistent skill tagging); my details come from search summaries — [BibTeX](https://bibtex.github.io/EDM-2016-XiongZIB.html). A survey notes the original ASSISTments 2009 data has duplicate records and scaffolding problems treated as main problems — [survey, arXiv 2105.15106](https://arxiv.org/pdf/2105.15106) (secondary)
- A Nov 2026 single-author preprint reports provenance differences (817 of 4,148 learners with different ordered sequences between a mirror and the official ASSISTments 2009 release) and that model rankings depend on how much history each model sees — [arXiv 2611.32489 (preprint)](https://arxiv.org/abs/2611.32489)
- Metric choice: Pelánek (2015) and Pelánek (2017, UMAP adjunct, "Measuring predictive performance of user models: The details matter": even details of metric computation matter) — [JEDM 2015](https://jedm.educationaldatamining.org/index.php/JEDM/article/view/JEDM087), [Masaryk record](https://is.muni.cz/publication/1414250/cs/Measuring-predictive-performance-of-user-models-The-details-matter/Pelanek?lang=en). Sarsa et al.: the hyperparameter-selection metric changes rankings; mean prediction sometimes beats DLKT on accuracy — [JEDM](https://jedm.educationaldatamining.org/index.php/JEDM/article/view/553)
- Calibration: Gervet et al. include a calibration analysis because well-calibrated probabilities matter for downstream decisions — [Zenodo](https://zenodo.org/records/4143614)
- The Eedi 2026 poster held out validation students and skipped each student's first 10 responses; such choices affect comparability with full-sequence protocols — [EDM 2026 poster](https://educationaldatamining.org/edm2026/proceedings/2026.EDM.poster-demo-papers.379/index.html)

### Inferences
- The team's 0.711 vs 0.717 comparison on unseen questions needs: question-level (not KC-expanded) evaluation, held-out questions absent from every training sequence, a student-level split, several seeds with SDs, and a no-text baseline of matched capacity. A difference of 0.006 AUC is inside typical across-fold SD for some models (the LKT table shows SDs up to 0.04 for some variants).
- For a platform with real use, report AUC, log-loss or Brier, and a calibration curve; AUC alone cannot reveal over-confident mastery estimates.

### Gaps
- The exact count of duplicated records in ASSISTments 2009 and the effect size reported by Xiong et al. were not verified from the full text.
- I did not find a standard published protocol for unseen-question splits in XES3G5M beyond the pyKT and XES3G5M benchmark splits.

## 6. What a system with zero data should start with, and how to transition

### Takeaway
Start with an interpretable, low-parameter model (Rasch/IRT-style ability per chapter plus item difficulty with priors, or Elo-style online updates), log everything needed to fit richer models later, and move to logistic/KTM-style models, then deep models only when data volume justifies it. Do not ship a complex model whose only evidence is simulation.

### Cited Findings
- Elo-style rating for adaptive educational systems: Pelánek (2016), Computers & Education, doi 10.1016/j.compedu.2016.03.017: simple and online; updates student skill and item difficulty together after each answer; case study in adaptive geography practice — [author manuscript](https://www.fi.muni.cz/~xpelanek/publications/CAE-elo.pdf) (snippet level); a 2025 paper critiques Elo's bias and variance in measurement — [PMC](https://pmc.ncbi.nlm.nih.gov/articles/PMC12784335)
- Simple models win at small and moderate size (Gervet 2020; Wilson 2016; Khajah 2016) — see section 1
- Mastery criteria matter more than the model (Pelánek & Řihák 2017) — see section 4
- Rasch calibration stability: Linacre (1994) frames stability as the modelled standard error (99% confidence of staying within 1 logit requires SE about 1/2.6 logits); a review cites Linacre for a rule of thumb of a few hundred examinees per item in high-stakes calibration; Linacre also says results from 1,000 participants would unlikely differ noticeably from 200 — [Linacre, rasch.org](https://www.rasch.org/rmt/rmt74m.htm) (snippet; exact table not read)
- Text-based difficulty priors are weak (r about 0.3-0.4) — see section 2
- DKT2, simpleKT and AKT embed Rasch-style item terms inside deep models, so IRT remains the base even in newer models — [arXiv 2501.14256](https://arxiv.org/abs/2501.14256), [arXiv 2302.06881](https://arxiv.org/abs/2302.06881v2), [arXiv 2007.12324](https://arxiv.org/abs/2007.12324)
- Logistic KT frameworks (KTM, LKT) are a natural intermediate step because they absorb multiple KCs, attempts and recency as features — [AAAI](https://ojs.aaai.org/index.php/AAAI/article/view/3853), [arXiv 2005.00869](https://arxiv.org/abs/2005.00869)
- Cold start for new students is a documented weakness of deep KT models (Bhattacharjee & Wayllace 2025) — [arXiv 2505.21517](https://arxiv.org/abs/2505.21517)

### Inferences (proposed staging; my synthesis, not from a single source)
1. Day 0, priors only: item-difficulty prior from chapter, source/level, teacher ratings and optionally an LLM difficulty rating at low weight; student ability by chapter, shrunk to a global ability; show uncertainty. Use an explicit, simple mastery rule (moving average or posterior cut), since threshold choice matters more than model.
2. First hundreds of responses: Elo/online Rasch updates with a decaying learning rate. Log timestamps, attempt numbers, response times, hints, first-attempt flags, chosen distractors, and which policy chose each item (to avoid the scheduler-dependence flagged in the 2026 spaced-repetition preprint). Keep a student-level and a question-level holdout from the start.
3. A few hundred responses per item: calibrate IRT difficulty (and possibly discrimination) and compare with the Elo baseline on held-out students using AUC, log-loss and calibration.
4. Thousands of students with many interactions each: test KTM/PFA/DAS3H-style logistic models with recency/forgetting features against the hierarchical chapter model. Consider deep KT (DKT/AKT/simpleKT) only if it beats the tuned logistic baseline under the pyKT-style protocol and its calibration is acceptable.
5. Text embeddings: re-test the cold-item prior once items have real calibrations (predict calibrated difficulty from text plus chapter); adopt only if it beats a chapter-mean prior out of sample.

### Gaps
- No source gives a numeric data threshold for moving from Elo/IRT to deep KT; Gervet gives only qualitative regimes.
- The few-hundred-per-item calibration figure is secondary and is for fixed-form high-stakes testing, not adaptive practice with sparse, selection-biased responses.
- I found no published report of a system following exactly this zero-data-to-deep transition for an exam-prep platform.

## 7. Per-skill hierarchical/Bayesian models that shrink toward a global ability: prior work and names

### Takeaway
The idea exists under several names: hierarchical Bayesian latent-factor KT (Khajah et al. 2014), prior-per-student and individualised BKT (Pardos & Heffernan 2010; Yudelson et al. 2013), item-difficulty KT (KT-IDEM), multidimensional IRT and factorization machines (KTM), and the general partial-pooling or mixed-effects view. The team's chapter-level model with a global ability is a multilevel Rasch/MIRT-like model; I found no source evaluating it for post-bac entrance prep, so its benefit remains unproven outside simulation.

### Cited Findings
- Khajah, Wing, Lindsey & Mozer (2014), "Integrating latent-factor and knowledge-tracing models to predict individual differences in learning", EDM 2014, pp. 99-106: a hierarchical Bayesian model combining knowledge tracing with latent-factor modelling of student differences — [BibTeX](https://bibtex.github.io/EDM-2014-KhajahWLM.html), [PDF](https://home.cs.colorado.edu/~mozer/Research/Selected%20Publications/reprints/KhajahWingLindseyMozer2014.pdf) (full results not read)
- Pardos & Heffernan (2010), "Modeling Individualization in a Bayesian Networks Implementation of Knowledge Tracing", UMAP 2010, LNCS 6075, pp. 255-266: the Prior Per Student (PPS) model; standard KT is a special case; the best strategy for each student's prior used information from multiple skills; a secondary source says it does not always beat standard KT — [Springer](https://rd.springer.com/chapter/10.1007/978-3-642-13470-8_24), [Berkeley record](https://www.ischool.berkeley.edu/research/publications/2010/modeling-individualization-bayesian-networks-implementation-knowledge)
- Pardos & Heffernan (2011), "KT-IDEM: Introducing Item Difficulty to the Knowledge Tracing Model", UMAP 2011, LNCS 6787, pp. 243-254: item-specific guess and slip parameters; reduces to standard KT when all items are identical — [DOI 10.1007/978-3-642-22362-4_21](https://unpaywall.org/10.1007%2F978-3-642-22362-4_21)
- Yudelson, Koedinger & Gordon (2013), "Individualized Bayesian Knowledge Tracing Models", AIED 2013, LNCS 7926, pp. 171-180: adds student-specific parameters in stages; per secondary summaries, individualising the learning rate helped more than individualising initial mastery — [DOI](https://doi.org/10.1007/978-3-642-39112-5_18)
- Vie & Kashima (2019): KTM unifies AFM, PFA and multidimensional IRT in one factorization-machine model with side information — [AAAI](https://ojs.aaai.org/index.php/AAAI/article/view/3853)
- Khajah et al. (2016) list individual ability variation and inter-skill similarity among the regularities BKT must capture to match DKT, which motivates sharing strength across skills and students — [arXiv 1604.02416](https://arxiv.org/abs/1604.02416v2)
- Wilson et al. (2016): Bayesian IRT extensions (hierarchical priors, temporal drift) outperform DKT at the finest tractable granularity on the datasets tested — [arXiv 1604.02336](https://arxiv.org/abs/1604.02336v1)
- DAS3H and LKT allow per-skill learning and forgetting curves with student and skill intercepts — [arXiv 1905.06873](https://arxiv.org/abs/1905.06873), [arXiv 2005.00869](https://arxiv.org/abs/2005.00869)

### Inferences
- Names to use in the report: multilevel/hierarchical (partial-pooling) IRT; multidimensional IRT with a general factor plus chapter-specific factors (bifactor-like); hierarchical Bayesian KT (Khajah 2014); prior-per-student BKT; individualised BKT; KT-IDEM for item effects; KTM for the logistic-feature view. These categorisations are mine, based on the cited abstracts. I found no paper using the exact phrase "chapter level shrunk toward a global level".
- Shrinkage pays off most when each student has few answers per chapter (the early-use regime); with many answers it converges to per-chapter estimates. This is standard statistical behaviour; I did not verify it in an educational source here.

### Gaps
- No full-text verification of effect sizes in Pardos 2010, Yudelson 2013 or Khajah 2014 (abstracts and summaries only).
- Did not locate a paper that evaluates a multilevel Rasch model with a time-drift term against KTM/DAS3H on a public dataset.
- Not searched: Bayesian hierarchical IRT in psychometrics journals, and Deep-IRT (arXiv 1904.11738), which appeared in results but was not read.
