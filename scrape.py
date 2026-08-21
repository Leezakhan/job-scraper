import csv
import re
import time
import requests
import pandas as pd
from datetime import datetime
from jobspy import scrape_jobs
import os
import glob

# ====================== SETTINGS ======================
STATE = "Delaware"
RESULTS_PER_SITE = 15
HOURS_OLD = 168
COUNTRY = "USA"
BATCH_SIZE = 500

OLLAMA_MODEL = "llama3.2:3b"
OLLAMA_URL = "http://localhost:11434/api/generate"

IT_SEARCH_TERMS = [
    "Software Engineer", "Software Developer", "Full Stack Developer", "Frontend Developer",
    "Backend Developer", "Web Developer", "Mobile Developer", "iOS Developer", "Android Developer",
    "Application Developer", "Systems Developer", "Embedded Software Engineer", "Game Developer",
    "Data Scientist", "Data Analyst", "Data Engineer", "Machine Learning Engineer", "AI Engineer",
    "Artificial Intelligence Engineer", "Deep Learning Engineer", "NLP Engineer", "Computer Vision Engineer",
    "MLOps Engineer", "AI Research Scientist", "Research Scientist", "Business Intelligence Analyst",
    "BI Developer", "Analytics Engineer", "Cloud Engineer", "Cloud Architect", "Cloud Developer",
    "Cloud Solutions Architect", "DevOps Engineer", "DevSecOps Engineer", "Site Reliability Engineer",
    "SRE", "Platform Engineer", "Infrastructure Engineer", "Cloud Security Engineer", "Cloud Administrator",
    "Cybersecurity Engineer", "Cybersecurity Analyst", "Information Security Analyst", "Information Security Engineer",
    "Security Engineer", "Security Analyst", "Network Security Engineer", "Application Security Engineer",
    "Cloud Security Architect", "SOC Analyst", "Penetration Tester", "Ethical Hacker", "Security Architect",
    "Cybersecurity Consultant", "Incident Response Analyst", "Threat Intelligence Analyst", "Digital Forensics Analyst",
    "Network Engineer", "Network Administrator", "Network Architect", "Network Analyst", "Systems Network Engineer",
    "Wireless Network Engineer", "Telecommunications Engineer", "IT Support Specialist", "IT Support Engineer",
    "IT Technician", "IT Specialist", "IT Administrator", "IT Systems Administrator", "Systems Administrator",
    "Systems Engineer", "IT Infrastructure Engineer", "Desktop Support Technician", "Help Desk Technician",
    "Technical Support Engineer", "Technical Support Specialist", "Service Desk Analyst", "IT Operations Engineer",
    "IT Operations Manager", "Database Administrator", "Database Engineer", "Database Developer", "SQL Developer",
    "Database Architect", "Data Architect", "Oracle Database Administrator", "SQL Server Administrator",
    "QA Engineer", "QA Analyst", "Quality Assurance Engineer", "Software Test Engineer", "Test Engineer",
    "Automation Test Engineer", "SDET", "Performance Test Engineer", "QA Automation Engineer", "Build Engineer",
    "Release Engineer", "Automation Engineer", "Infrastructure Automation Engineer", "CI/CD Engineer",
    "Kubernetes Engineer", "DevOps Architect", "Solutions Architect", "Technical Architect", "Enterprise Architect",
    "Systems Architect", "Solutions Engineer", "Technical Solutions Engineer", "Systems Analyst",
    "Business Systems Analyst", "IT Business Analyst", "IT Consultant", "Technical Product Manager",
    "IT Product Manager", "Technical Program Manager", "IT Project Manager", "Engineering Manager",
    "IT Manager", "IT Director", "Director of Engineering", "VP of Engineering", "Chief Technology Officer",
    "Generative AI Engineer", "AI Developer", "LLM Engineer", "Prompt Engineer", "AI Solutions Architect",
    "AI Research Engineer", "AI Product Engineer", "Conversational AI Engineer", "RAG Engineer", "AI Agent Engineer",
    "Blockchain Developer", "Blockchain Engineer", "AR/VR Developer", "IoT Engineer", "Robotics Engineer",
    "Firmware Engineer", "Hardware Engineer", "Computer Engineer", "Implementation Engineer"
]

CITIES = [
    "Delaware",
    "Wilmington, DE", "Newark, DE", "Dover, DE", "Middletown, DE", "New Castle, DE", "Bear, DE",
    "Newark, Delaware", "Wilmington, Delaware",
    "Dover", "Wilmington", "Newark", "Middletown", "Smyrna", "Milford", "Seaford",
    "Georgetown", "Elsmere", "New Castle", "Millsboro", "Laurel", "Harrington",
    "Camden", "Clayton", "Lewes", "Milton", "Rehoboth Beach", "Bethany Beach", "Fenwick Island"
]
# ======================================================

SKILL_KEYWORDS = [
    "python", "java", "javascript", "typescript", "c++", "c#", "go", "golang", "rust", "php", "ruby", "kotlin", "swift",
    "react", "angular", "vue", "next.js", "node.js", "django", "flask", "fastapi", "spring", "express",
    "sql", "mysql", "postgresql", "mongodb", "redis", "aws", "azure", "gcp", "docker", "kubernetes",
    "terraform", "jenkins", "machine learning", "pytorch", "tensorflow", "git", "linux", "rest api", "graphql",
    "ci/cd", "ansible", "prometheus", "grafana", "kafka", "spark", "hadoop", "airflow",
    "snowflake", "databricks", "tableau", "power bi", "looker", "selenium", "cypress", "playwright",
    "junit", "pytest", "microservices", "serverless", "lambda", "s3", "ec2", "eks", "aks",
    # soft skills (now allowed)
    "communication", "teamwork", "leadership", "problem solving", "analytical", "collaboration",
    "time management", "adaptability", "critical thinking", "attention to detail", "organization",
    "presentation", "mentoring", "stakeholder management", "agile", "scrum"
]

FINAL_COLUMNS = [
    "company", "role", "platform", "location", "remote",
    "salaryMin", "salaryMax", "seniority", "visaSponsorship",
    "employmentType", "description", "requiredSkills", "tags",
    "sourceLink", "active"
]

def is_valid_location(location: str) -> bool:
    """Keep only jobs that belong to the target state / cities"""
    if not location or pd.isna(location):
        return False

    loc = str(location).lower().strip()

    # Must contain state name or abbreviation
    if "delaware" in loc or ", de" in loc or loc.endswith(" de"):
        return True

    # Or exact / partial match with our city list
    for city in CITIES:
        city_clean = city.lower().replace(", de", "").replace(", delaware", "").strip()
        if city_clean and city_clean in loc:
            return True

    return False

def get_seniority(row):
    level = row.get("job_level")
    if pd.notna(level) and str(level).strip() and str(level).lower() not in ["not applicable", "nan"]:
        return str(level).strip().title()
    title = str(row.get("title", "")).lower()
    if any(x in title for x in ["intern", "internship", "graduate", "entry"]):
        return "Entry level"
    if any(x in title for x in ["junior", "jr ", "associate"]):
        return "Junior"
    if any(x in title for x in ["senior", "sr ", "sr.", "lead", "principal", "staff", "mts"]):
        return "Senior"
    if any(x in title for x in ["manager", "head of", "director", "vp ", "chief"]):
        return "Manager / Director"
    return ""

def extract_skills(description):
    if not description or pd.isna(description):
        return ""
    text = str(description).lower()
    found = []
    for skill in SKILL_KEYWORDS:
        if re.search(r'\b' + re.escape(skill.lower()) + r'\b', text):
            found.append(skill.title() if skill.islower() else skill)
    seen = set()
    unique = [x for x in found if not (x.lower() in seen or seen.add(x.lower()))]
    return ", ".join(unique[:12])

def extract_tags_from_description(description: str) -> list:
    if not description or pd.isna(description):
        return []
    text = str(description).lower()
    found = []
    for skill in SKILL_KEYWORDS:
        if re.search(r'\b' + re.escape(skill.lower()) + r'\b', text):
            tag = skill.title() if skill.islower() else skill
            found.append(tag)

    seen = set()
    unique = []
    for tag in found:
        tag_lower = tag.lower()
        if tag_lower not in seen and len(tag) > 2:
            seen.add(tag_lower)
            unique.append(tag)
    return unique

def clean_tags_list(tags: list) -> list:
    cleaned = []
    seen = set()
    for tag in tags:
        tag_clean = str(tag).strip()
        tag_lower = tag_clean.lower()
        if len(tag_clean) < 2 or tag_lower in seen:
            continue
        seen.add(tag_lower)
        cleaned.append(tag_clean)
    return cleaned

def generate_tags_with_llm(role: str, description: str) -> list:
    short_desc = str(description)[:1100] if description else ""

    prompt = f"""You are an expert recruiter.

Job Title: {role}

Generate relevant tags for this job. Include both technical skills and soft skills.

Rules:
1. Include technical tools, languages, frameworks
2. Include important soft skills if relevant
3. Minimum 8 tags, Maximum 15 tags
4. Do not only repeat the job title
5. Return ONLY a clean comma-separated list

Job Description:
{short_desc}

Tags:"""

    try:
        response = requests.post(
            OLLAMA_URL,
            json={
                "model": OLLAMA_MODEL,
                "prompt": prompt,
                "stream": False,
                "options": {"temperature": 0.25, "num_predict": 100}
            },
            timeout=60
        )
        response.raise_for_status()
        result = response.json().get("response", "").strip()
        result = result.replace("\n", " ").strip()
        if "Tags:" in result:
            result = result.split("Tags:")[-1].strip()
        if ":" in result:
            result = result.split(":")[-1].strip()

        tags = [t.strip() for t in result.split(",") if t.strip()]
        return clean_tags_list(tags)
    except Exception as e:
        print(f"  LLM Error: {e}")
        return []

def get_final_tags(role: str, description: str) -> str:
    """
    1. Always put the exact role name as the first tag
    2. Extract tags from description (technical + soft skills)
    3. If total tags < 7 → use LLM
    """
    tags = []

    # 1. Role name as first tag (exact)
    if role and str(role).strip():
        tags.append(str(role).strip())

    # 2. Tags from description
    desc_tags = extract_tags_from_description(description)
    for t in desc_tags:
        if t.lower() not in [x.lower() for x in tags]:
            tags.append(t)

    # 3. If less than 7 tags → call LLM
    if len(tags) < 7:
        llm_tags = generate_tags_with_llm(role, description)
        for t in llm_tags:
            if t.lower() not in [x.lower() for x in tags]:
                tags.append(t)

    # Keep max 15
    return ", ".join(tags[:15])

def process_batch(batch_jobs, batch_number):
    if not batch_jobs:
        return 0

    print(f"\n{'='*60}")
    print(f"Processing Batch #{batch_number} ({len(batch_jobs)} jobs)")
    print(f"{'='*60}")

    records = []
    for i, row in enumerate(batch_jobs):
        role = str(row.get("title", ""))
        description = row.get("description", "")
        skills = extract_skills(description)

        print(f"  [{i+1}/{len(batch_jobs)}] {role[:55]}...")

        tags = get_final_tags(role, description)

        record = {
            "company": row.get("company", ""),
            "role": role,
            "platform": str(row.get("site", "")).title(),
            "location": row.get("location", ""),
            "remote": row.get("is_remote", False),
            "salaryMin": row.get("min_amount", 0) if pd.notna(row.get("min_amount")) else 0,
            "salaryMax": row.get("max_amount", 0) if pd.notna(row.get("max_amount")) else 0,
            "seniority": get_seniority(row),
            "visaSponsorship": False,
            "employmentType": row.get("job_type", ""),
            "description": description,
            "requiredSkills": skills,
            "tags": tags,
            "sourceLink": row.get("job_url", ""),
            "active": True
        }
        records.append(record)
        time.sleep(0.1)

    result_df = pd.DataFrame(records)[FINAL_COLUMNS]
    output_file = f"{STATE.lower()}_{batch_number}.csv"
    result_df.to_csv(output_file, index=False, quoting=csv.QUOTE_NONNUMERIC)

    print(f"\n✅ Batch #{batch_number} saved → {output_file} ({len(records)} jobs)")
    return len(records)

def load_existing_progress():
    pattern = f"{STATE.lower()}_*.csv"
    existing_files = glob.glob(pattern)

    seen_urls = set()
    max_batch = 0

    if not existing_files:
        print("No existing batch files found. Starting fresh from batch 1.")
        return seen_urls, 1

    print(f"Found {len(existing_files)} existing batch file(s). Loading previous job URLs...")

    for file in existing_files:
        try:
            basename = os.path.basename(file)
            number_part = basename.replace(f"{STATE.lower()}_", "").replace(".csv", "")
            batch_num = int(number_part)
            if batch_num > max_batch:
                max_batch = batch_num

            df = pd.read_csv(file, usecols=["sourceLink"])
            for url in df["sourceLink"].dropna().astype(str):
                url = url.strip()
                if url:
                    seen_urls.add(url)
        except Exception as e:
            print(f"  Warning: Could not read {file} → {e}")

    next_batch = max_batch + 1
    print(f"Loaded {len(seen_urls)} unique job URLs from previous files.")
    print(f"Resuming from batch #{next_batch} → {STATE.lower()}_{next_batch}.csv\n")
    return seen_urls, next_batch

def main():
    seen_urls, batch_number = load_existing_progress()
    current_batch = []
    total_saved = 0

    total_searches = len(IT_SEARCH_TERMS) * len(CITIES)
    print(f"Scraping IT jobs in {STATE}")
    print(f"Total searches: {total_searches}")
    print(f"Batch size: {BATCH_SIZE}")
    print(f"Location filter: Strictly {STATE} + listed cities only")
    print(f"Starting from batch: {batch_number}\n")

    count = 0
    for term in IT_SEARCH_TERMS:
        for city in CITIES:
            count += 1
            print(f"[{count}/{total_searches}] {term} → {city}")

            try:
                jobs = scrape_jobs(
                    site_name=["indeed", "linkedin"],
                    search_term=term,
                    location=city,
                    results_wanted=RESULTS_PER_SITE,
                    hours_old=HOURS_OLD,
                    country_indeed=COUNTRY,
                    linkedin_fetch_description=True,
                )

                if jobs is not None and not jobs.empty:
                    new_count = 0
                    for _, row in jobs.iterrows():
                        job_url = str(row.get("job_url", "")).strip()
                        location = str(row.get("location", ""))

                        # Skip duplicates
                        if not job_url or job_url in seen_urls:
                            continue

                        # Skip jobs outside target state/cities
                        if not is_valid_location(location):
                            continue

                        seen_urls.add(job_url)
                        current_batch.append(row)
                        new_count += 1

                    print(f"   → Found {len(jobs)} | New valid: {new_count} | Batch: {len(current_batch)}")

                    if len(current_batch) >= BATCH_SIZE:
                        saved = process_batch(current_batch[:BATCH_SIZE], batch_number)
                        total_saved += saved
                        current_batch = current_batch[BATCH_SIZE:]
                        batch_number += 1
                else:
                    print("   → No jobs")

            except Exception as e:
                print(f"   → Error: {e}")

            time.sleep(2)

    if current_batch:
        saved = process_batch(current_batch, batch_number)
        total_saved += saved

    print(f"\n{'='*60}")
    print(f"✅ ALL DONE!")
    print(f"Total unique jobs saved: {total_saved}")
    print(f"{'='*60}")

if __name__ == "__main__":
    main()