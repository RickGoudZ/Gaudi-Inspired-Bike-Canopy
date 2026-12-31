# Rules for a builder agent

1. Read `BUILD.md` (your section and the shared parts), `ctx.py`, and `loop/lessons.md`. Lessons are mistakes others already made.
2. You own only the script named in your task. Never edit `BUILD.md`, `ctx.py`, `check.py`, `done.json` or another builder's script. Never write in R01, R04, R05 or R06. No commits, no installs, no internet.
3. Get the first bay right before the whole roof: give your script a `--bay` option that builds only panels C008 C015 C016 F010 F029 F030, and run `check.py --bay <your checks>`. A `--bay` run writes the same out file, so always finish with a full run.
4. Then build everything and run your checks without `--bay`.
5. Fix causes, not symptoms. No exception lists of panel names unless a rule cannot cover the case; explain each one in a comment.
6. Keep scripts short and readable, in the style of `ctx.py`. A full run should take about a minute at most.
7. Temporary scripts go in `loop/tmp/<your script name>/`.
8. Stop when your checks pass, or after 8 rounds of build and check. Do not weaken or work around a check. If a check looks wrong, say why with numbers.
9. Report in at most 200 words: result of each of your checks (copy the PASS/FAIL lines), what is still wrong, and `LESSON:` lines for things the next builder should know.
