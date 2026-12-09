# Official BIRD evaluation script

`evaluation.py` is copied unchanged from the BIRD authors' repository:
https://github.com/AlibabaResearch/DAMO-ConvAI/blob/dec31ae335d7a5168ee17d5cc40c105e0da66d4e/bird/llm/src/evaluation.py

Licence: MIT (DAMO-ConvAI repository licence).

`evaluation/bird_score.py` imports its `execute_model` function, which
scores one prediction: execution accuracy (EX), 1 if the set of
predicted rows equals the set of gold rows, 0 on error or after the
30 s timeout.

## Soft F1

`soft_f1.py` holds the `calculate_row_match` and `calculate_f1_score`
functions copied unchanged from the BIRD Mini-Dev repository:
https://github.com/bird-bench/mini_dev/blob/1c49a375e76c471e218564da3f4617513d33e371/evaluation/evaluation_f1.py

Licence: CC BY-SA 4.0 (mini_dev repository licence).

Soft F1 gives partial credit: it compares the predicted and gold results
cell by cell, row by row, ignoring column order, and returns an F1 score
from 0 to 1. The BIRD authors describe it as a beta metric made for
Mini-Dev; here it is used on train questions as the partial-credit
companion to EX. `tests/tuning/baseline/build_dataset.py` scores a failed query as 0,
as the official script does.
