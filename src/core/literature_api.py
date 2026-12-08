import time
from typing import Dict, List
from urllib.parse import quote
import requests


class VerifiedLiteraturePool:
    """Crossref ve OpenAlex API uzerinden DOI dogrulanmis gercek literatur havuzu olusturur."""

    def __init__(self, mailto: str = "sefa.altikat@igdir.edu.tr"):
        self.refs: Dict[str, Dict] = {}
        self.mailto = mailto
        self.headers = {
            "User-Agent": f"AcademicPipeline/4.0 (mailto:{self.mailto})"
        }

    def _has_doi(self, doi: str) -> bool:
        target = doi.strip().lower()
        return any(existing.get("doi", "").strip().lower() == target for existing in self.refs.values())

    def search_openalex(self, query: str, limit: int = 25, from_year: int = 2016) -> List[Dict]:
        url = "https://api.openalex.org/works"
        per_page = max(1, min(int(limit), 100))
        params = {
            "search": query,
            "filter": f"from_publication_date:{from_year}-01-01,has_doi:true",
            "per-page": per_page,
            "sort": "relevance_score:desc",
            "mailto": self.mailto,
        }

        last_err = None
        results = []
        for attempt in range(3):
            try:
                r = requests.get(url, params=params, headers=self.headers, timeout=25)
                if r.status_code in (429, 500, 502, 503, 504):
                    time.sleep(1.5 * (attempt + 1))
                    continue
                r.raise_for_status()
                results = r.json().get("results") or []
                break
            except Exception as exc:
                last_err = exc
                time.sleep(1.0 * (attempt + 1))
        else:
            if last_err:
                raise last_err

        added: List[Dict] = []
        for item in results:
            if not isinstance(item, dict):
                continue
            doi_raw = item.get("doi") or ""
            doi = doi_raw.replace("https://doi.org/", "").replace("http://doi.org/", "").strip()
            if not doi or self._has_doi(doi):
                continue

            authors = []
            for authorship in item.get("authorships") or []:
                author_info = (authorship or {}).get("author") or {}
                name = (author_info.get("display_name") or "").strip()
                if name:
                    authors.append(name)

            primary_loc = item.get("primary_location") or {}
            source_info = primary_loc.get("source") or {}
            journal = (source_info.get("display_name") or "").strip()

            ref_id = f"REF_{len(self.refs) + 1:03d}"
            entry = {
                "ref_id": ref_id,
                "doi": doi,
                "authors": authors,
                "year": item.get("publication_year"),
                "title": (item.get("title") or "").strip(),
                "journal": journal,
                "verified": True,
            }
            self.refs[ref_id] = entry
            added.append(entry)

        return added

    def verify_doi_crossref(self, doi: str) -> bool:
        clean_doi = (doi or "").replace("https://doi.org/", "").replace("http://doi.org/", "").strip()
        if not clean_doi:
            return False
        encoded_doi = quote(clean_doi, safe="")
        url = f"https://api.crossref.org/works/{encoded_doi}"
        for attempt in range(3):
            try:
                r = requests.get(url, headers=self.headers, timeout=12)
                if r.status_code == 200:
                    return True
                if r.status_code == 404:
                    return False
                if r.status_code in (429, 500, 502, 503, 504):
                    time.sleep(1.0 * (attempt + 1))
                    continue
                return False
            except Exception:
                time.sleep(0.8 * (attempt + 1))
        return False
