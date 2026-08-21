import csv
from jobspy import scrape_jobs
from jobspy.util import extract_salary

jobs = scrape_jobs(
    site_name=["indeed", "linkedin", "glassdoor", "google"],
    search_term="AI ML Engineer",
    google_search_term="AI ML Engineer jobs in USA",
    location="United States",
    results_wanted=50,
    hours_old=168,
    country_indeed="USA",
    description_format="markdown",
    verbose=2,
)

fields = [
    "title",
    "company",
    "company_url",
    "job_url",
    "location",
    "is_remote",
    "description",
    "job_type",
    "date_posted",
    "emails",
    # include salary/platform fields so we can format Salary properly
    "interval",
    "min_amount",
    "max_amount",
    "currency",
    "site",
    "job_level",
    "skills",
    "tags",
]

# Keep only the fields we need
available_fields = [field for field in fields if field in jobs.columns]
jobs = jobs[available_fields]

# Map to requested output columns
def _format_salary(row):
    try:
        min_a = row.get("min_amount")
        max_a = row.get("max_amount")
        cur = row.get("currency") or ""
        interval = row.get("interval") or ""
        if min_a and max_a:
            return f"{cur} {int(min_a):,}-{int(max_a):,} ({interval})"
        if min_a:
            return f"{cur} {int(min_a):,} ({interval})"
        return None
    except Exception:
        return None


def _format_salary_from_description(row):
    try:
        desc = row.get("description")
        if not desc:
            return None
        interval, min_a, max_a, cur = extract_salary(desc)
        cur = cur or ""
        if min_a and max_a:
            return f"{cur} {int(min_a):,}-{int(max_a):,} ({interval})"
        if min_a:
            return f"{cur} {int(min_a):,} ({interval})"
        return None
    except Exception:
        return None

out = {}
out["Role"] = jobs["title"] if "title" in jobs.columns else None
out["Location"] = jobs["location"] if "location" in jobs.columns else None
if any(c in jobs.columns for c in ("min_amount", "max_amount", "currency", "interval")):
    salary_series = jobs.apply(_format_salary, axis=1)
    # fallback: parse from description when salary not present
    salary_series = salary_series.fillna(jobs.apply(_format_salary_from_description, axis=1))
    out["Salary"] = salary_series
else:
    out["Salary"] = jobs.apply(_format_salary_from_description, axis=1) if "description" in jobs.columns else None
out["Seniority"] = (
    jobs["job_level"]
    if "job_level" in jobs.columns
    else (jobs["experience_range"] if "experience_range" in jobs.columns else None)
)
out["Platform"] = jobs["site"] if "site" in jobs.columns else None
out["Skills"] = jobs["skills"] if "skills" in jobs.columns else None
# Build Tags from a controlled vocabulary by scanning title/description/skills/job_type
TAG_VOCAB = [
    "Architecture",
    "CRM",
    "Construction",
    "GraphQL",
    "Growth Hacking",
    "JavaScript",
    "Next.js",
    "Node.js",
    "REST API",
    "React",
    "Salesforce",
    "Translation",
    "TypeScript",
    "Warehouse",
]


def _extract_tags(row):
    text_sources = []
    for col in ("title", "description", "skills", "job_type"):
        if col in row and row.get(col):
            text_sources.append(str(row.get(col)))
    hay = " \n ".join(text_sources).lower()
    tags_found = []
    for tag in TAG_VOCAB:
        t = tag.lower()
        # normalize some punctuation variants for tags like next.js, node.js, rest api
        t_norm = t.replace(".", "").replace(" ", " ")
        if t.replace(".", "") in hay or t in hay:
            tags_found.append(tag)
    return ", ".join(tags_found) if tags_found else None

# Prefer any explicit `tags` column, otherwise extract from text
if "tags" in jobs.columns and jobs["tags"].notna().any():
    out["Tags"] = jobs["tags"]
else:
    out["Tags"] = jobs.apply(_extract_tags, axis=1)
out["Created"] = jobs["date_posted"] if "date_posted" in jobs.columns else None

out_df = jobs.copy()
for col, series in out.items():
    out_df[col] = series

selected_cols = ["Role", "Location", "Salary", "Seniority", "Platform", "Skills", "Tags", "Created"]
final_df = out_df[selected_cols]

final_df.to_csv(
    "us_jobs.csv",
    quoting=csv.QUOTE_NONNUMERIC,
    escapechar="\\",
    index=False,
)

print(f"\nFound {len(final_df)} jobs")
print(f"Saved to: us_jobs.csv")
print("\nColumns:")
print(list(final_df.columns))
print("\nFirst 5 jobs:")
print(final_df.head())
