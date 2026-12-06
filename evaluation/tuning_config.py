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

# 25 questions from each of the 6 databases gives 150 in total
QUESTIONS_PER_DB = 25
SEED = 42
