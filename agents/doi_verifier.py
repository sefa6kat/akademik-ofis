"""
Gercek Literatur Tarama ve Crossref DOI Dogrulama Modulu
- Excel kalibrasyonundan ONCE literaturu tarar (OpenAlex + Crossref)
- Ozetleri (abstract snippet) cikarir ki Literatur Kalibrasyon Ajani beklenen ampirik araliklari gorsun
"""
import re
import logging
from typing import List, Dict, Any, Tuple

from agents.http_client import ResilientHTTPClient

logger = logging.getLogger("Workstation.DOIVerifier")


class RealLiteratureAndDOIVerifier:
    def __init__(self, http_client: ResilientHTTPClient):
        self.http = http_client

    def harvest_verified_literature(self, queries: List[str], target_count: int = 34) -> List[Dict[str, Any]]:
        verified_by_doi: Dict[str, Dict[str, Any]] = {}

        for q in queries:
            if len(verified_by_doi) >= target_count:
                break
            try:
                oa_params = {
                    "search": q,
                    "filter": "has_doi:true,type:article,from_publication_date:2015-01-01",
                    "sort": "cited_by_count:desc",
                    "per-page": 20
                }
                oa_data = self.http.get_json("https://api.openalex.org/works", params=oa_params)
                for w in oa_data.get("results", []):
                    doi_raw = (w.get("doi") or "").replace("https://doi.org/", "").strip().lower()
                    if not doi_raw or doi_raw in verified_by_doi:
                        continue
                    rec = self._parse_openalex_work(w, doi_raw)
                    if rec:
                        verified_by_doi[doi_raw] = rec
            except Exception as exc:
                logger.warning(f"OpenAlex sorgu uyarisi ({q}): {exc}")

            if len(verified_by_doi) < target_count:
                try:
                    cr_params = {
                        "query": q,
                        "filter": "type:journal-article,from-pub-date:2015",
                        "rows": 15
                    }
                    cr_data = self.http.get_json("https://api.crossref.org/works", params=cr_params)
                    for item in cr_data.get("message", {}).get("items", []):
                        doi_raw = (item.get("DOI") or "").strip().lower()
                        if not doi_raw or doi_raw in verified_by_doi:
                            continue
                        rec = self._parse_crossref_item(item, doi_raw)
                        if rec:
                            verified_by_doi[doi_raw] = rec
                except Exception as exc:
                    logger.warning(f"Crossref sorgu uyarisi ({q}): {exc}")

        results = list(verified_by_doi.values())[:target_count]
        used_cite_strings = {}
        for idx, ref in enumerate(results, start=1):
            base_cite = ref["in_text_base"]
            if base_cite in used_cite_strings:
                suffix = chr(ord("a") + used_cite_strings[base_cite])
                used_cite_strings[base_cite] += 1
                ref["year_display"] = f"{ref['year']}{suffix}"
                ref["in_text"] = base_cite.replace(str(ref["year"]), ref["year_display"])
            else:
                used_cite_strings[base_cite] = 1
                ref["year_display"] = str(ref["year"])
                ref["in_text"] = base_cite
            ref["ref_id"] = f"REF{idx:02d}"
            ref["formatted_apa"] = self._format_apa_reference(ref)

        logger.info(f"Toplam {len(results)} adet gercek DOI dogrulamali makale havuza alindi.")
        return results

    def reconcile_citations_in_sections(
        self, sections: Dict[str, str], reference_pool: List[Dict[str, Any]]
    ) -> Tuple[Dict[str, str], List[Dict[str, Any]]]:
        ref_map = {r["ref_id"]: r for r in reference_pool}
        cited_ids = set()

        def _replacer(match):
            raw_inside = match.group(1)
            tokens = [t.strip() for t in re.split(r"[;,]", raw_inside) if t.strip() in ref_map]
            if not tokens:
                return ""
            for t in tokens:
                cited_ids.add(t)
            inner = "; ".join(ref_map[t]["in_text"].strip("()") for t in tokens)
            return f"({inner})"

        cleaned_sections: Dict[str, str] = {}
        for sec_name, text in sections.items():
            updated = re.sub(r"\[((?:REF\d{2}[\s;,]*)+)\]", _replacer, text)
            cleaned_sections[sec_name] = updated

        cited_refs = [ref_map[rid] for rid in cited_ids if rid in ref_map]
        cited_refs.sort(key=lambda x: (x["first_author_surname"].lower(), x["year_display"]))
        return cleaned_sections, cited_refs

    def _reconstruct_inverted_abstract(self, inv_idx: Any) -> str:
        if not isinstance(inv_idx, dict) or not inv_idx:
            return ""
        pos_map = {}
        for word, positions in inv_idx.items():
            for p in positions:
                pos_map[p] = word
        words = [pos_map[k] for k in sorted(pos_map.keys())[:90]]
        return " ".join(words)

    def _parse_openalex_work(self, w: Dict[str, Any], doi_raw: str) -> Dict[str, Any]:
        title = (w.get("display_name") or "").strip()
        year = w.get("publication_year")
        journal = ((w.get("primary_location") or {}).get("source") or {}).get("display_name") or ""
        authorships = w.get("authorships") or []
        if not title or not year or not journal or not authorships:
            return {}

        authors_parsed = []
        for a in authorships[:8]:
            raw_name = ((a.get("author") or {}).get("display_name") or "").strip()
            if raw_name:
                parts = raw_name.split()
                surname = parts[-1]
                initials = "".join(f"{p[0]}." for p in parts[:-1] if p)
                authors_parsed.append((surname, initials))
        if not authors_parsed:
            return {}

        biblio = w.get("biblio") or {}
        abstract_snippet = self._reconstruct_inverted_abstract(w.get("abstract_inverted_index"))
        return self._build_ref_dict(
            authors_parsed=authors_parsed,
            year=int(year),
            title=title,
            journal=journal,
            volume=biblio.get("volume") or "",
            issue=biblio.get("issue") or "",
            first_page=biblio.get("first_page") or "",
            last_page=biblio.get("last_page") or "",
            doi=doi_raw,
            cited_by=int(w.get("cited_by_count") or 0),
            abstract_snippet=abstract_snippet
        )

    def _parse_crossref_item(self, item: Dict[str, Any], doi_raw: str) -> Dict[str, Any]:
        titles = item.get("title") or []
        containers = item.get("container-title") or []
        authors = item.get("author") or []
        issued = (item.get("issued") or {}).get("date-parts") or [[None]]
        year = issued[0][0] if issued and issued[0] else None
        if not titles or not containers or not authors or not year:
            return {}

        authors_parsed = []
        for a in authors[:8]:
            family = (a.get("family") or "").strip()
            given = (a.get("given") or "").strip()
            if family:
                initials = "".join(f"{p[0]}." for p in given.split() if p)
                authors_parsed.append((family, initials))
        if not authors_parsed:
            return {}

        page_str = item.get("page") or ""
        p_parts = page_str.split("-")
        abs_raw = re.sub(r"<[^>]+>", " ", item.get("abstract") or "").strip()[:500]
        return self._build_ref_dict(
            authors_parsed=authors_parsed,
            year=int(year),
            title=re.sub(r"<[^>]+>", "", titles[0]).strip(),
            journal=containers[0].strip(),
            volume=str(item.get("volume") or ""),
            issue=str(item.get("issue") or ""),
            first_page=p_parts[0] if p_parts else "",
            last_page=p_parts[1] if len(p_parts) > 1 else "",
            doi=doi_raw,
            cited_by=int(item.get("is-referenced-by-count") or 0),
            abstract_snippet=abs_raw
        )

    def _build_ref_dict(
        self, authors_parsed, year: int, title: str, journal: str,
        volume: str, issue: str, first_page: str, last_page: str, doi: str,
        cited_by: int, abstract_snippet: str = ""
    ) -> Dict[str, Any]:
        s0 = authors_parsed[0][0]
        if len(authors_parsed) == 1:
            in_text = f"({s0}, {year})"
        elif len(authors_parsed) == 2:
            in_text = f"({s0} & {authors_parsed[1][0]}, {year})"
        else:
            in_text = f"({s0} et al., {year})"

        return {
            "authors_parsed": authors_parsed,
            "first_author_surname": s0,
            "year": year,
            "title": title,
            "journal": journal,
            "volume": volume,
            "issue": issue,
            "first_page": first_page,
            "last_page": last_page,
            "doi": doi,
            "cited_by": cited_by,
            "in_text_base": in_text,
            "abstract_snippet": abstract_snippet
        }

    def _format_apa_reference(self, ref: Dict[str, Any]) -> str:
        ap = ref["authors_parsed"]
        if len(ap) == 1:
            auth_str = f"{ap[0][0]}, {ap[0][1]}"
        else:
            formatted = [f"{s}, {ini}" for s, ini in ap]
            auth_str = ", ".join(formatted[:-1]) + f", & {formatted[-1]}"

        vol_part = f", {ref['volume']}" if ref["volume"] else ""
        iss_part = f"({ref['issue']})" if ref["issue"] else ""
        if ref["first_page"] and ref["last_page"]:
            pg_part = f", {ref['first_page']}-{ref['last_page']}"
        elif ref["first_page"]:
            pg_part = f", {ref['first_page']}"
        else:
            pg_part = ""

        return (
            f"{auth_str} ({ref['year_display']}). {ref['title']}. "
            f"{ref['journal']}{vol_part}{iss_part}{pg_part}. https://doi.org/{ref['doi']}"
        )
