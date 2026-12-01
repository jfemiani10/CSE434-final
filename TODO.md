# TODO — Concept-to-Animation

Check items off as they're done. See `CLAUDE.md` for project context, conventions, and the log schema.
Owner tags: **[J]** Jonah, **[K]** Koray, **[J+K]** both.

Phases follow the build order: one phase per ablation layer, each ending with a quick check that the new layer works. The real experiment runs are all in the testing phase, so every condition is measured the same way with the same code.

**Decisions (2026-11-13, confirmed with Dr. Zhang):** model swap from the proposal is OK → **Gemini 3.5 Flash** for planner + codegen (Qwen tried, too weak). **6 concepts total, 2 per tier** (Pythagorean theorem, derivative as slope; matrix multiplication, binary search; recursion, Big-O): 20 scenes. 4-bit quantization is OK if a local model is ever used. LangChain not expected. **Human ratings are part of the midterm.** Submit the PDF (required) plus the repo link and sample videos.

---

## Midterm — Fri 2026-11-13 (done)
- [x] [J] Gemini quota: the last repair job was rerun on Koray's key (free tier = 20 requests/day/model). **Enable billing before the next runs.**
- [x] [J] Finish `zero_shot` run on the 6 concepts (`--conditions zero_shot --models gemini --workers 1`): 11 of 20 scenes are cached, 9 new calls needed
- [x] [J] Build Phase 2 (repair) and run `zero_shot_repair` on the 6 concepts
- [x] [J] `analyze.py`: results table + figures (success rate by tier; error-type breakdown)
- [x] [J+K] **Human ratings:** both rate every rendered scene from both conditions (shuffled, condition hidden) for correctness and clarity, 1–5; failed scenes score 0 automatically → `results/human_ratings.csv`; report mean per condition/tier (2 columns) + rater agreement
- [x] [J+K] Pick qualitative examples (one clean success, one contrasting failure, e.g. hallucinated API or layout mess) and grab frames
- [x] [J+K] System diagram (pipeline figure) for Methods
- [x] [J+K] LaTeX report in `report/midterm/`, matching the example's style (see CLAUDE.md "Course deliverables"). 2–3 pp, 11 pt, 1" margins, single column, team name + roles on top. Page budgets: Overview ½, Dataset ½, Methods 1, Results ½–1, Next Steps ½
  - [x] Overview: research question, motivation, link to course topics (prompting, RAG, self-refinement, code generation)
  - [x] Dataset: 6 concepts in 3 tiers (20 scenes), storyboards, Manim docs corpus (planned), ethics (no personal data; risk of confident but wrong math explanations → human correctness ratings)
  - [x] Methods: pipeline, prompt strategy, repair loop, diagram; **changes since the proposal** (GPT → Gemini; open model dropped after Qwen trial; no LangChain; 40 → 6 concepts) and why
  - [x] Preliminary Results: table + figures + human ratings + qualitative examples (prose with frames) + **interpretation** (rubric weights it)
  - [x] Next Steps: few-shot, RAG, layout repair, voiceover, final human eval, demo
- [x] [J] Curate sample videos for submission: commit a few to `results/gallery/` (small, -ql) or share via Drive link
- [x] [J] Push repo; proofread against the rubric; submit PDF + repo link + sample videos

## Phase 0 — Setup
- [x] [J] Create GitHub repo; commit `CLAUDE.md` + `TODO.md`
- [x] [J] Python env + `requirements.txt`
- [x] [J] `.env.example`, `.gitignore` (`outputs/`, media, `.env`, caches)
- [x] [J] System deps (ffmpeg, cairo/pango, LaTeX, sox) + test render on Jonah's machine
- [x] [J] Decide models: **Gemini 3.5 Flash** (planner + codegen). Qwen2.5-Coder 7B/3B via Ollama tried and dropped (quality); still registered as optional
- [x] [J+K] Tell Dr. Zhang the model plan (approved)
- [ ] [J] Add Koray as collaborator (need his GitHub username)
- [ ] [K] System deps + test render with `manim -ql` on Koray's machine

## Phase 1 — Zero-shot baseline (`zero_shot`)
- [x] [J] `data/concepts.json`: 6 concepts (2 per tier). This is the full set
- [x] [J] `config.py`, `llm.py`, `render.py` + error classifier, `logging_utils.py`, `planner.py`, `codegen.py`, `pipeline.py`
- [x] [J] `experiments/run_ablation.py`, `experiments/analyze.py`, `experiments/review.py`
- [x] [J] Unit tests: error classifier, code extraction, storyboard validation
- [x] [J] Storyboards for all 6 concepts (gemini-3.5-flash, 2026-11-10)
- [x] [J] Check: watch the videos, read the failures (review page)

## Phase 2 — + Error repair (`zero_shot_repair`)
- [x] [J] `repair.py`: render-and-repair loop (code + traceback → fixed code, ≤ N=3 retries), every attempt logged
- [x] [J] Repair prompt in `prompts/`
- [x] [J] Avg repair iterations metric in `analyze.py`
- [x] [J] Check: a scene that crashes zero-shot gets fixed by repair

## Phase 3 — + Few-shot (`few_shot`)
- [x] [J] Curate 4 example scenes into `data/fewshot/` from the official v0.22.1 gallery (animated only): ArgMinExample (axes + ValueTracker), MovingFrameBox (MathTex + transforms), PointMovingOnShapes (shapes + paths), MovingAngle (lines/angles + updaters). All render on our version
- [x] [J] Inject examples into the codegen prompt when the condition says so (sections go *before* the unchanged zero-shot task, so zero-shot's cache stays valid)
- [ ] [J] Check: run `few_shot` on 1–2 concepts and read the code (blocked 2026-12-01: Gemini returned 503 "high demand"; retry later)

## Phase 4 — + RAG (`rag`, `rag_repair`)
- [x] [J] Corpus (`scripts/build_manim_corpus.py`): docstrings of the installed manim's user-facing API (mobject/animation/scene modules) + the v0.22.1 example gallery (MIT, `data/manim_docs/raw/`) → 878 chunks in `data/manim_docs/corpus.jsonl`
- [x] [J] `rag.py`: all-MiniLM-L6-v2 via fastembed (ONNX, no PyTorch), numpy cosine (FAISS unnecessary at 878 chunks), index cached in `data/manim_docs/index/`; top-6 chunks, ≤7000 chars, query = concept + scene title + visual
- [x] [J] Check retrieval quality: derivative scenes retrieve `get_secant_slope_group`, `TangentLine`, `always_redraw` (exactly what zero-shot hallucinated around); matrix → `Matrix` methods; Pythagorean → `Square`/`Polygon`. Weak: recursion ("call stack" has no close API match)
- [ ] [J] Live check of `rag` / `rag_repair` on 1–2 concepts (blocked by the same Gemini 503)

## Phase 5 — + Layout repair (`rag_repair_layout`)
- [x] [J] `layout_probe.py`: patched `Scene.play` (wait calls play) → bounding boxes of every visible unit after each animation → JSON sidecar; runs inside the normal render, same video. Every render in every condition is measured
- [x] [J] `layout.py`: off-frame + covered-text detection. Exclusions: same top-level owner (designed groups), background (Axes/NumberPlane/NumberLine), text fully inside a closed shape (label in a box). Open curves/lines/arrows use sampled path points, not their mostly-empty boxes
- [x] [J] Tune against human clarity on the 20 rated midterm videos (`experiments/measure_layout.py midterm_2026-11-13`): flagged scenes average clarity 3.57 vs 4.12 unflagged; catches 4 of the 6 lowest-clarity videos. Misses are non-layout (wrong math V06, low contrast V02, uneven box sizes V20). Path sampling cut false alarms on curve labels (V15: 11 → 2 flags)
- [x] [J] Layout-repair loop (defects in plain language → LLM → re-render, ≤ M=2 retries; a fix that breaks rendering is discarded, last good render kept), logged as `phase="layout"`
- [x] [J] Layout-defect rate + avg layout repairs in `analyze.py` (old runs backfilled from `results/tables/<run>_layout.csv`). Midterm: zero_shot 21%, zero_shot_repair 35% (rescued scenes bring defects)
- [ ] [J] Live check of `rag_repair_layout` on 1–2 concepts (blocked by the Gemini 503)

## Phase 6 — Narration + demo
- [ ] [K] `narration.py`: convert scenes to `VoiceoverScene`, gTTS backend; sync `with self.voiceover(text=...)` blocks
- [ ] [J] `app/`: simple Gradio or Streamlit UI (type concept → progress log → video, with storyboard + code alongside)

## Phase 7 — Testing (the real experiment runs, Gemini, 6 concepts)
Same code, same storyboards, fixed temperature/seed. Check every run with `--limit 2` first.
- [x] [J] Test `zero_shot`, `zero_shot_repair` (run `midterm_2026-11-13`: 70% → 100% render success)
- [ ] [J] Test `few_shot`, `rag`, `rag_repair`, `rag_repair_layout` (**enable Gemini billing first**: ~60–100 calls)
- [ ] [J+K] (If time allows) leave-one-out rows: `full_minus_rag`, `full_minus_fewshot`
- [ ] [J+K] (Optional) repeat a few conditions with an extra model (e.g. `qwen7b`) for comparison
- [ ] [J] Final results table: render success, avg repair iterations, layout-defect rate per condition
- [ ] [J] Breakdown by tier (does performance drop for abstract concepts?) — done for the 2 midterm conditions; `analyze.py` prints it for any run
- [ ] [J] Token cost + latency per condition — `analyze.py` reports tokens/scene; done for the 2 midterm conditions
- [x] [J+K] Human evaluation for the 2 midterm conditions (blind, both raters, agreement reported)
- [ ] [J+K] Human evaluation for the remaining conditions (write a clarity rubric first: midterm clarity agreement was only r = 0.63)
- [x] [J] Midterm gallery (`results/gallery/`: one video per concept + a rendered-but-wrong example)
- [ ] [J+K] Final success/failure gallery across all conditions, incl. where abstract concepts break down

## Phase 8 — Final report + demo
- [ ] [J+K] Record a short demo video as backup in case live rendering is slow
- [ ] [J+K] Final report: best configuration, ablation analysis, human eval, gallery, limitations, future work
- [ ] [J+K] Clean repo: README with setup + reproduce-results commands

---

## Open questions
- [x] Model swap OK with Dr. Zhang (yes, as long as changes aren't too large)
- [x] Midterm report due **Friday 2026-11-13, midnight**
- [ ] Final due date? → add here
- [x] Metrics per scene; the stitched concept video is for the demo/gallery only
- [x] Overlap threshold + what counts as "intentional": 15% of the text's area; same group, background axes, and labels inside closed shapes are intentional; curves must actually cross the text. Validated against human clarity ratings (see Phase 5)
