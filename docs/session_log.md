# Sillage (ENSAM projet n°30): what was done in this working session

Written 2026-12-14. Covers the work from 2026-11-26 to 2026-12-14 on the local branch `produit-complet`. Published on 2026-12-14 as a single snapshot commit in a public GitHub repository; the commit-by-commit history stays on the local branch (Djibril's GitHub remote was not reachable). The snapshot leaves out the run logs (`ml/sorties/logs/`, `ml/sorties/foule/*.log`) and the raw pilot answers (`ml/sorties/foule/pilote_reponses.jsonl`).

Project: adaptive quiz platform for the ENSA / ENSAM entrance exams. Team: Ilyas BENSAID, Djibril SALL. Supervisor: Pr. Hosni.

## 1. Where the project stood before this session

Built on 2026-11-25, before this session:

- Djibril's IRT engine and virtual-student simulator.
- A reproducible extraction pipeline: 155 scanned exam files → 1,866 questions (vision model, validator in the loop). Cost $33.71.
- The app: Django API, FastAPI IA service around the IRT engine, React front end, Docker.

## 2. What the professor's sheet asks for

Read from `4A-Initiation.xlsx` on 2026-12-14.

| Item | Requirement |
|---|---|
| Work | Adaptive quizzes (difficulty adjusted to answers), a bank of past papers by exam and subject, a score-tracking dashboard with strengths and weaknesses |
| Baseline | Static quizzes, fixed difficulty, random questions |
| Suggested model | A question-difficulty model (IRT) |
| Metric | Maximise the progression of scores between two diagnostic tests |
| Rule 1 | Baseline first, to justify the cost of any complex model |
| Rule 2 | Each model in its own container with its own database, returning a confidence score |
| Rule 3 | Every model decision goes through human validation; corrections go to an error registry that feeds fine-tuning |
| Rule 4 | README, Swagger/OpenAPI, docstrings, architecture diagrams |

Decision taken with the user: no real-student study (recruiting is out of scope). The metric is evaluated on simulated students, under four learning models, against the random baseline.

## 3. Work completed and committed

| Commit | What |
|---|---|
| `101b81d` | Worked solutions by independent "blind" solve; computer-algebra check level 2 in batches |
| `5a5b31e` | AI tutor (hints, « Pourquoi ? ») and verified worked solution in the quiz |
| `8363aed` | Signed page-scan links, student-flow fixes, password change, « Mes erreurs » filter |
| `7203ab9` | Training on the 3 weakest chapters; feedback-loop simulation |
| `b0d6ff0` | Cost journal |
| `82f839b` | Wrong-option feedback (« Ce qui a pu se passer ») and « Erreurs fréquentes » card |
| `10bb9c5` | Learner model with memory across sessions |
| `2c33e73` | Training sessions start from the learner's earlier sessions |
| `6cd3b13` | Leak evaluation of the feedback on two gold sets, rewrite, 1,731 feedbacks kept |
| `827fefd` | Sillage identity: theme, logo, motion, all student screens |
| `1445518` | Raw "trick" labels for 1,182 questions |
| `47fac26` | Paused ML code: knowledge tracing, synthetic-crowd pilot, trick taxonomy |

### 3.1 Worked solutions and answer checks

- Claude Opus 5.5 solved 1,324 questions without seeing the stored answer: 1,185 agree (89.5%), 67 disagree (5.1%), 72 undecided (5.4%). Cost $13.35.
- Students see a worked solution only when the independent solve agrees.
- A hand review of 5 disagreements found 1 real error in the bank (ensam-2021-maths-q28), 1 solver error, 2 questions missing their exercise context, 1 ambiguous question.
- Second check by computer algebra (SymPy programs written by Sonnet, $1.33): 259 questions confirmed by both methods; 12 where both contradict the stored answer.
- The agreement rate is an agreement between two passes of the same model family, not an accuracy.

### 3.2 Student features and fixes

- AI tutor on Haiku: three hint levels, « Pourquoi ? » after answering, 15 hints per student per day, $1 per day overall, off during mock exams.
- Fixed a leak where the API returned correctness and XP after each mock-exam answer.
- Page scans need a signed link valid 4 hours.
- Abandoned diagnostics no longer count; test-only policies are hidden from students; students see a readable level, not the raw θ.

### 3.3 Learner modelling

- Training policy now draws from the 3 weakest chapters. In simulation it wins or ties the old policy in all 24 cases.
- Learner model with memory: one level per chapter, tied to the student's overall level, kept across sessions. Used for training sessions only, so diagnostics and mock exams stay independent measurements.
- Evaluated in simulation only, tuning and final run on different seeds, with a placebo arm:
  - next-answer log-loss improves by 0.018–0.022 over the previous per-chapter model;
  - the time-decay term added nothing and is off by default;
  - the learning gain is clear only under one learning model (BKT, +0.034).
- An independent review (4 reviewers, each finding attacked by 3 others) raised 21 findings; 8 survived and were fixed before commit.

### 3.4 Wrong-option feedback and its leak evaluation

- For each wrong option of a confirmed multiple-choice question, Sonnet wrote the likely error, a category and a short feedback.
- Two gold sets of 144 feedbacks each, labelled by three independent AI annotators (separate Claude agents, majority vote; not human annotators), showed that 42% and 44% of the feedbacks gave the answer away.
- Automatic judges scored on the held-out gold set: Haiku v2 F1 0.64, Sonnet v2 F1 0.76 (Cohen's kappa 0.58).
- Leaking feedbacks were rewritten and re-judged: 578 rewrites kept, 88 removed. 1,731 feedbacks on 622 questions are in the app.
- Known limit: the judge catches about 71% of leaks.

### 3.5 Sillage interface

- Name and feel chosen by the user: « Sillage », calm and premium.
- `DESIGN.md` holds the brand and motion rules. Light and dark themes, logo, six animation primitives, every student screen reworked.
- Checked in the browser: home (desktop, light), a wrong answer in the quiz, Progrès (phone, dark).

### 3.6 Tricks per exercise

- Haiku read each verified solution and listed the techniques used: 5,012 mentions, 3,920 distinct raw names, for 1,182 questions ($0.26).
- Grouping them into a clean taxonomy and training a classifier was started, then paused.

## 4. Machine-learning tracks started, then paused on 2026-11-26

The user asked to pause everything. Code and partial results are in `ml/` (commit `47fac26`).

| Track | State when paused |
|---|---|
| Knowledge tracing on real data (XES3G5M, ASSISTments 2009) | Published AUCs reproduced on one fold: DKT 0.791, SAKT 0.769, AKT 0.820. On unseen questions AKT 0.717 vs classic baseline 0.622; adding question text did not help (0.711), one run |
| Synthetic crowd, local pilot | Qwen3-0.6B: no signal. Qwen3-1.7B on 60 XES3G5M questions: Spearman +0.41 (0.18 to 0.61) with real success rates |
| Trick taxonomy and classifier | Code written, not run to the end |

## 5. Session of 2026-12-14

### 5.1 Clarifications with the user

- The diagnostic already exists in the app: two 20-question forms (A and B) per subject, counterbalanced.
- All 1,866 questions have one of 37 chapters. Chemistry is thin (43 questions).
- Difficulty is the weakest part: a 1–5 rating given by the extraction model, mapped to five IRT values; 75% of the bank is rated easy or very easy; never checked against students.

### 5.2 Compute

- Azure for Students: no GPU on that subscription. GitHub Student Pack: no GPU credits.
- The user opened a Modal account ($30 of free compute per month) and added a Hugging Face secret for Gemma.
- The Claude API key now reports no credit, although the cost journal shows about $54 spent of $200. To be checked in the Anthropic console.

### 5.3 Literature review

- Seven research notes and a report: `docs/reports/Adaptive quiz literature review.md`, notes in `docs/research_notes/`.
- Main conclusions: build a simple Rasch-style engine, a policy-by-simulator comparison, a difficulty estimate from simulated students checked on outside data, and a human audit on a random sample. Do not claim that the platform improves learning, that AI difficulty equals real difficulty, or that 89.5% agreement is accuracy. Deep knowledge tracing is not worth it without large student data.
- Several papers were read only as abstracts or snippets; the report flags every unverified figure.

### 5.4 Difficulty from simulated students: tests on real data

Reference paper: Acquaye et al. 2026, "Take Out Your Calculators" (arXiv 2601.09953, preprint). One model role-plays a class of students at four levels; the class success rate is compared with real US students (NAEP). Reported correlations: 0.6 to 0.8.

Set-up built here:

- `ml/foule/naep.py` fetches NAEP questions, answer keys and real success rates. Usable text-only questions: 73 of 121 (grade 12), 151 of 282 (grade 8).
- `ml/foule/modal_app.py` runs the simulation on a Modal GPU with a spending cap and resume; `ml/foule/classe.py` builds the prompts; `ml/foule/classe_bilan.py` scores the results.
- Grade 8 is used to choose the variant; grade 12 is kept for one final check.

Results so far, correlation between simulated and real success rate:

| Test | Questions | Result |
|---|---|---|
| Qwen3-4B, role-play with reasoning, grade 12 | 73 | −0.08 (−0.29 to +0.13) |
| Qwen3-4B, letter only, grade 8 | 151 | +0.11 |
| Qwen3-4B, letter only + reminder that students err, grade 8 | 151 | +0.10 |
| Qwen3-1.7B, role-play with reasoning, grade 8 | 151 | +0.14 |
| Qwen3-4B, confidence in the right option, grade 8 | 151 | +0.05 |
| Qwen3-0.6B, no role, grade 8 | 151 | +0.01 |
| Qwen3-1.7B, no role, grade 8 | 151 | +0.11 |
| Gemma-2-9b, role-play with reasoning, grade 8 (interim) | 120 | +0.31 (+0.15 to +0.45) |

What this shows:

- Qwen models ignore the role: "struggling" and "advanced" students score the same, and the model simply solves the question.
- Gemma does play the levels (struggling 51%, advanced 87% on the first 30 questions) and gives a real, moderate signal.
- The paper's figures are not reproduced so far. Its code is not published; our level descriptions, question subset and settings differ from theirs.
- Nothing has been run on our own bank. Only 401 of our 1,866 questions fit the method (text-only multiple choice with a confirmed answer).

Still running: Gemma on the rest of grade 8, and the user's own proposal, a crowd of 11 different models answering with no role-play.

### 5.5 Other ideas tested

- Using how long a teacher takes to explain a solution as a difficulty signal. Tested on XES3G5M with written solutions: length correlates with real success at only −0.09 over 5,491 questions. Length alone is weak; what a teacher says ("classic", "trap") may be worth a later pilot.

### 5.6 Four work items in progress (one agent each)

| Item | Output expected |
|---|---|
| Leak detector trained on our data, compared with the Sonnet judge | `ml/fuites/`, `docs/detecteur_fuites.md` |
| Chapter classifier: baselines against a fine-tuned encoder, with a retraining path from human corrections | `ml/chapitres/`, `docs/classifieur_chapitres.md` |
| Human audit kit: random sample of 150 questions, blind answer first, error rate with a confidence interval | validation app, `docs/audit_banque.md` |
| Demo path with a seeded student, technical report, README update | `docs/demo.md`, `docs/rapport_technique.md` |

## 6. Spend

| Item | Amount |
|---|---|
| Claude API, extraction (before this session) | $33.71 |
| Claude API, this session (solutions, checks, feedback, judges, tricks) | about $20 |
| Claude API total in the cost journal | $53.78 |
| Modal GPU, 2026-12-14 | about $1–2 of the $30, estimated from run times |

## 7. Mistakes made along the way and corrected

- Said the synthetic crowd showed "no link" with difficulty, having looked only at the smallest model. The larger model's saved answers gave +0.41.
- Said there was no data online for simulated-student difficulty. A paper and a public dataset existed.
- Read a sample of leak-judge flags as false alarms. The gold labels showed 42% of feedbacks really leaked.
- Pushed a real-student pilot. The project had already settled on simulation.

## 8. Open items

- Finish the difficulty tests and run the winning variant once on grade 12.
- Review, test and commit the four items in progress.
- The two team members validate the audit sample (the only step that needs their time).
- Every question is still marked « à valider ».
- Push the branch once the GitHub remote is reachable.
- Not committed yet: the files of section 5 (`ml/foule/` additions, the literature review, the work in progress).

Section 8 is kept as written that evening; the updated list is at the end of section 9.

## 9. Night of 2026-12-14

### Commits (branch `produit-complet`, from `git log --oneline -16`)

| Commit | What |
|---|---|
| `47fac26` | ML: knowledge tracing (XES3G5M, ASSISTments), synthetic crowd pilot, trick taxonomy |
| `83c0deb` | Human audit kit: stratified random sample, blind answer first, error rate with interval |
| `099c6ad` | Difficulty without students: NAEP tests, literature review, worst-case simulation |
| `57fa319` | Demo student path, technical report, README and architecture |
| `0315fdc` | Docs: the leak gold sets were labelled by three AI agents, not humans |
| `6a85900` | Diagnostics are clean measurements (no correction or tutor before the end) |
| `8bdf8c2` | Cold start: rate-based robust policy and online difficulty learning (simulation) |
| `b1fdc51` | Trained leak detector: five models against the judge, negative result |
| `70e3606` | Chapter classifier: baselines vs trained models, calibration, retraining loop |
| `bf1384d` | Chapter classifier served by the IA service: confidence, decision log, retraining loop |
| `e5deeda` | Online difficulty learning in the product, mixed policy, switch `QUIZ_DIFFICULTE_EN_LIGNE` |

### Headline numbers

- Difficulty without students, NAEP grade 8 (151 items): Gemma-2-9b classroom Pearson +0.27 [0.12; 0.41]; crowd of 11 models +0.21 [0.05; 0.35]; published Gemma-2-9B 0.61 (`ml/sorties/resultats/foule_naep_resume.csv`).
- NAEP grade 12 (73 items): Gemma-2-9b classroom +0.11 [−0.14; 0.35]; Qwen3-4B −0.08. Nothing applied to our bank.
- Worst case, uninformative difficulties (σ = 10): training vs random +0.002 to +0.004, CI includes zero under BKT and PFA (`services/ia/results/difficulte_inutile.csv`).
- Cold start: at σ = 10, static default +0.006 vs random, mixed + online +0.011; gap to a good annotation not closed after ~43 answers per question (`docs/demarrage_froid.md`).
- Online difficulty learning in the product, default `melange`; the product rule replays the study's rule to 10⁻⁹ on 400 simulated answers (`docs/demarrage_froid.md`, section 6).
- Trained leak detector on TEST: pre-chosen TF-IDF F1 0.61, κ 0.22; "always leak" F1 0.62; Sonnet judge F1 0.76, κ 0.58; gold labels are AI majority votes (`docs/detecteur_fuites.md`).
- Chapter classifier: e5 frozen + LR 74.6% within subject vs kNN 63.8% (grouped 5-fold CV), ECE 0.020; served checkpoint 72.5% on a fixed test split (`docs/classifieur_chapitres.md`).
- Retraining loop dry run on a copy: 0 real corrections; 40 synthetic corrections, 73.3% → 76.2% (partly circular).
- Audit campaign: 150 questions drawn from 1,602 eligible, 40 double-reviewed; no review done (`docs/audit_banque.md`).
- Full test runs on 2026-12-14: backend 462 passed + 1 skipped, IA service 163, pipeline 121, ml 104; frontend `tsc` and `eslint` clean.
- Demo student re-seeded with the IA service up: 25 sessions, 284 simulated answers, 15 chapters with a level (simulated data).

### Docs brought in line (2026-12-14, after the commits)

Technical report (placeholders replaced, rule-by-rule table), README, demo script (audit, chapter suggestion, difficulty switch), `docs/pipeline.md` (kNN numbers: 58.9% is the 90-question reference set; 63.8% honest bank baseline), erratum at the top of the literature review (1,324 solved: 1,185 / 67 / 72).

### Open items (updated)

- Human audit: the two students review the 150-question sample (about 95 reviews each). Every question is still « à valider ».
- Re-run `creer_parcours_demo` on demo day, with the IA service up (dates are relative to the day of the run).
- The Claude API key reports no credit: tutor hints are unavailable live, and no new judge runs are possible.
- Push the branch to GitHub.
- Remaining side channel during diagnostics: profile XP and revision cards update after each answer.
- The fine-tuned feedback model was dropped: the trained leak detector is too weak to score it.
- Retraining loop has only seen synthetic corrections; `pipeline/plongements.py` and the « suggested chapter differs » priority term are not yet replaced by the classifier.
