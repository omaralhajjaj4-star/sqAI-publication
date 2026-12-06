# Official BIRD evaluation script

`evaluation.py` is copied unchanged from the BIRD authors' repository:
https://github.com/AlibabaResearch/DAMO-ConvAI/blob/dec31ae335d7a5168ee17d5cc40c105e0da66d4e/bird/llm/src/evaluation.py

Licence: MIT (DAMO-ConvAI repository licence).

`evaluation/bird_score.py` imports its `execute_model` function, which
scores one prediction: execution accuracy (EX), 1 if the set of
predicted rows equals the set of gold rows, 0 on error or after the
30 s timeout.
