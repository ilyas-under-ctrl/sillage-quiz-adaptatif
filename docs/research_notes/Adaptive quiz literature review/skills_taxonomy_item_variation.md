# Skills taxonomy (knowledge components) and item variation / similar-exercise retrieval

Research date: 2026-12-14. About 18 tool calls. Most sources were read as abstracts or arXiv pages, not full text. Items marked (preprint) are arXiv-only. Items marked (unverified) were not confirmed by a fetched source.

## A1. KC models and how they are evaluated (Q-matrix, LFA, KLI, DataShop, learning curves)

### Takeaway
KCs are defined in the KLI framework as units of knowledge. They are compared by how well they predict held-out student performance, typically with an Additive Factor Model and item-blocked or student-blocked cross-validation. Every standard evaluation method needs student response data, so none can be run on your 1,866 questions until students answer them.

### Cited Findings
- KLI framework: Koedinger, Corbett and Perfetti (2012), "The Knowledge-Learning-Instruction framework", Cognitive Science 36(5), 757-798. It is centred on knowledge components and aims at instructional principles of high generality while allowing detailed analysis of the knowledge students acquire. — [CMU KiltHub](https://kilthub.cmu.edu/articles/journal_contribution/The_knowledge-learning-instruction_framework_bridging_the_science-practice_chasm_to_enhance_robust_student_learning_/6470522), [KLI paper PDF](https://home.cs.colorado.edu/~mozer/Teaching/syllabi/TopicsInCognitiveScienceFall2011/KLI-paper-v5.00.pdf)
- Learning Factors Analysis (Cen, Koedinger, Junker) is a semi-automated method to evaluate and improve a cognitive model. It has three parts: a statistical model that quantifies skills, a set of difficulty factors that may affect performance, and a combinatorial search for model selection. The search results did not confirm the 2006 date. — [Cen et al. KDD-style paper PDF (CMU ML)](https://www.ml.cmu.edu/research/dap-papers/cen_kddpaper2.pdf)
- Performance Factors Analysis was motivated partly because LFA and model search do not give a "model overlay" tracing individual students. — [PFA slides](https://www.slideshare.net/butest/text-3859607) (secondary source)
- DataShop-style evaluation in a recent LLM-KC study: three-fold cross-validation with an Additive Factor Model, repeated over ten seeds, item-blocked RMSE. — [Wang, Lin, Koedinger, arXiv 2511.09935](https://arxiv.org/html/2511.09935v1) (preprint)

### Inferences
- Your planned validation on "independently labelled name pairs" is a human-agreement check, not a predictive check. The literature treats predictive fit on response data (AIC/BIC/RMSE, learning-curve smoothness) as the stronger test. Plan to rerun it once you have student logs.
- Q-matrix work (the question-by-skill binary matrix) was not retrieved in this session. Cite it only after a separate check.

### Gaps
- I did not retrieve a source for learning-curve smoothness as a KC-quality criterion, for AIC/BIC use in DataShop, or for Q-matrix validation methods. These come from background knowledge and are unverified here.
- LFA publication year and venue not confirmed.

## A2. Automatic KC discovery without response data (LLM-generated KCs, clustering) and granularity

### Takeaway
LLMs can generate and tag KCs from question text alone, and in human or LLM-judge comparisons the output is often preferred or comparable. But on predictive tests the LLM KC sets were larger and fit worse than a small expert set, and redundant near-duplicate labels are the main failure. Merging labels by embedding similarity helps but does not close the gap.

### Cited Findings
- Moore, Schmucker, Mitchell, Stamper, "Automated Generation and Tagging of Knowledge Components from Multiple-Choice Questions", Learning @ Scale 2024 (arXiv 2405.20526; ACM DOI 10.1145/3657604.3662030). GPT-4 generated one KC per MCQ in Chemistry and E-Learning courses; three domain experts per subject compared them with human KCs. An ontology-induction algorithm clustered questions by KC from content alone. — [arXiv abstract](https://arxiv.org/abs/2405.20526)
- Best LLM strategy matched the human KC for 56% of Chemistry MCQs and 35% of E-Learning MCQs. Where they differed, evaluators preferred the LLM KC about two-thirds of the time (reported significant). No numeric clustering metric reported on the page read. — [arXiv abstract](https://arxiv.org/abs/2405.20526)
- Wang, Lin, Koedinger (CMU), "Leveraging Large Language Models for Identifying Knowledge Components", arXiv 2511.09935, Nov 2025 (preprint). On DataShop E-Learning data (646 MCQs, dataset 5426) with GPT-4o-mini: vanilla LLM gave 569 KCs, item-blocked RMSE 0.4285; merging labels with cosine similarity at 0.9 / 0.8 / 0.7 gave 511 / 428 / 273 KCs and RMSE 0.4264 / 0.4259 / 0.4270; the expert model had 101 KCs and RMSE 0.4206 (lowest). The LLM set was significantly worse than the expert set (t(18)=12.89, p<.001). They report that Moore et al. was evaluated on only 80 MCQs and produced near-duplicate KC labels. — [arXiv 2511.09935](https://arxiv.org/html/2511.09935v1)
- Ozyurt, Feuerriegel, Sachan, "Automated Knowledge Concept Annotation and Question Representation Learning for Knowledge Tracing" (KCQRL), arXiv 2410.01727, Oct 2024 (preprint; venue not shown on the page read). GPT-4o writes a chain-of-thought solution and tags a KC per solution step. Datasets: XES3G5M (7,652 questions, 865 KCs, 18,066 students) and Eedi (4,019 questions, 1,215 KCs, 47,560 students). Llama-3.1-405B as judge preferred KCQRL annotations over the original ones about 92% (XES3G5M) and 79% (Eedi) of the time on 1,000 questions each. All 15 KT models improved, roughly 1-7% relative, e.g. DKT 78.33 to 82.13 AUC on XES3G5M; largest gains with little data. The judge is an LLM, not a human. — [arXiv 2410.01727](https://arxiv.org/html/2410.01727v1)
- Duan et al., arXiv 2502.18632 (preprint), generate and tag KCs for coding problems with GPT-4o and build an LLM-based KT model. — [arXiv 2502.18632](https://arxiv.org/html/2502.18632v3)
- A 2026 arXiv paper (2609.05245) using XES3G5M math data with LLM concept extraction reports LLM annotations contain errors and manually checked 400 questions. Only the search snippet was read. — [arXiv 2609.05245](https://arxiv.org/pdf/2609.05245) (preprint)

### Inferences
- Your 3,920 raw names for 5,012 mentions is a long tail. The Wang et al. result suggests that over-fine KCs hurt prediction, and that a merge threshold in the middle (0.8 cosine in their embedding) beat both no merge and heavy merge. This is evidence for a coarser taxonomy, not a specific number for you.
- Expert-quality KCs were ~101 for 646 items (about 1 KC per 6 items). A rough starting range for 1,866 questions in 37 chapters is a few hundred, but this is an inference, not a published target.
- The "which is better" judgments in Moore and KCQRL are preference tests, and the KCQRL judge is an LLM. Treat them as weak validation.

### Gaps
- No source found on clustering algorithm comparisons (TF-IDF vs embeddings; agglomerative vs HDBSCAN vs k-means) for KC names specifically. Moore's ontology-induction details were not read.
- KCGen-KT (the name in your brief) was not retrieved; the closest found is Duan et al. 2502.18632, which I could not confirm is the same work.
- Granularity trade-off literature (coarse vs fine KCs beyond the Wang et al. table) not retrieved.

## A3. Validation without student data

### Takeaway
Without responses, the literature uses expert agreement on KC match, preference judgments, and downstream KT gains once logs exist. Match rates against human KCs are low to moderate (35-56%), so expect modest agreement even when output is acceptable.

### Cited Findings
- Expert comparison with three experts per subject, match rate 56% / 35%, preference for LLM KCs when unmatched ~two-thirds. — [Moore et al.](https://arxiv.org/abs/2405.20526)
- LLM-as-judge preference against original labels (92% / 79%). — [KCQRL](https://arxiv.org/html/2410.01727v1)
- Downstream KT performance as validation (AUC gains across 15 models). — [KCQRL](https://arxiv.org/html/2410.01727v1)
- Predictive validation via item-blocked cross-validated RMSE. — [Wang et al.](https://arxiv.org/html/2511.09935v1)

### Inferences
- A pairwise same/different set is a reasonable design but no cited paper uses exactly it. Report precision/recall of same-trick decisions plus chance-corrected agreement (e.g. kappa, a standard statistic, not cited here).

### Gaps
- No source on pairwise same/different labelling protocols for skill names or inter-rater numbers for such labels.

## A4. Multi-label classification of exercises into skills from text

### Takeaway
Published systems exist, and reported methods beat plain BERT baselines, but I could not retrieve absolute numbers for the multi-label ones. Data needs are not quantified in what I read.

### Cited Findings
- Shen et al., "Classifying Math Knowledge Components via Task-Adaptive Pre-Trained BERT", arXiv 2105.11343 (preprint): single-label, 198 and 385 Common Core based KC labels; gains of 0.5 to 2.3 points accuracy over six baselines. — [arXiv 2105.11343](https://arxiv.org/pdf/2105.11343)
- Dong et al., RR2QC, "Leveraging Label Semantics and Meta-Label Refinement for Multi-Label Question Classification", arXiv 2411.01841 (preprint; journal reference Knowledge-Based Systems 2025, 113412): multi-label, retrieval-rerank, handles long-tail labels using meta-labels, uses a math LLM to write solutions; beats baselines on Precision@K and F1. Dataset sizes and scores not read. — [arXiv 2411.01841](https://arxiv.org/abs/2411.01841)
- Li, Xu, Tang, Wen, "Automate Knowledge Concept Tagging on Math Questions with LLMs", arXiv 2403.17281 (preprint): LLM zero/few-shot tagging; numbers not read (PDF unreadable via fetch). — [arXiv 2403.17281](https://arxiv.org/abs/2403.17281)
- LHABS (Ding et al., Expert Systems with Applications, 2025): RoBERTa multi-label tagging of K12 math with hierarchical label attention; code at github.com/xuqiang124/atmk_system. Snippet only. — [ECNU record](https://pure.ecnu.edu.cn/en/publications/tagging-knowledge-concepts-for-math-problems-based-on-multi-label/)

### Inferences
- Both multi-label papers address the long-tail problem. Your data (3,920 names for 1,182 questions, 5,012 mentions, so ~4.2 mentions per question) will have many trick labels with very few examples after clustering. Expect low recall on rare tricks; evaluate per-label and report macro-F1, not just accuracy.
- Using the solution text (as RR2QC does) is available to you offline, but at inference you only have the statement. Statement-only tagging is the harder setting and is your plan.

### Gaps
- No absolute F1/P@k figures, no minimum-examples-per-label guidance, and no statement-only vs solution-aware comparison retrieved.

## B1. Automatic item generation, item cloning, item families and within-family difficulty

### Takeaway
Psychometrics treats clones as not identical: item-family models estimate a family-level difficulty distribution and the within-family spread. Calibrating families rather than clones is the efficiency argument. I could not retrieve numeric magnitudes of within-family variance.

### Cited Findings
- Sinharay, Johnson, Williamson (2003), "Calibrating Item Families and Summarizing the Results Using Family Expected Response Functions", Journal of Educational and Behavioral Statistics 28(4), 295-313. Introduces the family expected response function, the probability of a correct response to a random item from a family; calibrating families may suffice instead of each item. — [IDEAS/RePEc](https://ideas.repec.org/a/sae/jedbes/v28y2003i4p295-313.html), [ETS](https://www.ets.org/research/policy_research_reports/publications/article/2003/hnlz.html)
- Glas and van der Linden (2003), "Computerized Adaptive Testing With Item Cloning", Applied Psychological Measurement 27(4), 247-261: clones of a parent may have variable parameters; adaptive selection first picks the family optimal at the current ability estimate, then draws a random clone; only family-level distributions are estimated. — [Twente repository](https://research.utwente.nl/en/publications/computerized-adaptive-testing-with-item-cloning/)
- Johnson and Sinharay (2005), polytomous item families via Bayesian hierarchical modelling (ETS report series). — [ETS](https://www.ets.org/research/policy_research_reports/publications/report/2003/hygj.html) (listed under 2003 in ETS index; the 2005 year is from a search summary, unverified)
- Geerlings, Glas, van der Linden (2011), "Modeling Rule-Based Item Generation", Psychometrika 76(2), 337-359: hierarchical crossed random-effects IRT model combining cognitive-model-based generation and item cloning, estimated with a Gibbs sampler. — [IDEAS/RePEc](https://ideas.repec.org/a/spr/psycho/v76y2011i2p337-359.html)
- Geerlings, van der Linden, Glas (2013), "Optimal Test Design With Rule-Based Item Generation", Applied Psychological Measurement 37(2). — [Bohrium listing](https://www.bohrium.com/paper-details/optimal-test-design-with-rule-based-item-generation/813259843522527233-9216)
- Lathrop and Cheng (2017), item cloning variation and impact on response-model parameters, Psychometrika 82(1). Cited from search snippet. — [IDEAS/RePEc](https://ideas.repec.org/a/spr/psycho/v82y2017i1d10.1007_s11336-016-9513-1.html)
- Gierl, Lai, Turner (2012), "Using automatic item generation to create multiple-choice test items", Medical Education: one item model produced 1,248 items. — [search result listing](https://www.bohrium.com/paper-details/using-automatic-item-generation-to-create-multiple-choice-test-items/813296530344640512-11621)

### Inferences
- The consistent message is that "same reasoning, new numbers" does not guarantee same difficulty. For per-trick mastery, treat a template as a family with unknown spread, and estimate difficulty per family from responses once available.
- Because you recompute answers with a CAS, correctness is controllable; difficulty is the open variable.

### Gaps
- No quantitative within-family difficulty variance figures retrieved (the ETS abstract page does not state findings).
- Gierl and Haladyna (2012) book, Embretson's work: not verified in this session.
- Gierl et al. (2012) listing is a secondary aggregator.

## B2. LLM-based problem variation and verification with symbolic tools

### Takeaway
The strongest recent pattern is to have the LLM write a generator program plus verifier rather than free-form variants. Reported verified success is high for that pattern, but difficulty preservation has not been shown with human students.

### Cited Findings
- Kim, Nam, Jo, "Computational Blueprints: Generating Isomorphic Mathematics Problems with Large Language Models" (CBIT), arXiv 2511.07932 (preprint; listed as EMNLP 2025 Industry Track in the arXiv comments). Benchmark of 195 source problems from the Korean curriculum. Mean per-problem success at K=10/30/100: direct batch generation 0.39/0.17/0.01; BIT 0.85/0.79/0.32; CBIT 0.93/0.89/0.83. Correctness is checked by symbolic verification, with no independent human check reported. Deployed problems: 32,131 served to 6,732 students (186,870 attempts), user-reported error rate 0.1867% vs 0.2271% for human-authored (17.8% relative reduction, no significance test, groups of different size). No source-vs-variant student accuracy comparison. Approach works best where numeric changes drive the solution. — [arXiv 2511.07932](https://arxiv.org/html/2511.07932)
- MathConstruct encodes problems as symbolic statement, parameters and verifier, allowing variations by parameter change. — [arXiv 2502.10197](https://arxiv.org/pdf/2502.10197) (preprint; snippet only)
- VAR-MATH converts benchmark problems to symbolic templates with up to five instantiated variants. — [arXiv 2507.12885](https://arxiv.org/html/2507.12885v1) (preprint; snippet only)
- Xie et al., adversarial math word problem generation, edits numbers in an abstract syntax tree under constraints meant to keep difficulty equal; naive number changes can make a problem unrealistic and harder. — [arXiv 2402.17916](https://arxiv.org/html/2402.17916v3) (preprint; snippet only)
- EDUMATH (ACL 2026): in a study with grade-school students, performance on LLM-generated word problems was similar to human-written ones, but students preferred the customized ones. Snippet only; this shows parity of performance, not calibrated isomorphism. — [arXiv 2510.06965](https://arxiv.org/html/2510.06965v1)

### Inferences
- Generate-a-program-and-verify (your template + CAS plan) matches the best-supported design. Add a gate: solve each variant with the CAS and reject degenerate cases (zero, trivial, ugly numbers).
- CBIT says fixed-structure parameter change works best; your telescoping or integration-by-parts exercises vary the reasoning path with parameters in some cases, so test that each variant still needs the same trick (e.g. check by solver trace or an LLM judge, then spot-check by hand).

### Gaps
- No study found reporting human-student difficulty calibration of LLM isomorphic variants.
- No physics- or chemistry-specific variant generation evidence retrieved.

## B3. Similar-exercise retrieval and its evaluation

### Takeaway
Dedicated "find similar exercise" work uses pairwise-labelled exercise pairs and neural encoders that combine text, images and knowledge concepts; formula retrieval is evaluated on ARQMath-style benchmarks. I could not retrieve numbers for the exercise-similarity papers.

### Cited Findings
- Liu, Huang, Huang, Liu, Chen, Su, Hu, "Finding Similar Exercises in Online Education Systems", KDD 2018, pp. 1821-1830, DOI 10.1145/3219819.3219960. The Multimodal Attention-based Neural Network (MANN) combines text, images (CNN) and knowledge-concept embeddings with attention and a similarity-attention module, trained pairwise. The PDF returned HTTP 403, so dataset sizes and metrics were not read. — [BibTeX page](https://bibtex.github.io/KDD-2018-LiuHHLCSH.html)
- Tong et al. (2020), "Exploiting Knowledge Hierarchy for Finding Similar Exercises in Online Education Systems": appears in search results as a follow-up; venue not confirmed. — [researchr listing](https://researchr.org/publication/TongTHHMLC20/bibtex) (unverified venue)
- Huang and Li, "An Empirical Study of Finding Similar Exercises", arXiv 2111.08322 (preprint; NeurIPS 2021 MATHAI4ED workshop). Releases BERT_Edu for Chinese, normalises formulas, adds auxiliary tasks based on problem-solving ideas, uses mixture-of-experts multi-task learning and confidence learning to prune noisy labels. No numbers on the abstract page. — [arXiv 2111.08322](https://arxiv.org/abs/2111.08322)
- SSEmb (arXiv 2508.04162, preprint): joint structural and semantic embedding with graph contrastive learning over formula trees; reported >5 points over prior embedding methods on P'@10 and nDCG'@10 on ARQMath-3 formula retrieval. — [arXiv 2508.04162](https://arxiv.org/html/2508.04162v2)
- MaRF (ACL Findings 2026) adds formula-level information to dense retrievers and improves on ARQMath-3. Snippet only. — [ACL Anthology](https://aclanthology.org/2026.findings-acl.1277.pdf)
- MIRB (arXiv 2505.15585, preprint): unified benchmark for mathematical information retrieval (formula, premise retrieval and others). — [arXiv 2505.15585](https://arxiv.org/pdf/2505.15585v1)
- A MathNLP 2025 paper compares BM25, off-the-shelf dense embeddings and a contrastively fine-tuned dual encoder for formula-text retrieval; results not seen. — [ACL Anthology](https://preview.aclanthology.org/ingest-emnlp/2025.mathnlp-main.9.pdf)

### Inferences
- Retrieval evaluation in this literature uses labelled similar/dissimilar pairs or relevance judgments, not downstream learning. For you, the shared-trick label can serve as weak ground truth for similarity, but then it is circular if the same labels also define the retriever. Hold out a separate human-judged set.
- The Liu et al. input uses knowledge concepts as a feature, so a trick taxonomy could play the same role.

### Gaps
- MathBERT and FORTE-style formula embeddings were not retrieved or verified; do not cite them from this note.
- No numbers for Liu et al. 2018 or Tong et al. 2020.

## B4. Evidence that variant or isomorphic practice helps learning or transfer

### Takeaway
The evidence I retrieved concerns varied versus blocked practice in motor learning (medium effect on transfer). I found nothing directly testing isomorphic-variant practice in maths or physics.

### Cited Findings
- 2024 systematic review and meta-analysis (34 studies) of random versus blocked practice in motor learning: SMD = 0.55 favouring random practice for transfer; random practice hurts performance during acquisition but helps retention and transfer; effect appeared in adults and older adults. — [PubMed 39205981](https://pubmed.ncbi.nlm.nih.gov/39205981/)
- Brady (2004), cited in the same results: d = 0.57 in laboratory research and negligible effect in applied research. Reported through a search summary. — [search summary of the same literature](https://pubmed.ncbi.nlm.nih.gov/39205981/)
- A 2025 critique raises concerns about statistical practice and quality control in this motor-learning literature. — snippet only (no URL retained)

### Inferences
- This evidence is about varying conditions, which is the opposite of isomorphic problems (same structure, new surface values). Do not use it to claim that numeric variants improve transfer. A defensible claim is narrower: extra practice with fresh numbers prevents answer memorisation and gives repeat practice on a trick.

### Gaps
- No retrieved study on isomorphic or worked-example variants in maths/physics education; the worked-example and cognitive-load literature (e.g. variability in example sets) was not searched effectively.

## Overall caveats for the report writer
- Most recent KC/LLM studies are arXiv preprints and use math or MCQ data in English or Chinese; none uses French post-bac engineering exam questions.
- Several details (LFA year, Johnson and Sinharay 2005, Tong et al. venue, Brady 2004) came from search summaries and are flagged as unverified.
- The user-supplied "KCGen-KT" and "MathBERT/FORTE" names were not located.
