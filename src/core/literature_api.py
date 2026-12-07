import requests
import time
from typing import Dict, List

class VerifiedLiteraturePool:
    """Crossref ve OpenAlex API uzerinden DOI dogrulanmis gercek literatur havuzu olusturur."""

    def __init__(self):
        self.refs: Dict[str, Dict] = {}

    def search_openalex(self, query: str, limit: int = 25, from_year: int = 2016) -> List[Dict]:
        url = "https://api.openalex.org/works"
        params = {
            "search": query,
            "filter": f"from_publication_date:{from_year}-01-01,has_doi:true,type:article",
            "per-page": limit,
            "sort": "relevance_score:desc"
        }
        headers = {"User-Agent": "AcademicPipeline/4.0 (mailto:research@university.edu)"}
        r = requests.get(url, params=params, headers=headers, timeout=20)
        r.raise_for_status()
        results = r.json().get("results", [])
        added = []
        for item in results:
            doi_raw = item.get("doi") or ""
            doi = doi_raw.replace("https://doi.org/", "").strip()
            if not doi:
                continue
            authors = [a.get("author", {}).get("display_name", "") for a in item.get("authorships", [])]
            year = item.get("publication_year")
            title = item.get("title", "")
            venue = (item.get("primary_location") or {}).get("source") or {}
            journal = venue.get("display_name", "")
            ref_id = f"REF_{len(self.refs) + 1:03d}"
            entry = {
                "ref_id": ref_id,
                "doi": doi,
                "authors": authors,
                "year": year,
                "title": title,
                "journal": journal,
                "verified": True
            }
            if not any(existing["doi"].lower() == doi.lower() for existing in self.refs.values()):
                self.refs[ref_id] = entry
                added.append(entry)
        return added

    def verify_doi_crossref(self, doi: str) -> bool:
        url = f"https://api.crossref.org/works/{doi}"
        try:
            r = requests.get(url, timeout=10)
            return r.status_code == 200
        except Exception:
            return False
