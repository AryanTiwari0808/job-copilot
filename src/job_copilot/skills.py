"""Known technology names, used by the checker and by the offline demo brain."""

from __future__ import annotations

import re
from functools import cache

# Each group is one skill under its different names.
_ALIASES = [
    ["PostgreSQL", "Postgres"],
    ["Kubernetes", "K8s"],
    ["JavaScript", "JS"],
    ["TypeScript", "TS"],
    ["Golang", "Go"],
    ["AWS", "Amazon Web Services"],
    ["GCP", "Google Cloud", "Google Cloud Platform"],
    ["Azure", "Microsoft Azure"],
    ["Node.js", "NodeJS", "Node"],
    ["React", "React.js", "ReactJS"],
    ["Vue", "Vue.js", "VueJS"],
    ["C#", "CSharp"],
    [".NET", "dotnet"],
    ["MongoDB", "Mongo"],
    ["Elasticsearch", "Elastic Search"],
    ["scikit-learn", "sklearn"],
    ["Kafka", "Apache Kafka"],
    ["Spark", "Apache Spark", "PySpark"],
    ["Airflow", "Apache Airflow"],
    ["Ruby on Rails", "Rails"],
    ["Spring Boot", "Spring"],
    ["Machine learning", "ML"],
    ["CI/CD", "CICD"],
]
_SINGLE = """
Python Java Kotlin Scala Rust Swift C++ PHP Ruby Perl Elixir Haskell MATLAB SQL NoSQL GraphQL gRPC
FastAPI Django Flask Express Next.js Angular Svelte Laravel Tailwind MySQL SQLite Redis Cassandra
DynamoDB Snowflake BigQuery Redshift Databricks dbt RabbitMQ Docker Terraform Ansible Pulumi Helm
Jenkins Prometheus Grafana Datadog Splunk Linux Git pytest Selenium Cypress Playwright PyTorch
TensorFlow Keras pandas NumPy LangChain CrewAI Tableau Looker Excel Figma Salesforce SAP Jira
Hadoop Flink Solidity OpenAI RAG LLM
""".split()

GROUPS: list[list[str]] = _ALIASES + [[s] for s in _SINGLE]
# Ordinary English words (or fragments) unless written exactly this way.
_CASE_SENSITIVE = {
    "Go", "JS", "TS", "ML", "Node", "React", "Vue", "Spring", "Spark", "Rails", "Rust", "Swift",
    "Express", "Flask", "Helm", "Excel", "Ruby", "SAP", "RAG", "Git", "Scala", "Angular", "Looker",
    "Airflow", "Ansible", "Java", "Perl", "Flink",
}  # fmt: skip


@cache
def _pattern(name: str) -> re.Pattern[str]:
    flags = 0 if name in _CASE_SENSITIVE else re.I
    return re.compile(rf"(?<![\w+#.]){re.escape(name)}(?![\w+#]|\.\w)", flags)


def mentions(text: str, name: str) -> bool:
    return bool(_pattern(name).search(text))


def find_skills(text: str) -> list[str]:
    """Main names of the known skills a text mentions, in order of appearance."""
    found = []
    for group in GROUPS:
        hits = [m.start() for name in group if (m := _pattern(name).search(text))]
        if hits:
            found.append((min(hits), group[0]))
    return [name for _, name in sorted(found)]


def same_skill(a: str, b: str) -> bool:
    if a.strip().lower() == b.strip().lower():
        return True
    return any({a.strip().lower(), b.strip().lower()} <= {n.lower() for n in g} for g in GROUPS)
