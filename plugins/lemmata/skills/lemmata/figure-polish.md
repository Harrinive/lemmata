# Figure Polish & Visual Presentation Craft

Use this playbook when running Visual-Polish Mode (`Figure Presenter`) or when explicitly polishing publication/Knowledge-Map figures from saved simulation data.

## Hard Safety Boundary
- **Data, solver & claim immutability:** NEVER modify solver physics modules, `lemmata/contracts/`, `lemmata/claims/*.md`, `lemmata/figures.jsonl`, or saved numerical datasets (`.h5`, `.hdf5`, `.npz`, `.npy`, `.csv`, `.tsv`).
- **Plot-only execution:** Regenerate figures strictly by editing plotting code and running `--plot-only` against existing saved outputs.

## Figure Design Principles
1. **Dedicated figure(s) per claim inside the parent study:**
   - Attach each claim's own focused visual inside the parent simulation's `--study` (never create a separate `"Make Figures"` study and never share one multi-claim mosaic PNG across multiple distinct claims).
2. **One physical quantity and unit per y-axis:**
   - Never mix two different physical quantities or units on one y-axis or via `twinx()` / `twiny()` / `secondary_yaxis()`.
   - When two coupled observables must be compared over the same sweep axis, stack clean vertical subplots with a shared x-axis (`plt.subplots(2, 1, sharex=True)`).
3. **Plain, self-contained physics labels:**
   - Replace every raw `snake_case` or dotted code identifier (such as `abs_n_01_half`, `f01_GHz`, `num.N_cut`) with clean physics names, LaTeX math symbols, explicit units, and clear denominators/normalizations.
   - Label every plotted curve, control/baseline, threshold, and highlight cleanly in the legend or direct annotations.
4. **Figure-first, complementary captions (zero repetition with claim text):**
   - Write a crisp caption readable alongside the figure alone: (a) open with a short physical title or takeaway when helpful (never *"a plot of y vs. x"*), (b) name in physical words each plotted quantity (axes with units/scale/denominator) and the models, parameters, or conditions compared, (c) explain every non-obvious printed symbol or label on the figure, and (d) key drawn marks (`line`, `band`, `marker`, color) only once when the legend or axes do not already key them.
   - Put physics in the sentences, not the drawing: make physical quantities the subjects (*"excitation probability drops below..."*, not *"the blue curve drops below..."*), use one consistent relation verb (`represents`), never use static-plot time words (`until`/`then`) or code/data filenames, and never copy the claim's `summary` word-for-word.
   - In interactive sessions pass `log_study_run(..., figure_captions={path: "..."})`; in Visual-Polish Mode emit `FIGURE_CAPTIONS_JSON: {path: "..."}` in your final reply so Lemmata persists captions safely into the figure registry and unprotected claims.
5. **Visual inspection before finishing:**
   - Visually inspect every regenerated PNG/SVG to verify there is zero overlapping text, zero clipped axis labels, legible tick/legend typography at card and expanded sizes, and clear contrast.
