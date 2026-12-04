import os

# Force "no database" before the app is imported so tests never touch a real cluster.
os.environ["MONGODB_URI"] = ""
os.environ["APP_ENV"] = "local"
os.environ["USE_SEED_FALLBACK"] = "true"
