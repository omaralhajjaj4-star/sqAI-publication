"""Fixed settings for the BIRD train tuning set.

The six databases are the first ones stored in the official
train_databases.zip (archive order), skipping craftbeer, which has only
5 cleaned questions. Everything after olympics sits behind
language_corpus, a text database that costs over 2 GB to stream past,
so these six can be fetched for about 110 MB instead of 8.9 GB.
Train and dev databases do not overlap, so none of these appear in dev.
"""

TUNING_DBS = [
    "european_football_1",
    "sales_in_weather",
    "soccer_2016",
    "restaurant",
    "movie",
    "olympics",
]

# 300 questions in total: 200 to tune on, 100 held out as a check
POOL_SIZE = 300
HELDOUT_EVERY = 3
SEED = 42
