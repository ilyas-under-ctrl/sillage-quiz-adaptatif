# Automated feedback on wrong answers, misconception diagnosis, and leak-free LLM tutors (state as of Dec 2026)

Method note: roughly 23 tool calls. Most findings come from search-result summaries plus a few page fetches (marked "fetched" when I read the page itself). Numbers from search snippets only are flagged "(snippet)". Preprints are marked [preprint]. Items I could not open in full text are listed under Gaps. Learning-effect findings are kept separate from proxy-metric findings throughout.

## 1. Distractor analysis and misconception taxonomies (Eedi, distractor generation, label validation)

### Takeaway
Eedi's two Kaggle competitions and the UMass/Eedi papers (Feng, Scarlatos, McNichols, Lan) are the main public resources. LLMs generate mathematically valid distractors but are poor at predicting which misconceptions real students actually hold. Misconception labels in the public data are hand-applied and show known inconsistency, so they are a noisy gold standard.

### Cited Findings
- Kaggle "Eedi - Mining Misconceptions in Mathematics" (2024): predict the link between incorrect options (distractors) and a list of 2,587 misconceptions, scored by MAP@25; over 1,850 teams (snippet). — [Eedi blog](https://www.eedi.com/news/from-wrong-answers-to-real-insights-how-we-used-a-kaggle-challenge-to-map-student-misconceptions); [5th-place solution repo](https://github.com/ebinan92/Eedi-5th-solution)
- One silver-medal write-up reports public/private MAP of 0.54/0.50 (a single team's number, not the winning score). — [search result, silver medal repo listing](https://awesome.ecosyste.ms/projects/github.com%2Fdaoyuanli2816%2Fkaggle-eedi-mining-misconceptions-in-mathematics-silver-medal)
- Follow-up Kaggle "MAP - Charting Student Math Misunderstandings": over 52,000 student free-text explanations on 15 middle-school questions; target = is the answer correct and is the explanation correct / a target misunderstanding / neither; scored MAP@3. One analysis reports class shares of about 60% true-correct, 38% false-misconception, 1.6% true-misconception (snippet). Labels were applied by hand and some show inconsistency (same explanation labelled both Correct and Misconception). — [search results: AIMEcon 2026 main.33 (not readable, PDF binary)](https://aclanthology.org/2026.aimecon-main.33.pdf); [Eedi article](https://www.eedi.com/news/from-wrong-answers-to-real-insights-how-we-used-a-kaggle-challenge-to-map-student-misconceptions)
- Feng, Lee, McNichols, Scarlatos, Smith, Woodhead, Ornelas, Lan, "Exploring Automated Distractor Generation for Math Multiple-choice Questions via Large Language Models", Findings of NAACL 2024, pp. 3067-3082. Finding: LLMs can produce mathematically valid distractors but are less adept at anticipating common errors/misconceptions of real students; in-context example selection was the best approach. — [ACL Anthology](https://aclanthology.org/2024.findings-naacl.193); [arXiv 2404.02124](https://arxiv.org/abs/2404.02124)
- Fernandez, Scarlatos, Feng, Woodhead, Lan, "DiVERT: Distractor Generation with Variational Errors Represented as Text", EMNLP 2024 main. Learns an interpretable error representation per distractor; with a 7B open base model it beats GPT-4o-based approaches on distractor generation; error labels judged by math educators comparable to human-authored ones; dataset 1,434 real math MCQs. — [ACL Anthology](https://aclanthology.org/2024.emnlp-main.512); [arXiv 2406.19356](https://arxiv.org/abs/2406.19356)
- Parikh and Scarlatos, "Consistent Distractor Generation in Math MCQs" [preprint, arXiv 2505.01903]: fine-tuned LLMs and DiVERT sometimes fail to produce a distractor consistent with the given error explanation; reports 51.6% (distractor) and 57.2% (error) accuracy under LLM-as-judge (snippet). This matters for your pipeline: a written "likely error" is not guaranteed to match the option it was written for. — [arXiv](https://arxiv.org/html/2505.01903v2)
- Eedi's own Kaggle write-up and the Eedi substack discuss mapping misconceptions at scale. — [Eedi blog](https://eedi.com/blog/from-wrong-answers-to-real-insights-how-we-used-a-kaggle-challenge-to-map-student-misconceptions)

### Inferences
- Your design (LLM writes error per wrong option, then a gold set with three annotators) matches the best available validation practice in this literature; most Eedi-era work validates by expert preference or by retrieval against a human list, not by student selection data. Student selection frequency (Feng et al. focus on this) is the only behavioural check on whether an error is realistic.
- Because plausible-looking but wrong "likely error" text is a documented failure, label each option's error against real student response data when you have any.

### Gaps
- McNichols et al. (distractor/misconception work): I did not verify a specific McNichols paper title or numbers; not cited.
- Reported inter-annotator agreement for misconception labels (Eedi data): not found; the AIMEcon 2026 PDF could not be parsed.
- The Eedi 2024 winning solutions' final scores and methods were not verified (only a silver-level write-up number).

## 2. LLM tutors and answer leakage: measured rates, measurement, mitigation

### Takeaway
Leakage is a recognised failure of LLM tutors. Measurement is usually an LLM judge, sometimes preceded by a rule-based filter (digit match of the final answer), and measured rates depend heavily on whether the student is adversarial. Mitigation evidence: pedagogical prompting (Bastani GPT Tutor), RL alignment with a leak penalty, expert decision scaffolding (Bridge), and judge/multi-agent verification. I found no published leak-rate numbers for MCQ distractor feedback specifically.

### Cited Findings
- Macina et al., "MathDial", Findings of EMNLP 2023, pp. 5602-5621: dataset of about 3k teacher-LLM-student tutoring dialogues on multi-step math; authors argue LLMs like GPT-3 tend to fail as tutors by giving wrong feedback or revealing answers too early. — [ACL Anthology](https://aclanthology.org/2023.findings-emnlp.372); [arXiv 2305.14536](https://arxiv.org/abs/2305.14536v2)
- Wang, Zhang, Robinson, Loeb, Demszky, "Bridging the Novice-Expert Gap via Models of Decision-Making: A Case Study on Remediating Math Mistakes" (Bridge), NAACL 2024, pp. 2174-2199. 700 real tutoring conversations annotated with expert decisions (error, strategy, intention). GPT-4 with expert decisions preferred by +76% (v3) over without; random decisions hurt; the no/random-decision settings "sometimes give away the answer". Figures differ across arXiv versions, so cite one version. — [ACL Anthology](https://aclanthology.org/2024.naacl-long.120); [arXiv 2310.10648](https://arxiv.org/abs/2310.10648v3)
- Dinucu-Jianu, Macina, Daheim, Hakimi, Gurevych, Sachan, "From Problem-Solving to Teaching Problem-Solving: Aligning LLMs with Pedagogy using Reinforcement Learning", EMNLP 2025 main (oral). Online RL with simulated student-tutor dialogues, 7B tutor, a reward weight trading off student solve-rate against solution leakage (Pareto frontier); reasoning ability preserved; no human annotation (fetched; no leak-rate numbers on the abstract page). — [arXiv 2505.15607](https://arxiv.org/abs/2505.15607); [ACL Anthology](https://aclanthology.org/2025.emnlp-main.15)
- Zhao, Knežević, Käser, "Evaluating Answer Leakage Robustness of LLM Tutors against Adversarial Student Attacks" [arXiv 2604.18660, April 2026; listed as accepted at ACL 2026]. Fine-tuned adversarial student agent; tutor-side defenses (explicit reasoning before reply, multi-agent refinement) reduce leakage (fetched). Per search summary (snippet, verify before citing): rule-based digit-match filter then LLM judge; judge-human agreement 0.88 (student judge) and 0.81 (tutor judge) on 30 examples each; a Qwen-7B tutor's leak rate rose from 14% to 82% against the adversarial student; GPT-5 showed "implicit leakage" (hints so detailed they give the solution). — [arXiv](https://arxiv.org/abs/2604.18660); [HTML](https://arxiv.org/html/2604.18660v1)
- LearnLM team (Google), "LearnLM: Improving Gemini for Learning" [arXiv 2412.16429, v3 Aug 2025]: pedagogical instruction following, trained into Gemini; evaluation is expert preference in role-played scenarios (preferred over GPT-4o by 31%, Claude 3.5 Sonnet 11%, Gemini 1.5 Pro 13%, average preference strength); it is a preference proxy, not a learning outcome. — [arXiv](https://arxiv.org/abs/2412.16429v3)
- Tutor CoPilot (Wang, Ribeiro, Robinson, Loeb, Demszky) [preprint, arXiv 2410.03017]: RCT in live human tutoring where the LLM advises human tutors; students of tutors with the tool were 4 percentage points more likely to master topics (p<0.01), +9 pp for lower-rated tutors; about $20 per tutor per year. Sample size differs between versions (900 tutors/1,800 students in arXiv vs 700+/1,000 in a later summary). Measured learning outcome, but about an LLM assisting a human, not leak-free student-facing feedback. — [arXiv](https://arxiv.org/abs/2410.03017)
- An earlier reported ~66% leak rate for ChatGPT-based tutoring was attributed to two different author sets in search sources; I could not confirm it. — unconfirmed, do not cite without checking.

### Inferences
- Your 42-44% first-pass leak rate is of the same order as prompt-only tutor behaviour reported in this literature (MathDial/Bridge describe answer giveaway as a common failure), but not directly comparable: those are multi-turn tutor dialogues, yours is single-shot per distractor, and "leak" definitions differ.
- Practical combination supported by this literature: deterministic filter (does the text contain the correct option's value/expression) plus LLM or small-classifier judge for implicit leakage, which the Zhao et al. paper identifies as the hard case.
- Kappa 0.58 is moderate. Implicit leakage is genuinely ambiguous, so a ceiling near that level on borderline cases is plausible rather than a sign of a bad judge.

### Gaps
- No published leak rate for single-turn, per-distractor MCQ feedback.
- CLASS framework and Khanmigo-style studies: I did not verify any specific paper; not cited.
- Full-text numbers for Dinucu-Jianu et al. (leak rates, solve-rate gains) not retrieved.

## 3. Evaluating feedback quality: rubrics, judges, benchmarks, agreement

### Takeaway
The BEA 2025 shared task is the main benchmark for tutor-response quality with multi-annotator labels: human agreement is moderate-good (Fleiss kappa about 0.64-0.65) and the best automatic systems score F1 0.58-0.72 depending on dimension, so LLM-judging of pedagogical quality remains imperfect.

### Cited Findings
- Kochmar et al., "Findings of the BEA 2025 Shared Task on Pedagogical Ability Assessment of AI-powered Tutors", BEA 2025, pp. 1011-1033. Tracks: mistake identification, mistake location, providing guidance, actionability, tutor identification; data from MathDial and Bridge; dev 300 dialogues/2,476 responses, test 191 dialogues/1,547 responses; over 50 teams. Best test exact F1 (3-class): mistake identification 0.7181, mistake location 0.5983, providing guidance 0.5833, actionability 0.7085, tutor identification 0.9698. Inter-annotator Fleiss kappa 0.65 (dev, four annotators on doubly annotated items) and 0.64 (83 responses, six annotators). Answer revealing is not a separate track; it is covered only indirectly under providing guidance (fetched, first 100k characters). — [ACL Anthology](https://aclanthology.org/2025.bea-1.77); [arXiv 2507.10579](https://arxiv.org/html/2507.10579v1)
- Top systems used zero-shot prompting, data augmentation, fine-tuning (DeBERTa-v3, Qwen-2.5, GPT-4o-mini among models) (snippet). — [arXiv 2507.10579](https://arxiv.org/abs/2507.10579)
- Zhao et al. judge-human agreement 0.88/0.81 for leakage on tiny samples (see section 2, snippet).
- A 2026 paper on knowledge distillation for AI tutor evaluation (FATE: Llama 3.1 8B evaluator trained on 1,450 conversations, distilled from a strong LLM) [preprint, arXiv 2607.10647] was seen only in a snippet; not verified. — [arXiv](https://arxiv.org/pdf/2607.10647)

### Inferences
- Your gold set (three annotators) and the kappa between judge and gold align with accepted practice; reporting judge-vs-human kappa next to human-vs-human kappa (about 0.64 in BEA) gives the right ceiling.
- BEA gives a ready benchmark format for evaluating a small leak/guidance classifier, but it is dialogue-based and English; transfer to French MCQ feedback is untested.

### Gaps
- Rubric papers for distractor-specific feedback (as opposed to tutor dialogue turns): none found.
- Human vs LLM judge agreement on feedback quality in French or Moroccan-context STEM: nothing found.

## 4. Evidence on learning effects (measured outcomes, separated from proxies)

### Takeaway
Measured learning evidence supports elaborated (explanatory) feedback over bare correctness, supports hints with guardrails over unrestricted answers, and warns of harm when AI gives answers freely. Effects of LLM-written hints and explanations specifically are positive but come from small or short studies and depend on content accuracy.

### Cited Findings
- Van der Kleij, Feskens, Eggen (2015), Review of Educational Research 85(4), 475-511, meta-analysis of feedback in computer-based learning: mean effect sizes 0.49 for elaborated feedback, 0.32 for correct-answer feedback, 0.05 for knowledge of results; advantage clearer for higher-order outcomes; larger in mathematics (snippet of abstract). — [ACER record](https://people.acer.org/en/publications/effects-of-feedback-in-a-computer-based-learning-environment-on-s/); DOI 10.3102/0034654314564881
- Shute (2008), "Focus on Formative Feedback", Review of Educational Research 78(1), 153-189: guidelines say elaborated feedback (what, how, why), in chunks small enough not to overwhelm, tends to beat verification-only (from secondary summaries; wording not checked in the original tables). — [PDF](https://myweb.fsu.edu/vshute/pdf/shute%202008_b.pdf)
- Hattie and Timperley (2007), "The Power of Feedback", Review of Educational Research: average effect size 0.79; four levels (task, process, self-regulation, self), with praise-level feedback least effective. A later re-analysis (Wisniewski, Zierer, Hattie, 2020, in Frontiers in Psychology, cited as a snippet) found d = 0.48 with high heterogeneity, so 0.79 is likely an overestimate. — [original PDF](https://www.uky.edu/~gmswan3/575/Hattie_Timperly_2007.pdf); [Frontiers re-analysis](https://www.frontiersin.org/articles/10.3389/fpsyg.2019.03087/full)
- Help abuse: Aleven, Koedinger and colleagues found students often skip through hint levels (one report: 68% of earlier hint levels viewed for under 1 s), and Baker, Corbett, Koedinger report gaming/misuse correlates with lower learning; Cognitive Tutors respond by delaying bottom-out hints and with a Help Tutor. Mostly correlational. (snippet, papers not opened). — [Baker, Corbett, Koedinger 2004](https://www.cs.cmu.edu/~rsbaker/BCK2004MLFinal.pdf); [Koedinger and Aleven 2007](https://pslcdatashop.web.cmu.edu/KDDCup/FAQ/Koedinger-Aleven-EPR-07.pdf)
- Bastani et al., "Generative AI without guardrails can harm learning: Evidence from high school mathematics", PNAS 122(26), 2025, DOI 10.1073/pnas.2422633122: about 1,000 Turkish high school students, field experiment. Practice with unrestricted GPT-4 ("GPT Base") raised practice scores by 48%, but later unassisted exam scores were 17% lower than control; the guardrailed "GPT Tutor" raised practice scores by 127% and left exam scores about equal to control (guardrails largely mitigated the harm). Measured outcome. — [IDEAS/RePEc record](https://ideas.repec.org/a/nas/journl/v122y2025pe2422633122.html); [Wharton summary](https://knowledge.wharton.upenn.edu/article/without-guardrails-generative-ai-can-harm-education/)
- Pardos and Bhandari, "ChatGPT-generated help produces learning gains equivalent to human tutor-authored help on mathematics skills", PLOS ONE (2024): 274 participants, four subject areas; only the ChatGPT help condition showed significant gains vs no-help control, and no significant difference in gains or time between ChatGPT and human-tutor help; ChatGPT help failed quality checks on 32% of problems (near 0% for algebra after self-consistency, 13% for statistics). Their earlier 2023 arXiv preprint (n=77, Mechanical Turk) reported the opposite: only human hints significant. — [Stanford SCALE record](https://scale.stanford.edu/publications/chatgpt-generated-help-produces-learning-gains-equivalent-human-tutor-authored-help); [earlier preprint arXiv 2302.06871](https://arxiv.org/abs/2302.06871)
- Kumar, Rothschild, Goldstein, Hofman, "Math Education with Large Language Models: Peril or Promise?" (SSRN, Dec 2023; the author list I first assumed was wrong): pre-registered experiments; LLM explanations beat seeing only the correct answer, especially for people who attempted problems first; explanations containing errors gave gains between answer-only and correct explanations. [Not peer-reviewed in the source I found.] — [SSRN](https://papers.ssrn.com/abstract=4641653)
- Tutor CoPilot RCT gain (+4 pp mastery) is in section 2.

### Inferences
- Attempt-first, then elaborated feedback is the best-supported pattern, which fits your design (feedback on a wrong option that withholds the answer).
- The risk Bastani documents is answer-giving in an unrestricted chat. For single-shot distractor feedback that does not reveal the key, leak-prevention is the same safeguard in a different form; no study I found measures learning from withheld-answer MCQ feedback vs plain elaborated feedback, so the benefit of non-leaking feedback specifically is inferred, not measured.
- Keep proxy metrics (preference, judge scores, leak rate) clearly separate from outcome claims in the project report.

### Gaps
- Whether hint depth (your three levels) changes learning in LLM hint tutors: no randomised study found beyond Pardos and Bhandari.
- Original Aleven papers on help seeking not opened; numbers here are secondary.

## 5. Small-model fine-tuning / distillation for feedback and leak classifiers

### Takeaway
Evidence for small-model feedback writers exists but is thin and mostly judged by LLM/human preference, not learning. I found no paper reporting QLoRA 3-4B for leak detection with data-size ablations; BEA 2025 shows small fine-tuned encoders and 7B-class models are competitive on tutor-quality classification.

### Cited Findings
- DiVERT (7B open model beats GPT-4o-based baselines on distractor generation, EMNLP 2024) — see section 1; evidence that a small fine-tuned model can match large prompted models on a narrow distractor/error task.
- Dinucu-Jianu et al. (7B tutor via RL reaches similar performance to LearnLM per authors) — see section 2.
- SEFL: Synthetic Educational Assignment Feedback with LLM agents [preprint, arXiv 2502.12927]: 19,841 synthetic assignment-feedback pairs used to fine-tune smaller models, preferred by LLM judges and human experts over non-tuned versions (snippet; model sizes not seen). — [arXiv](https://arxiv.org/html/2502.12927v3)
- HintMR [preprint, arXiv 2604.12229]: distills stepwise math hints from a large model into a small model using QLoRA (snippet). — [arXiv](https://arxiv.org/pdf/2604.12229)
- BEA 2025: fine-tuned DeBERTa-v3 and Qwen-2.5 models were among top systems for classifying tutor-response quality (snippet). — [arXiv 2507.10579](https://arxiv.org/abs/2507.10579)

### Inferences
- A small encoder (DeBERTa-class) leak classifier trained on your three-annotator gold set plus LLM-labelled silver data is consistent with BEA practice, but the right data volume is unknown; BEA dev data was about 2,500 labelled responses.
- Judge F1 0.76 should be the baseline a small classifier has to beat on a held-out part of the gold set; keep part of gold untouched for this.

### Gaps
- No source on minimum data for leak-detection classifiers, or on QLoRA 3-4B feedback writers in French.

## 6. Failure modes: wrong feedback, wrong answer keys, over-reliance

### Takeaway
Hallucinated or wrong feedback is common enough to need gating (Pardos and Bhandari: 32% of ChatGPT help failed quality checks); Bastani shows over-reliance harm without guardrails. Wrong-key propagation specifically is not studied in what I found.

### Cited Findings
- 32% of ChatGPT-generated help failed quality checks initially; near 0% for algebra after self-consistency; 13% for statistics. — [Stanford SCALE record](https://scale.stanford.edu/publications/chatgpt-generated-help-produces-learning-gains-equivalent-human-tutor-authored-help)
- LLM explanations with errors still helped relative to answer-only in Kumar et al., but less than correct ones (SSRN, not peer-reviewed in the source). — [SSRN](https://papers.ssrn.com/abstract=4641653)
- Unrestricted GPT-4 as a crutch lowers later unassisted performance by 17% (Bastani et al.). — [IDEAS record](https://ideas.repec.org/a/nas/journl/v122y2025pe2422633122.html)
- "Correct answer trap" work (AI tutors miss hidden misconceptions behind correct answers) [preprints arXiv 2605.23925, 2606.23205], seen only as search titles, not read. — [arXiv 2605.23925](https://arxiv.org/pdf/2605.23925)
- Feng et al. and Parikh and Scarlatos: generated errors can be implausible or inconsistent with the distractor (section 1).
- Tutor CoPilot tutors noted suggestions not grade-level appropriate. — [arXiv](https://arxiv.org/abs/2410.03017)

### Inferences
- Because feedback is generated from a stored key, a wrong key silently yields confident wrong feedback and also makes leak detection meaningless (a "leak" of a wrong key). Cross-check keys independently (e.g. with a solver or second model) before generating feedback; this is an engineering inference, not a cited result.
- Self-consistency (sample several generations, keep agreement) is the one mitigation with numbers here (Pardos and Bhandari).

### Gaps
- No study found on wrong-answer-key effects on automated feedback.
- Over-reliance specific to quiz feedback (vs chat tutors): none found.
