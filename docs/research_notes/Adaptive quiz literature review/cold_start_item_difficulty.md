# Cold-start item difficulty estimation (no student responses), state as of Dec 2026

Coverage note: research was capped at ~25 tool calls. Primary-source full text was readable only for Acquaye et al. (arXiv HTML) and SMART (arXiv HTML). PDFs of the BEA overview, Li et al., Xiong et al., Brant et al. and the CEUR paper could not be parsed; for those only abstract-level facts are reported. Anything marked UNVERIFIED comes from a search-engine summary or memory and should be checked before citing.

## 1. Direct judgement: how well do experts and LLMs rate difficulty directly?

### Takeaway
Direct LLM rating is weak-to-moderate and inconsistent. On NAEP math, asking models for percent-correct gave essentially zero correlation; on medical and K-5 items, direct ratings reach roughly rho 0.4-0.5 (medical) and "moderate to strong" (K-5). Pairwise judgments beat absolute ratings. The current 1-5 LLM extraction rating is therefore a weak but not worthless prior, and should be validated, not trusted.

### Cited Findings
- NAEP math (631 MCQs, grades 4/8/12), direct prompting for percent-correct, all 10 open models: Pearson about -0.14 to 0.14; GPT-4o 0.15 / 0.06 / 0.01 (grades 4/8/12). [Acquaye et al., arXiv 2601.09953 (preprint)](https://arxiv.org/html/2601.09953v2)
- Medical licensing items (USMLE, PANCE), open-weight LLMs: best configuration Spearman rho .447 (USMLE) and .494 (PANCE); Claude Opus 5 direct absolute judgments .443 / .488; the best BEA 2024 system is cited as .25 on USMLE. Pairwise difficulty judgment was "the most consistent individual LLM signal"; simulated-examinee signals (correctness, keyed-answer probability, entropy, top-2 probability gap) added only small gains. [Xiong, Walker, Jiang, "LLMs as Judges and Examinees for Medical Item Difficulty Prediction", arXiv 2610.38402 (preprint, Oct-Nov 2026)](https://arxiv.org/abs/2610.38402). Note: abstract page only; I did not read the tables.
- ENEM (Brazil, 1,031 items, official IRT parameters, 10 LLMs): "moderate" rank correlation, systematic underestimation of difficulty, worse on multimodal items; authors recommend LLMs as "calibrated screeners". Exact coefficients not retrieved. [Brant, Kuehn, Pang, arXiv 2602.06631 (preprint, Feb 2026)](https://arxiv.org/abs/2602.06631)
- K-5 math and reading, 5,170 items: direct LLM rating "moderate to strong" correlation, weaker in early grades; LLM-extracted cognitive/linguistic features fed to random forest / gradient boosting reached r up to 0.87 (better than direct rating). [Razavi & Powers, arXiv 2504.08804 (preprint; a 2026 journal DOI 10.1016/j.ijaied.2026.100015 is listed)](https://arxiv.org/abs/2504.08804). Note: r=0.87 is on a large item pool with in-distribution training, not cold-start on a new bank.
- A workshop paper (CEUR Vol-4287, paper 3) reportedly finds a best LLM configuration beats an ensemble of human raters (Spearman 0.665 vs 0.577). UNVERIFIED: only a search snippet; PDF unreadable, dataset and authors not confirmed. [CEUR-WS Vol-4287](https://ceur-ws.org/Vol-4287/paper3.pdf)
- Li et al. (ACL 2026 camera-ready, arXiv preprint 2512.18880), >20 models on medical knowledge and math reasoning: model scale does not reliably improve human-AI difficulty alignment; models converge on a shared "machine consensus"; strong models cannot simulate weaker students even when told to; poor introspection. [Li, Chen, Xiao, Chen, Jiao, Zhou](https://arxiv.org/abs/2512.18880)

### Inferences
- Rank ordering within a coherent topic is likelier to be recoverable than absolute p-values; pairwise comparison within chapter/subject is a better protocol than absolute 1-5 scores (supported by Xiong et al.).
- Expert human ratings: I found no clean primary figure for single-expert vs p-value correlation in this search; only the unverified CEUR claim about a human ensemble (0.577).

### Gaps
- No verified primary figure for single human expert rating vs empirical difficulty (classic literature, e.g. Impara & Plake; Bejar) was retrieved.
- Exact ENEM coefficients not retrieved.

## 2. Text-based prediction (QDET, BEA 2024, fine-tuned encoders)

### Takeaway
Text-only supervised models give modest gains over trivial baselines and need labelled items; BEA 2024 best systems barely beat a mean predictor. With zero labels on your bank, they cannot be used directly; they could only be trained on an external dataset and transferred, which is poorly supported.

### Cited Findings
- BEA 2024 shared task: 667 retired USMLE MCQs (466 train / 201 test), difficulty and response time; 17 teams submitted, 12 system papers. [Yaneva et al., "Findings from the First Shared Task...", BEA 2024, pp. 470-482](https://aclanthology.org/2024.bea-1.39/); split from [Rogoz & Ionescu, UnibucLLM, arXiv 2404.13343](https://arxiv.org/html/2404.13343v1)
- UnibucLLM difficulty RMSE on the test set: submitted runs 0.308 (rank 9/43), 0.328 (30/43), 0.337 (34/43); post-competition SVR+BERT 0.281 (would be 1/44). Response time RMSE 26.07 (7/34) best submitted, 25.61 post-hoc. [UnibucLLM](https://arxiv.org/html/2404.13343v1)
- Official baseline RMSE and Pearson values were NOT retrieved (overview PDF unreadable). I recall the dummy baseline being close to 0.31 RMSE, which would make 0.281 roughly 10% better; UNVERIFIED, check the overview PDF table.
- Benedetto's quantitative comparison (three public datasets: reading comprehension MCQ, science MCQ, math): Transformers best across domains, DistilBERT close to BERT; hybrids often better; linguistic features good for reading comprehension, TF-IDF/word2vec better for domain knowledge. [Benedetto, arXiv 2305.10236 (preprint; AIED 2023 per search summary)](https://arxiv.org/abs/2305.10236). Secondary sources cite "up to 6.5% RMSE improvement" (UNVERIFIED, from a search snippet).
- Benedetto et al., survey of QDET, ACM Computing Surveys 2023 (DOI 10.1145/3556538, "Introducing question difficulty estimation from text" taxonomy per search result). Title and exact content not read. [DOI](https://doi.org/10.1145/3556538)
- Hoyl (Stanford project, arXiv 2602.00034, preprint): LLM-extracted pedagogical features (solution steps, cognitive complexity, misconceptions) plus a neural net predicting simulated responses, over 250,000 real responses on math, Pearson about 0.78 on unseen questions. A search summary also quoted 0.85, but the abstract page says about 0.78; use 0.78. [arXiv 2602.00034](https://arxiv.org/abs/2602.00034)
- SMART baselines on small real-response datasets: fine-tuned ModernBERT difficulty regressor PCC 0.49 (Smarter Balanced, 49 items) and -0.04 (CodeWorkout, 50 items); SBERT kNN mean 0.60 / 0.19; SBERT random forest 0.40 / 0.18. [SMART](https://arxiv.org/html/2507.05129)

### Inferences
- Labelled-data needs: BEA used 466 labelled items; SMART's CodeWorkout test sets 49-50 items with high variance. Supervised text models trained on <500 items are at the edge of usefulness; a hybrid with real responses (Section 6) is the realistic route.

### Gaps
- No verified "how much labelled data is needed" curve for encoders.
- BEA overview baseline and best-team Pearson not retrieved.

## 3. LLM simulated students / synthetic respondents + IRT

### Takeaway
The best evidence for zero-label calibration is Acquaye et al. (NAEP MCQ math): role-play classrooms of ~300 simulated students from open models reach r about 0.7-0.8 with real percent-correct, vs ~0 for direct asking. But this is one dataset, correlation is with percent-correct (not IRT b), and other studies (Li et al.; Xiong et al.) show weaker or mixed results.

### Cited Findings
**Acquaye, Huang, Carpuat, Rudinger (UMD), "Take Out Your Calculators", arXiv 2601.09953 (preprint, v2)** [source](https://arxiv.org/html/2601.09953v2)
- Data: 631 NAEP math MCQs, grades 4/8/12; target = NAEP item percent-correct.
- Models (10, all open): Gemma-2 9B/27B, Gemma-3 4B/12B/27B, Llama-3.1-8B, Llama-3.3-70B, Qwen2.5 14B/32B, Qwen3-4B.
- Protocol: classroom of N=300 role-play students per item (25% Below Basic, 35% Basic, 25% Proficient, 15% Advanced), each prompt gives grade and NAEP level; identity conditions: none / student IDs / one name / diverse names stratified by race and gender; answers scored vs key; Rasch model fit by maximum likelihood.
- Pearson r with NAEP percent-correct, grades 4/8/12: Gemma-3-27B 0.70/0.72/0.75; Gemma-2-9B 0.69/0.61/0.74; Gemma-2-27B 0.69/0.68/0.78; Qwen3-4B 0.60/0.58/0.62; Qwen2.5-32B 0.60/0.62/0.51; Llama-3-8B 0.42/0.44/0.44; ensemble of all 10: 0.73/0.72/0.74; weighted top-3 ensemble: 0.75/0.76/0.82 (the headline numbers; the weights/selection were chosen on the same data, so possibly optimistic: my inference).
- IRT difficulty is evaluated via AUC for easy/hard classification (about 0.77-0.90 for Gemma models), not by correlating b directly.
- Helps: diverse names (best), larger classrooms (Gemma-2-9B grade 4: r 0.62 at n=50 to 0.69 at n=300, diminishing after 100), ensembling, and often weaker-at-math models. Does not help: raw scale (Qwen2.5-32B, Llama-3.3-70B no better than small models). Hurts: Algebra and Geometry correlate worse than Measurement. Distractor choice prediction only 31-47% match.
- Cost: about 4 to 48 GPU-hours per model depending on size. Limitations noted by authors: open models only, single U.S. source, possible NAEP training exposure, name-stereotype confound.
- Temperature and option log-probabilities: not reported in what I read (last ~9.6k characters of the paper unread).

**Scarlatos, Fernandez, Ormerod, Lottridge, Lan, "SMART", EMNLP 2025, arXiv 2507.05129** [abs](https://arxiv.org/abs/2507.05129), [html](https://arxiv.org/html/2507.05129)
- Open-ended items, not MCQ. Datasets: Smarter Balanced (private, 49 short-answer reading items, ~63K students) and CodeWorkout (public, 50 Java items, 10,834 first-attempt responses from 246 students).
- Method: fine-tune Llama-3.2 1B/3B simulators with SFT on real responses, then DPO aligning to a ground-truth IRT ability; ~1,000 simulated students; LLM scorer; refit IRT.
- Table 1 (Pearson / Spearman of predicted vs true difficulty): SMART 3B: SB 0.674 / 0.566, CW 0.393 / 0.423. SMART 1B: SB 0.649 / 0.486, CW 0.308 / 0.319. Zero-shot response generation 3B: SB 0.345 / 0.396, CW 0.149 / 0.164. SBERT kNN mean baseline: SB 0.596 / 0.522, CW 0.195 / 0.242. Plain SFT 3B is close (SB 0.607 / 0.583; CW 0.426 / 0.365). Test sets are tiny; authors caution about variance.
- Needs real response data to train the simulator, so it is not zero-label.

**Lu & Wang, "Generative Students", L@S 2024, arXiv 2405.11591** [abs](https://arxiv.org/abs/2405.11591): GPT-4 role-plays 45 students with knowledge-component profiles on 20 MCQs; per a search summary Pearson r=0.72 with real students (UNVERIFIED in primary text; abstract says only "high"). Tiny scale.

**Zelikman et al., EMNLP 2023, arXiv 2310.06837** [ACL Anthology](https://aclanthology.org/2023.emnlp-main.135): fine-tuned LLM simulates previous students' responses on unseen sentence-reading-efficiency items; generated test correlated r=0.93 with expert-written form across 234 students in grades 2-8 (test-level, not item-level difficulty). Requires fine-tuning on real responses.

**Li et al. 2025/2026 (arXiv 2512.18880, ACL 2026)**: proficiency-simulation prompts do not reliably fix human-AI misalignment; strong models cannot act weak. [source](https://arxiv.org/abs/2512.18880)

**Xiong et al. (arXiv 2610.38402)**: simulated-examinee signals (accuracy, keyed-answer probability, entropy, top-2 gap) add only small gains over judging. [source](https://arxiv.org/abs/2610.38402)

### Inferences
- Log-prob/entropy features are cheap (one forward pass per item) and Xiong et al. suggest they are weak alone; treat them as features in a hybrid model.
- For your 12 GPU-hour / $30 budget, Acquaye's recipe with 2-3 small open models (Gemma family) plus an ensemble is feasible: 4 GPU-hours was the low end per model. Sampling 100-300 role-play answers per item over 1,866 items is the main cost driver (about 190K-560K generations per model); a 100-student classroom captured most of the gain.
- Exam-bank specifics (French, physics/chemistry, calculation-heavy ENSA items) are outside every validated setting, so any gain must be checked on a held-out labelled sample.

### Gaps
- Not retrieved or not found: Liu et al. and Park et al. studies named in the brief; I could not confirm their titles or numbers. Liusie et al. (2023) and Hayakawa & Saggion (2024) were seen only as citations in a search snippet (human vs LLM CTT difficulty comparison). Not verified.
- A claim that LLM-respondent IRT calibration reaches >0.8 for GPT-3.5 appeared in a search summary without a traceable source. Do not cite.

## 4. Validity limits

### Takeaway
LLM difficulty diverges from human difficulty in systematic ways: it tracks "can the model solve it" rather than "what do students struggle with"; weak-student simulation is unreliable; distractors are mispredicted; multimodal and algebra/geometry items are worse.

### Cited Findings
- Models cannot simulate weak students even when prompted, and scale does not help. [Li et al.](https://arxiv.org/abs/2512.18880)
- Distractor choice match 31-47%, modestly above chance; Algebra/Geometry correlate worse than Measurement. [Acquaye et al.](https://arxiv.org/html/2601.09953v2)
- Systematic underestimation of difficulty and worse performance on multimodal items on ENEM; weak, inconsistent response to demographic cues. [Brant et al.](https://arxiv.org/abs/2602.06631)
- Weaker math models sometimes simulate struggling students better (counter-intuitive). [Acquaye et al.](https://arxiv.org/html/2601.09953v2)
- Training-data leakage: authors of Acquaye et al. argue NAEP exposure is unlikely to explain results but cannot exclude it. For past ENSA/ENSAM papers published online, leakage would inflate LLM accuracy, so simulated difficulty would skew easy.
- Direct feature-based prediction is weaker for early grades. [Razavi & Powers](https://arxiv.org/abs/2504.08804)
- Physics/chemistry and non-English evidence: I found no study of physics/chemistry simulated respondents; ENEM (Portuguese) and the medical items are the only non-math, non-English-adjacent results seen, and correlations there are moderate (rho ~0.45-0.5 for medical).

### Inferences
- Calculation-heavy items (where a small model fails by arithmetic, not by conceptual difficulty) will be rated harder than students find them; recall items the opposite.
- Because ENSA/ENSAM are speed-limited multiple-choice exams, guessing and time pressure are not modelled by LLM classrooms.

### Gaps
- No evidence located for French-language entrance-exam simulation or Moroccan exams specifically.

## 5. Public datasets with real item statistics and question text

### Takeaway
The best fit for validating a cold-start method are text-rich datasets with real responses: FoundationalASSIST (text, math, grades 6-8), Eedi (images mostly, MCQ math), NAEP released items (percent-correct published with item text). None is French or entrance-exam level.

### Cited Findings
- Eedi / NeurIPS 2020 Education Challenge: Sept 2018-May 2020 mathematics diagnostic MCQ (4 options, one correct), over 20 million answers; licence CC BY-NC-ND 4.0 per the project page; question content mostly delivered as images (my recollection, UNVERIFIED). [Eedi project page](https://eedi.com/projects/neurips-education-challenge), [arXiv 2007.12061](https://arxiv.org/abs/2007.12061), follow-up [arXiv 2104.04034](https://arxiv.org/pdf/2104.04034.pdf)
- FoundationalASSIST (ASSISTments): 1.7M interactions, 5,000 students, 3,395 math problems (Illustrative Mathematics, grades 6-8) with full natural-language problem text and the specific wrong answer chosen; CC-BY-NC-4.0, gated Hugging Face access (research/educational, non-commercial). [HF dataset README](https://huggingface.co/datasets/ASSISTments/FoundationalASSIST/blob/main/README.md), [ASSISTments brief](https://www.assistments.org/learning-briefs/foundationalassist)
- NAEP: item-level response files are restricted-use (licence application via NCES); NCES publishes IRT parameters for scaled math items, and the NAEP Questions Tool gives released items with percent-correct (the latter used by Acquaye et al.; I did not open the tool itself). [NAEP IRT scaling documentation](https://nces.ed.gov/nationsreportcard/tdw/analysis/scaling_irt_math.aspx), [IES NAEP data](https://ies.ed.gov/use-work/resource-library/data/data-file/2017-national-assessment-educational-progress-naep-reading-student-response-data-restricted-use-file)
- CodeWorkout (50 Java items, public) and Smarter Balanced (private) used in SMART. [SMART](https://arxiv.org/html/2507.05129)
- USMLE BEA 2024 set (667 items): obtained via the shared task; access conditions not verified. [BEA overview](https://aclanthology.org/2024.bea-1.39/)

### Inferences
- A practical validation plan: run the identical simulation pipeline on 300-600 NAEP grade-12 or FoundationalASSIST items, confirm r is in the 0.5-0.8 range, then trust it for your bank only as a prior.

### Gaps
- Not verified (no sources retrieved): XES3G5M (Chinese K-12 math, text) access and licence; the 2024 Kaggle Eedi misconceptions competition (it concerns misconception mapping, not item statistics; unverified); TIMSS/PISA released-item statistics; JEE, Gaokao, SAT data with item-level statistics; any French entrance-exam dataset. Report these as unknown rather than usable.

## 6. Hybrid approaches: cold start plus online calibration

### Takeaway
Primary evidence directly testing hybrid cold-start-to-online pipelines was not retrieved. The literature supports using simulated or text-based difficulty as an informative prior (SMART and Hoyl use IRT-aligned simulations; SMART's scaling experiment shows real data amplifies simulator quality).

### Cited Findings
- SMART: training on only 25% of the CodeWorkout responses (1,636 responses, 3,027 preference pairs) already gives a large gain over zero-shot. [SMART](https://arxiv.org/html/2507.05129)
- Razavi & Powers: LLM-extracted features plus tree models trained on a labelled pool beat direct rating (r up to 0.87). [source](https://arxiv.org/abs/2504.08804)
- Hoyl: LLM-extracted features + simulated response patterns trained on 250K real responses give r about 0.78 on unseen items. [source](https://arxiv.org/abs/2602.00034)

### Inferences (no direct citation; standard Bayesian/IRT practice, treat as design suggestion)
- Treat the cold-start estimate as the prior mean of b in a Bayesian Rasch/2PL model (e.g. N(prior, sigma^2) with sigma tied to the validated r) and update per item as answers arrive; with ~20-30 answers per item the data should dominate. Use the prior for the selection of the first questions in a CAT.
- Use first real answers to fit a small calibration layer (e.g. isotonic or linear map from simulated difficulty to logit b) on items with enough answers, and refit the combiner (simulated difficulty + direct LLM rating + log-prob features + text embeddings) as labels accumulate.
- Reserve an exploration budget so items with uncertain priors are shown early.

### Gaps
- No peer-reviewed test of this exact hybrid on an educational platform was found in this pass.

## Bottom line for the project decision
- Is LLM-simulated-student difficulty the best-supported approach? It is the best-supported zero-label approach on one benchmark (Acquaye et al.: r 0.7-0.8 with percent-correct vs ~0 for direct asking), but evidence is a single U.S. math MCQ dataset, a preprint, with the headline figure from a top-3 weighted ensemble selected on the same data. Counter-evidence (Li et al. 2026; Xiong et al. 2026; ENEM) shows moderate and model-dependent alignment, and no evidence exists for physics/chemistry or French.
- Cheap complements worth adding at no real cost: pairwise-comparison LLM judgments, answer-option log-prob/entropy features, an ensemble of 2-3 different small models, diverse persona names, ~100-300 students per item, and a validation set of ~100-200 items with expert-estimated or real p-values, to be replaced by the first real answers.
