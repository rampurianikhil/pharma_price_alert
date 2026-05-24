"""
Discovers potential buyers (pharma companies globally that make antibiotic
formulations) using the openFDA Drug Applications API — free, no key needed.

Logic: companies with FDA-approved antibiotic formulations are proven buyers
of the APIs those drugs contain. They are Siddharth Global's best leads.
"""
import time
from dataclasses import dataclass, field
from datetime import datetime
from typing import List

import requests

from config import ANTIBIOTIC_SEARCH_TERMS

_FDA_BASE = "https://api.fda.gov/drug/drugsfda.json"


@dataclass
class BuyerLead:
    company_name: str
    drug_name: str
    active_ingredient: str
    application_number: str
    approval_date: str
    country: str = "USA"
    source: str = "FDA Orange Book"


def fetch_antibiotic_leads(max_per_term: int = 20) -> List[BuyerLead]:
    """
    Queries FDA drug applications for each antibiotic search term.
    Returns a deduplicated list of BuyerLead objects.
    """
    leads: List[BuyerLead] = []
    seen_apps: set = set()

    for term in ANTIBIOTIC_SEARCH_TERMS:
        try:
            params = {
                "search": f'products.active_ingredients.name:"{term}"',
                "limit":  max_per_term,
            }
            resp = requests.get(_FDA_BASE, params=params, timeout=15)
            if resp.status_code == 404:
                continue  # no results for this term
            resp.raise_for_status()
            data = resp.json()

            for result in data.get("results", []):
                app_no = result.get("application_number", "")
                if app_no in seen_apps:
                    continue
                seen_apps.add(app_no)

                sponsor = result.get("sponsor_name", "Unknown")
                products = result.get("products", [{}])
                drug_name = products[0].get("brand_name", "") if products else ""
                approval_date = ""
                for sub in result.get("submissions", []):
                    if sub.get("submission_status") == "AP":
                        approval_date = sub.get("submission_status_date", "")
                        break

                leads.append(BuyerLead(
                    company_name=sponsor,
                    drug_name=drug_name,
                    active_ingredient=term.title(),
                    application_number=app_no,
                    approval_date=approval_date[:10] if approval_date else "",
                    country="USA",
                    source="FDA Drug Applications",
                ))

            print(f"  [fda_leads] '{term}': {len(data.get('results', []))} leads")
            time.sleep(0.5)

        except Exception as exc:
            print(f"  [fda_leads] '{term}' error: {exc}")

    # Deduplicate by company name + ingredient
    unique: dict = {}
    for lead in leads:
        key = f"{lead.company_name.lower()}|{lead.active_ingredient.lower()}"
        if key not in unique:
            unique[key] = lead

    result_list = sorted(unique.values(), key=lambda x: x.company_name)
    print(f"  [fda_leads] Total unique leads: {len(result_list)}")
    return result_list


def leads_to_csv(leads: List[BuyerLead], path: str):
    import csv
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=[
            "company_name", "drug_name", "active_ingredient",
            "application_number", "approval_date", "country", "source",
        ])
        writer.writeheader()
        for lead in leads:
            writer.writerow(lead.__dict__)
    print(f"  [fda_leads] CSV saved: {path}")
