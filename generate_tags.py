import csv
import re
import time
import requests
import pandas as pd
from datetime import datetime
import os

# ====================== SETTINGS ======================
INPUT_CSV = "connecticut_jobs_raw.csv"               # Your existing CSV without tags
OUTPUT_CSV = "connecticut_it_jobs_with_tags.csv"     # Output file with tags

OLLAMA_MODEL = "llama3.2:3b"
OLLAMA_URL = "http://localhost:11434/api/generate"
# ======================================================

SKILL_KEYWORDS = [
    "python", "java", "javascript", "typescript", "c++", "c#", "go", "golang", "rust", "php", "ruby", "kotlin", "swift",
    "react", "angular", "vue", "next.js", "node.js", "django", "flask", "fastapi", "spring", "express",
    "sql", "mysql", "postgresql", "mongodb", "redis", "aws", "azure", "gcp", "docker", "kubernetes",
    "terraform", "jenkins", "machine learning", "pytorch", "tensorflow", "git", "linux", "rest api", "graphql",
    "ci/cd", "ansible", "prometheus", "grafana", "kafka", "spark", "hadoop", "airflow",
    "snowflake", "databricks", "tableau", "power bi", "looker", "selenium", "cypress", "playwright",
    "junit", "pytest", "microservices", "serverless", "lambda", "s3", "ec2", "eks", "aks",
    "fastapi", "flask", "spring boot", "hibernate", "kafka", "rabbitmq", "redis", "elasticsearch",
    "terraform", "ansible", "puppet", "chef", "jenkins", "github actions", "gitlab ci", "circleci",
    "prometheus", "grafana", "datadog", "new relic", "splunk", "elk", "kubernetes", "docker swarm",
    "opencv", "nlp", "transformers", "huggingface", "langchain", "llamaindex", "rag", "llm"
]

BLACKLIST = {
    "cashier", "pos", "payment processing", "cash handling", "customer service",
    "customer support", "retail", "self-checkout", "inventory", "staff management",
    "communication", "teamwork", "multitasking", "time management", "problem solving",
    "adaptability", "leadership", "collaboration", "interpersonal", "organizational"
}

FINAL_COLUMNS = [
    "company", "role", "platform", "location", "remote",
    "salaryMin", "salaryMax", "seniority", "visaSponsorship",
    "employmentType", "description", "requiredSkills", "tags",
    "sourceLink", "active"
]

def extract_tags_from_description(description: str, role: str) -> list:
    if not description or pd.isna(description):
        return []

    text = str(description).lower()
    role_lower = str(role).lower()
    found = []

    for skill in SKILL_KEYWORDS:
        if re.search(r'\b' + re.escape(skill.lower()) + r'\b', text):
            tag = skill.title() if skill.islower() else skill
            found.append(tag)

    # Clean
    seen = set()
    unique = []
    for tag in found:
        tag_lower = tag.lower()
        if (tag_lower not in seen and
            tag_lower not in BLACKLIST and
            tag_lower != role_lower and
            role_lower not in tag_lower and
            len(tag) > 2):
            seen.add(tag_lower)
            unique.append(tag)

    return unique[:12]

def clean_tags(raw_tags: str, role: str) -> str:
    if not raw_tags:
        return ""

    raw_tags = re.sub(r'[\*\•\-\d\.]', ' ', str(raw_tags))
    raw_tags = re.sub(r'\s+', ' ', raw_tags)

    tags = [t.strip() for t in raw_tags.split(",") if t.strip()]
    cleaned = []
    seen = set()
    role_lower = str(role).lower()

    for tag in tags:
        tag_clean = tag.strip()
        tag_lower = tag_clean.lower()

        if (len(tag_clean) < 3 or
            tag_lower in BLACKLIST or
            tag_lower in seen or
            tag_lower == role_lower or
            role_lower in tag_lower):
            continue

        seen.add(tag_lower)
        cleaned.append(tag_clean)

    return ", ".join(cleaned[:10])

def generate_tags_with_llm(description: str, role: str) -> str:
    if not description or pd.isna(description):
        return ""

    short_desc = str(description)[:1200]

    # Much stricter prompt
    prompt = f"""You are an expert technical recruiter.

Job Title: {role}

From the job description below, extract ONLY highly relevant technical skills and tools that are directly related to the job title "{role}".

Strict Rules:
1. Tags must be technical (languages, frameworks, tools, platforms, libraries)
2. Every tag must make sense for a "{role}"
3. Do NOT include soft skills
4. Do NOT repeat the job title
5. Maximum 8-10 tags
6. Return ONLY a clean comma-separated list
7. No explanations, no numbering, no extra text

Job Description:
{short_desc}

Relevant Technical Tags:"""

    try:
        response = requests.post(
            OLLAMA_URL,
            json={
                "model": OLLAMA_MODEL,
                "prompt": prompt,
                "stream": False,
                "options": {
                    "temperature": 0.15,
                    "num_predict": 80
                }
            },
            timeout=60
        )
        response.raise_for_status()
        result = response.json().get("response", "").strip()

        # Clean response
        result = result.replace("\n", " ").strip()
        if "Tags:" in result:
            result = result.split("Tags:")[-1].strip()
        if ":" in result:
            result = result.split(":")[-1].strip()

        return clean_tags(result, role)

    except Exception as e:
        print(f"  LLM Error: {e}")
        return ""

def get_final_tags(description: str, role: str) -> str:
    """
    Hybrid logic with stricter role matching:
    1. Try extracting from description
    2. If >= 6 good tags → use them
    3. Otherwise force LLM with strong role context
    """
    extracted = extract_tags_from_description(description, role)

    if len(extracted) >= 6:
        return ", ".join(extracted[:9])
    else:
        return generate_tags_with_llm(description, role)

def main():
    if not os.path.exists(INPUT_CSV):
        print(f"❌ File not found: {INPUT_CSV}")
        return

    print(f"Reading existing CSV → {INPUT_CSV}")
    df = pd.read_csv(INPUT_CSV)
    print(f"Total rows found: {len(df)}\n")

    # Create output file with headers
    if not os.path.exists(OUTPUT_CSV):
        pd.DataFrame(columns=FINAL_COLUMNS).to_csv(OUTPUT_CSV, index=False, quoting=csv.QUOTE_NONNUMERIC)
        print(f"Created output file → {OUTPUT_CSV}\n")

    print("Generating meaningful Tags (strictly related to Role)...\n")

    for i, row in df.iterrows():
        role = str(row.get("role", row.get("title", "")))
        description = row.get("description", "")

        print(f"[{i+1}/{len(df)}] {role[:65]}...")

        tags = get_final_tags(description, role)

        record = {
            "company": row.get("company", ""),
            "role": role,
            "platform": row.get("platform", ""),
            "location": row.get("location", ""),
            "remote": row.get("remote", False),
            "salaryMin": row.get("salaryMin", 0),
            "salaryMax": row.get("salaryMax", 0),
            "seniority": row.get("seniority", ""),
            "visaSponsorship": row.get("visaSponsorship", False),
            "employmentType": row.get("employmentType", ""),
            "description": description,
            "requiredSkills": row.get("requiredSkills", ""),
            "tags": tags,
            "sourceLink": row.get("sourceLink", ""),
            "active": row.get("active", True)
        }

        # Live append
        pd.DataFrame([record])[FINAL_COLUMNS].to_csv(
            OUTPUT_CSV,
            mode="a",
            header=False,
            index=False,
            quoting=csv.QUOTE_NONNUMERIC
        )

        time.sleep(0.12)

    print(f"\n✅ Done!")
    print(f"File with meaningful tags → {OUTPUT_CSV}")

if __name__ == "__main__":
    main()