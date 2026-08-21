import csv
from jobspy import scrape_jobs

jobs = scrape_jobs(
    site_name=["indeed", "linkedin", "google"],
    search_term="AI ML Engineer",
    google_search_term="AI ML Engineer jobs in USA",
    location="United States",
    results_wanted=50,
    hours_old=168,
    country_indeed="USA",
)

print(f"Found {len(jobs)} jobs")
print(jobs.head())

jobs.to_csv(
    "jobs.csv",
    quoting=csv.QUOTE_NONNUMERIC,
    escapechar="\\",
    index=False,
)

print("Saved to jobs.csv")

