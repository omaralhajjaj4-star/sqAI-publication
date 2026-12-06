# Fixed settings for the train tuning set. The six databases come first in
# train.zip (craftbeer skipped, only 5 clean questions), so they cost ~110 MB.


# None of these databases appear in dev.
tuning_dbs = [
    "european_football_1",
    "sales_in_weather",
    "soccer_2016",
    "restaurant",
    "movie",
    "olympics",
]

# 300 questions in all: 200 to tune on (3 become prompt examples) and 100
# held back as a check.
pool_size = 300
heldout_every = 3
seed = 42
