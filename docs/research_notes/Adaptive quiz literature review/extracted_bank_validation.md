# Validating a question bank extracted from scanned exams by a vision-language model (as of December 2026)

Scope note: searches were run through a web-search tool; titles, authors, venues and numbers below come from search snippets or fetched abstract pages, not from reading full papers. Items marked "(snippet only)" were not opened. Preprints are marked [preprint]. Several 2026 arXiv items cited by secondary sources were not independently verified and are excluded or flagged.

## 1. Math/science document extraction with VLMs and OCR: benchmarks, error rates, how quality is measured

### Takeaway
Formula-heavy extraction is measured with text edit distance (CER-like), formula-level metrics (CDM, which renders LaTeX to images, instead of string match) and, increasingly, binary unit tests (olmOCR-Bench). No benchmark I found reports a number directly comparable to "0.6% CER on 90 reference questions"; that figure should be reported with its sample size, its text-vs-formula split and a confidence interval, and paired with a downstream metric (is the question still answerable?).

### Cited Findings
- Nougat (Blecher, Cucurull, Scialom, Stojnic; Meta AI) is a vision transformer for OCR of scientific documents into markup, preserving LaTeX math and tables; arXiv 2308.13418 [preprint], later at ICLR 2024. Works best on English; Chinese/Russian/Japanese not supported per project docs. Weights are CC-BY-NC. — [arXiv](https://arxiv.org/abs/2308.13418), [ICLR 2024](https://iclr.cc/virtual/2024/poster/18185), [PyPI](https://pypi.org/project/nougat-ocr/0.1.8)
- OmniDocBench (Ouyang et al., CVPR 2025, pp. 24838-24848; arXiv 2412.07626): 9 PDF document types, 19 layout categories, 15 attribute labels (v1 preprint listed 14); includes handwritten notes; compares pipeline tools and VLMs; end-to-end and attribute-level evaluation. — [CVPR open access](https://openaccess.thecvf.com/content/CVPR2025/html/Ouyang_OmniDocBench_Benchmarking_Diverse_PDF_Document_Parsing_with_Comprehensive_Annotations_CVPR_2025_paper.html), [arXiv](https://arxiv.org/abs/2412.07626)
- CDM (Wang et al., arXiv 2409.03643 [preprint]) evaluates formula recognition by rendering predicted and ground-truth LaTeX to images and treating characters as detected objects, to avoid penalising equivalent LaTeX written differently. OmniDocBench v1.5 uses CDM for formulas and a weighted overall score of text edit distance, formula CDM and table TEDS. — [CDM arXiv](https://arxiv.org/abs/2409.03643) (via [search result](https://arxiv.org/html/2409.03643v1))
- Reported formula CDM scores on OmniDocBench v1.5 formula blocks are in the low-to-mid 90s for recent parsers (Youtu-Parsing 92.30, PaddleOCR-VL 91.43, dots.ocr 83.22, as self-reported in arXiv 2601.20430 [preprint]); another preprint (arXiv 2603.27365) argues OmniDocBench's element-matching step can penalise valid predictions and deflate CDM. Scores differ by subset and setup, so they are not comparable with a project's own CER. — [Youtu-Parsing](https://arxiv.org/pdf/2601.20430), [Falcon Perception](https://arxiv.org/pdf/2603.27365)
- olmOCR-Bench (olmOCR paper, arXiv 2502.18443 [preprint]; ACL 2026 demo version listed): binary pass/fail unit tests (text presence/absence, reading order, tables, math formulas) instead of string matching or LLM judging; about 1,400 pages and about 7,000 tests; categories include arXiv Math and Old Scans Math. Page/test counts differ slightly between sources (1,402/7,010 vs 1,403). Dataset card notes URL-level decontamination but cannot rule out leakage into third-party training data. — [arXiv](https://arxiv.org/abs/2502.18443), [dataset zoo page](https://docs.voxel51.com/dataset_zoo/datasets_hf/olmocr_bench.html)
- A third-party 2026 paper reports olmOCR v0.1.75 at roughly 75 overall pass rate on olmOCR-Bench (not the authors' own figure). — [Youtu-Parsing](https://arxiv.org/pdf/2601.20430) (snippet only)

### Inferences
- A character error rate averages over easy plain French text and hard LaTeX; one aggregate (0.6%) hides formula-level failures that change meaning (a sign, an exponent). Report CER separately for prose and math, add a formula-level or unit-test-style metric, and give a binomial/bootstrap interval for n=90.
- The more decision-relevant measure is "question answerable and key still correct after extraction", which is what unit-test benchmarks approximate; none of the sources defines it for exam banks.
- Scanned old exams resemble olmOCR-Bench's "Old Scans Math" category; published pass rates there are lower than on born-digital math, but I have no verified per-category figures.

### Gaps
- Handwriting accuracy for math: only OmniDocBench's mention of handwritten notes was found; no verified error rates. im2latex and Mathpix-style evaluations were not retrieved (no verified source), so no figures are given.
- No verified CER numbers for French-language scanned exam papers or for exam-bank extraction specifically.

## 2. Verifying answer keys automatically: self-consistency, cross-model agreement, symbolic checks, label-error detection, known error rates

### Takeaway
Published audits find that even curated benchmarks contain several percent wrong or ambiguous items (about 6% ImageNet validation, 5% GSM8K, 6.49% MMLU, with one MMLU subject at 57%), usually found by combining model disagreement with human review. Agreement between model solves is a screening signal, not proof of correctness, and I found no source quantifying how correlated errors are within one model family.

### Cited Findings
- Confident learning flags label errors in test sets, then humans validate via crowdsourcing: Northcutt, Athalye, Mueller, "Pervasive Label Errors in Test Sets Destabilize Machine Learning Benchmarks", NeurIPS 2021 Datasets and Benchmarks (arXiv 2103.14749). 10 datasets; 2,916 errors (6%) in ImageNet validation; estimated 10% in QuickDraw. Of flagged candidates, 54% (v3/NeurIPS abstract) or 51% (v4+) were truly mislabeled, i.e. the detector's precision was only about half. Rankings of models were unaffected by correction, but absolute scores and rankings of higher-capacity models can flip with small increases in noise prevalence. — [arXiv](https://arxiv.org/abs/2103.14749), [NeurIPS page](https://nips.cc/virtual/2021/22763)
- (The confident learning method itself is Northcutt, Jiang, Chuang, JAIR 2021; I did not retrieve or verify its page in this session.)
- MMLU-Redux: Gema et al., "Are We Done with MMLU?", NAACL 2025 (arXiv 2406.04127). 5,700 questions across 57 subjects re-annotated by experts (v1 preprint: 3,000 questions, 30 subjects); estimate 6.49% of MMLU questions contain errors; Virology 57% with errors (33% wrong ground truth, 4% multiple correct answers, 14% unclear). Re-scoring on the corrected subset changed model rankings. — [arXiv v3](https://arxiv.org/abs/2406.04127v3), [HTML](https://arxiv.org/html/2406.04127v3)
- Platinum benchmarks: Vendrow, Vendrow, Beery, Madry, "Do Large Language Model Benchmarks Test Reliability?" arXiv 2502.03461 [preprint]. Reports many benchmarks "riddled with errors (e.g., 5% of GSM8K)"; for most benchmarks studied, more than half of model failures attributable to label noise. GSM8K-Platinum: 1,319 original test items, 110 rejected, 10 relabeled, 1,209 kept (dataset card). — [arXiv](https://arxiv.org/abs/2502.03461), [dataset card](https://huggingface.co/datasets/madrylab/gsm8k-platinum/blob/main/README.md)
- "Fantastic Bugs and Where to Find Them in AI Benchmarks" (Truong et al., arXiv 2511.16842 [preprint], Nov 2025): flags invalid benchmark questions from response-pattern statistics (item-level statistics outside expected ranges under a unidimensional model), then expert review; precision of flags "up to 84%" across nine benchmarks; adds an LLM-judge first pass to cut review effort. Closest published analogue to using IRT-style misfit for key checking. — [arXiv](https://arxiv.org/abs/2511.16842)
- Self-consistency (Wang et al., ICLR 2023, arXiv 2203.11171): sample several reasoning paths and take the majority answer; PaLM-540B on GSM8K 56.5% to 74.4%. It is a method for improving accuracy; the agreement rate also serves as a confidence proxy. — [arXiv](https://arxiv.org/abs/2203.11171v4)
- Semantic entropy (Farquhar, Kossen, Kuhn, Gal, Nature 630, 625-630, 2024): cluster sampled answers by meaning (bidirectional entailment) before computing entropy to detect confabulations. — [Nature/PMC](https://pmc.ncbi.nlm.nih.gov/articles/PMC11186750)
- LLM judges favour their own outputs and the effect tracks self-recognition: Panickssery, Bowman, Feng, "LLM Evaluators Recognize and Favor Their Own Generations", NeurIPS 2024 (arXiv 2404.13076). A 2025 study finds harmful self-preference persists when the evaluator itself errs as generator (arXiv 2504.03846 [preprint]); a 2026 preprint argues much measured self-preference is inflated by evaluator uncertainty (arXiv 2601.22548 [preprint]). — [NeurIPS](https://nips.cc/virtual/2024/oral/97998), [2504.03846](https://arxiv.org/abs/2504.03846v3), [2601.22548](https://arxiv.org/pdf/2601.22548v3)
- Judge/verifier error direction varies. One 2025 manual audit of 100 math grades reported Gemma-2-27b with 15% false positives and 0% false negatives and GPT-4o with 0% false positives and 10% false negatives (errors mostly about units); a 2026 preprint reports false positives at about 60-65% of errors for top small-model judges; another reports removing the question from the judge prompt lowers false-positive rates on GSM8K/MATH/AIME ("One Token to Fool LLM-as-a-Judge", arXiv 2507.08794 [preprint]). These come from secondary search summaries and different datasets; not directly comparable. — [2507.08794](https://arxiv.org/pdf/2507.08794), [SLMJury](https://arxiv.org/pdf/2606.07810) (snippet only), [From Calculation to Adjudication](https://arxiv.org/html/2409.04168v2) (snippet only)
- Rule-based/symbolic equivalence checkers produce false negatives (e.g. "3" vs "3.0") per a secondary write-up; an LLM fallback only where rule-based comparison fails reached 98.59% equivalence accuracy on MATH in one 2026 preprint's own table. — [DEV write-up](https://dev.to/gentic_news/llm-as-a-judge-framework-fixes-math-evaluation-failures-1oco) (secondary, weak source), [arXiv 2604.22597](https://arxiv.org/abs/2604.22597) (snippet only)

### Inferences
- For the project: of 1,866 questions, 89.5% / 5.1% / 5.4% corresponds to about 1,670 / 95 / 101 questions (computed). Agreement means the CAS and a blind LLM re-solve are consistent with the stored answer; it does not establish the key is right, because a shared systematic error (misread figure, ambiguous statement, same model-family blind spot) produces agreement. The literature supports using disagreement as a triage signal (Northcutt: detector precision about 50%; Fantastic Bugs: up to 84%), not as a measured accuracy.
- Self-preference results suggest the blind re-solver should come from a different family than the extractor/keyer where possible; I found no study that measures residual error under same-family agreement, so this is a risk to disclose, not a quantified one.
- Roughly 5-6% disagreement is in the same range as published benchmark error rates (5-6.5%), but those are post-hoc audits; the project's disagreement rate is a detection rate with unknown precision. Expect only a fraction of the 95 disagreements to be genuine key errors (Northcutt: about half of flagged items) and some errors to sit in the 89.5% agreement bucket.

### Gaps
- No verified measurement of residual error among agreeing items, or of correlated errors within a model family.
- Hendrycks MATH annotation-error audits: search returned nothing; not reported.
- Confident-learning JAIR paper and CleanLab details not fetched.
- No verified source for symbolic CAS check false-negative/false-positive rates on French exam-style answers.

## 3. Human-in-the-loop validation: prioritisation, how much review is enough, inter-annotator agreement

### Takeaway
Uncertainty/disagreement-first review is standard active-learning practice, but prioritised review cannot estimate the whole bank's error rate; that requires a random (stratified) audit sample with a binomial confidence interval. Reviewers shown the model's answer tend to over-accept it, so keep a random baseline sample and measure reviewer agreement.

### Cited Findings
- Uncertainty sampling: pool-based query selection of instances the model is least sure about; standard reference Settles, "Active Learning Literature Survey", Univ. Wisconsin-Madison CS TR 1648, 2009 (original idea attributed to Lewis and Gale, 1994 by a citing paper). — [Settles TR](https://research.cs.wisc.edu/techreports/2009/TR1648.pdf)
- Binomial intervals: Brown, Cai, DasGupta, "Interval Estimation for a Binomial Proportion", Statistical Science 16(2), 2001, recommend Wilson or Jeffreys for small n and Agresti-Coull for larger n; Clopper-Pearson is conservative (guaranteed at least nominal coverage, wider). — [DOI](https://www.doi.org/10.1214/SS/1009213286), [Project Euclid](https://projecteuclid.org/euclid.ss/1009213286)
- Cohen's kappa measures inter-rater reliability for categorical items; the Landis and Koch (1977, Biometrics 33(1):159-174) bands (0.61-0.80 substantial, 0.81-1 almost perfect) are widely quoted but based on opinion, and kappa depends on prevalence, so rare-category agreement can look low or high. — [PubMed](https://pubmed.ncbi.nlm.nih.gov/843571/), [York kappa notes](https://www-users.york.ac.uk/~mb55/intro/kappa4.htm)
- Pre-labels bias reviewers: in a randomized experiment with 2,784 participants requiring a correction for flagged AI errors reduced engagement and increased acceptance of wrong suggestions ("Bias in the Loop", arXiv 2509.08514 [preprint]); in a pre-registered study with 410 annotators LLM suggestions did not speed annotation and pre-labelled data raised measured model performance when used as ground truth ("Just Put a Human in the Loop?", ACL Findings 2025); domain experts usually caught wrong pre-filled labels but engaged less (arXiv 2103.04725). — [2509.08514](https://arxiv.org/pdf/2509.08514), [ACL Findings 2025](https://preview.aclanthology.org/eacl-dois/2025.findings-acl.1323), [2103.04725](https://arxiv.org/pdf/2103.04725)

### Inferences
- Worked example (my computation, standard formulas, not from a source): if a random audit of n questions finds 0 errors, the 95% upper bound is about 3.7/n (n=100: about 3.6-3.7%; n=300: about 1.2-1.3%). If 5 of 100 are wrong, Wilson 95% interval is about 2.2% to 11.2%. To claim "under 2% residual error" you need roughly 185+ clean random samples; plan sample size from the claim wanted.
- Two strata should be audited separately: the 95 disagreements (full review) and the 1,670 agreements (random sample, plus a few hundred if a tight bound is wanted); a pooled estimate must weight by stratum size. Include the 101 undecided in the full review or sample them separately.
- Professor's "human validation of every decision" is feasible only if "decision" means each flagged item plus a sampled audit; review of all 1,866 is about 1.9k items, which may be feasible but should be a stated policy rather than implied. Double-annotate a subset (e.g. 100-150) and report kappa with an interval to show reviewer reliability; read kappa alongside raw percent agreement given prevalence effects.
- Show reviewers the question and scan first and the stored answer only after their own solve, or randomly withhold it, to limit automation bias; make "reject" a one-click action (Bias in the Loop suggests costly correction raises acceptance of wrong suggestions).

### Gaps
- Acceptance-sampling literature (ISO 2859 / lot acceptance) not retrieved; only the statistical-interval references above are verified.
- No verified inter-annotator kappa expectations for math answer-key review; the general Landis-Koch bands are the only cited reference, and McHugh (2012) thresholds could not be verified.

## 4. Feedback loops: fine-tuning or re-prompting from human corrections; flywheel risks

### Takeaway
I found good evidence on reviewer bias but no verified study showing measured gains from small correction sets for VLM extraction or classification. Treat the "retraining dataset" as an error registry that first drives re-prompting, validator rules and regression tests, with fine-tuning claims made only after a held-out before/after comparison.

### Cited Findings
- LIMA (Zhou et al., NeurIPS 2023, arXiv 2305.11206): fine-tuning a 65B LLaMA on 1,000 carefully curated examples gave strong results in a human preference study, beating a 52,000-example Alpaca reproduction; authors note building such examples is effortful and hard to scale. This concerns instruction-following style, not OCR or key-correction. — [arXiv](https://arxiv.org/abs/2305.11206), [NeurIPS](https://neurips.cc/virtual/2023/poster/72022)
- A follow-up (Databricks/Princeton, arXiv 2311.13133 [preprint]) found scant evidence that small high-quality instruction sets improve traditional NLP benchmark performance. — [arXiv 2311.13133](https://arxiv.org/pdf/2311.13133v1) (snippet only)
- Reviewer-bias risks for feedback loops are cited in section 3 (pre-labels inflate apparent model quality when used as ground truth). — [ACL Findings 2025](https://preview.aclanthology.org/eacl-dois/2025.findings-acl.1323)

### Inferences
- Confirmation/label-drift risk: if reviewers confirm the model's key and those confirmations are fed back, the registry mixes true corrections with rubber-stamped errors; record reviewer, whether the model answer was visible, and time-to-decision per entry, and train only on independently solved or professor-confirmed items.
- Evaluate every fine-tune on a frozen, never-trained-on test set (the 90-question reference set can serve if kept out of training), and report before/after CER and key accuracy with intervals; a few hundred corrections will give wide intervals.
- Reprompting, adding validator rules and regression tests from registry entries is cheaper and measurable sooner than fine-tuning; this is an engineering inference, not a cited result.

### Gaps
- No verified results on data-flywheel gains for document-extraction VLMs or for small LoRA fine-tuning on a few hundred OCR corrections (search returned nothing on this).
- No verified study of confirmation bias specifically in math answer-key review.

## 5. Confidence scores and calibration for LLM/VLM outputs

### Takeaway
No single confidence source is reliable alone: logprobs, verbalised confidence and sampling agreement each have documented strengths and failures. Agreement-based confidence from sampled answers generally helps, and any score must be checked with a calibration measure (ECE, reliability diagram, AUROC for error detection) on human-labelled data before being shown as a "confidence".

### Cited Findings
- Guo, Pleiss, Sun, Weinberger, "On Calibration of Modern Neural Networks", ICML 2017 (PMLR 70:1321-1330; arXiv 1706.04599): modern networks are poorly calibrated; ECE bins predictions by confidence and averages the accuracy-confidence gap weighted by bin size; temperature scaling is an effective post-hoc fix on most datasets. — [PMLR](https://proceedings.mlr.press/v70/guo17a.html), [arXiv](https://arxiv.org/abs/1706.04599v1)
- Kadavath et al. (Anthropic), "Language Models (Mostly) Know What They Know", arXiv 2207.05221 [preprint]: large models are well calibrated on multiple-choice when formatted properly; P(True) self-evaluation improves with multiple samples; calibration degrades out of distribution and with "none of the above" options. — [arXiv](https://arxiv.org/abs/2207.05221)
- Tian et al., "Just Ask for Calibration", EMNLP 2023 (pp. 5433-5442; arXiv 2305.14975): for RLHF models (ChatGPT, GPT-4, Claude) verbalised confidences are often better calibrated than token probabilities, often cutting ECE by a relative 50% on TriviaQA, SciQ and TruthfulQA. — [ACL Anthology](https://aclanthology.org/2023.emnlp-main.330), [arXiv](https://arxiv.org/pdf/2305.14975)
- Xiong et al., "Can LLMs Express Their Uncertainty?", ICLR 2024 (arXiv 2306.13063): verbalised confidence tends to be overconfident; consistency across multiple responses and better aggregation reduce overconfidence; white-box methods still better but the gap is small (AUROC 0.522-0.605 per v2 abstract). — [arXiv](https://arxiv.org/abs/2306.13063), [ICLR](https://iclr.cc/virtual/2024/poster/18135)
- Semantic entropy (Nature 2024) gives a sampling-based uncertainty signal for confabulation. — [Nature/PMC](https://pmc.ncbi.nlm.nih.gov/articles/PMC11186750)

### Inferences
- Tian and Xiong results conflict in emphasis (verbalised better than logprobs vs verbalised overconfident); both were on QA tasks, not document extraction, so neither transfers directly. Calibrate on the project's own labelled set.
- A defensible per-question score: combine validator pass/fail, CAS result, blind-solve agreement (ideally several samples), and extraction-level signals; map to a probability via a simple calibrator (e.g. logistic regression or isotonic) fitted on human-reviewed items, and report ECE/Brier and AUROC with intervals. Until humans have reviewed items, the score is an uncalibrated risk ranking and should be labelled that way.
- ECE depends on binning and sample size; with few hundred reviewed items use few bins and show the reliability diagram.

### Gaps
- No verified calibration results for VLM OCR of formulas (token-level or line-level confidences) were found.
- Whether logprob/ECE tooling is available for the specific model used in the project was not assessable.

## 6. Educational question banks: LLM-built or checked banks, error rates, consequences of wrong keys

### Takeaway
Field studies report LLM-generated items performing comparably to expert items, but I found no verified measurement of how often wrong keys survive in LLM-extracted banks, nor a paper quantifying key-error effects on IRT calibration. IRT misfit is a plausible flag but cannot confirm a wrong key.

### Cited Findings
- A large-scale field study of AI-generated exams (arXiv 2508.08314 [preprint]) reports AI-generated questions performing on par with expert-written ones in difficulty and discrimination; a student-centered study of LLM-generated Q&A tests exists (arXiv 2505.06591 [preprint]); a course study using GPT-4o with three expert checks per item reported strong discrimination under IRT. — [2508.08314](https://arxiv.org/html/2508.08314v1), [2505.06591](https://arxiv.org/pdf/2505.06591) (snippet only; the third study's exact reference was not captured)
- Classic guidance suggests roughly 500 examinees for stable 2PL calibration, though smaller samples may suffice under favourable conditions, per the course study's discussion (secondary). — [aimecon 2026 paper](https://aclanthology.org/2026.aimecon-wip.58.pdf) (snippet only)
- Benchmark-validity work treats incorrect answer keys as a main flaw type and uses an LLM judge to triage before humans (Fantastic Bugs, section 2). — [arXiv 2511.16842](https://arxiv.org/abs/2511.16842)

### Inferences
- A wrong key makes high-ability students look like they miss the item, lowering estimated discrimination (possibly negative) and distorting difficulty; this is standard psychometric reasoning, not shown with a verified source here, and for learners it means being told a correct answer is wrong. Flag items with negative or very low discrimination in pilot data for key review.
- For adaptive quizzing, a bank with an unmeasured 1-5% key error rate is more harmful when the algorithm selects informative (often hard, odd) items, since those over-represent bad keys; this is a hypothesis to test, not a literature finding.

### Gaps
- No verified paper quantifying the effect of mis-keyed items on IRT parameter recovery or adaptive-test ability estimates.
- No verified error-rate measurements for banks extracted from scanned exams by VLMs, nor specifically for Moroccan or French-language exams.
- The 2026 education items were seen only as snippets and should be re-opened before being cited in a report.

## 7. Reporting quality when humans have reviewed a sample (or none)

### Takeaway
State what was measured, on what, by whom, with intervals; separate "automated checks agree" from "human-verified correct"; do not present the 89.5% agreement as accuracy. No source in this session prescribes a reporting template, so the structure below is inference grounded in the cited statistics.

### Cited Findings
- Published audits report error estimates with their sampling design (MMLU-Redux: stratified sampling, 6.49% estimate across the full set) and detector precision on flagged items (Northcutt: about half of flagged candidates truly wrong; Fantastic Bugs: up to 84%). — [MMLU-Redux](https://arxiv.org/abs/2406.04127v3), [Northcutt](https://arxiv.org/abs/2103.14749), [Fantastic Bugs](https://arxiv.org/abs/2511.16842)
- Wilson or Jeffreys intervals are recommended for small samples; Clopper-Pearson if a coverage guarantee is wanted. — [Brown et al. 2001](https://www.doi.org/10.1214/SS/1009213286)

### Inferences
- Suggested wording while no human has reviewed: "Of 1,866 questions, 1,670 (89.5%) were consistent with both a symbolic check and an independent LLM re-solve; 95 (5.1%) disagreed and 101 (5.4%) were undecided. No item has yet been human-verified, so these figures are agreement rates, not accuracy. Extraction CER was 0.6% on a 90-question reference set (95% interval to be stated)."
- After partial review report: stratum, number reviewed, selection rule (flagged vs random), errors found, Wilson 95% interval, reviewer count, kappa on the double-checked subset, whether reviewers saw the stored answer, and which items entered the retraining registry. Only the random sample supports a statement about the whole bank.
- Calibration claims: report only after fitting on human-labelled items; otherwise call the score an uncalibrated risk rank.
- Disclose limits: same-family agreement risk, 90-question reference set size, no external benchmark comparison, and that confidence scores are unvalidated until reviewed.

### Gaps
- No verified reporting standard (e.g. dataset documentation frameworks such as Datasheets for Datasets) was retrieved in this session; not cited.
