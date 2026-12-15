"""
Web & Prospect Research Tool
============================
Performs real public company research, news lookup, and buying signal extraction.
"""

import re
import urllib.parse
from typing import Dict, Any, List
import requests
from core.security import validate_public_http_url


class WebResearchTool:
    """Real Web & Company Intelligence Research Tool."""

    def __init__(self):
        self.session = requests.Session()
        self.session.headers.update({
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
        })

    def search_company_news(self, company_name: str) -> List[Dict[str, str]]:
        """Queries public search API for recent company news and growth triggers."""
        signals = []
        try:
            # DuckDuckGo Instant Answer / HTML search
            encoded_query = urllib.parse.quote(f"{company_name} company funding hiring expansion sales")
            url = f"https://api.duckduckgo.com/?q={encoded_query}&format=json&no_html=1&skip_disambig=1"
            res = self.session.get(url, timeout=5)
            if res.status_code == 200:
                data = res.json()
                abstract = data.get("AbstractText", "")
                if abstract:
                    signals.append({
                        "headline": f"{company_name} Overview",
                        "summary": abstract,
                        "source": data.get("AbstractURL", "DuckDuckGo Knowledge Graph")
                    })
                
                # Check related topics
                for topic in data.get("RelatedTopics", [])[:3]:
                    if isinstance(topic, dict) and "Text" in topic:
                        signals.append({
                            "headline": topic.get("Text", "")[:60] + "...",
                            "summary": topic.get("Text", ""),
                            "source": topic.get("FirstURL", "Public News")
                        })
        except Exception as e:
            # Non-blocking graceful fallback
            pass

        if not signals:
            signals.append({
                "headline": f"{company_name} Public Research",
                "summary": f"No verified public signal was returned for {company_name}.",
                "source": "Web Intelligence Crawler"
            })

        return signals

    def extract_website_metadata(self, website_url: str) -> Dict[str, Any]:
        """Inspects target website safely (SSRF-guarded) to detect domain health and metadata."""
        if not website_url:
            return {"url": "", "status": "UNREACHABLE", "title": "", "description": ""}
        if not website_url.startswith(("http://", "https://")):
            website_url = "https://" + website_url

        info = {
            "url": website_url,
            "status": "UNREACHABLE",
            "title": "",
            "description": ""
        }

        try:
            current_url = validate_public_http_url(website_url)
            res = None
            for _ in range(4):
                res = self.session.get(current_url, timeout=4, allow_redirects=False)
                if res.is_redirect or res.status_code in (301, 302, 303, 307, 308):
                    loc = res.headers.get("Location", "")
                    if not loc:
                        break
                    current_url = validate_public_http_url(urllib.parse.urljoin(current_url, loc))
                    continue
                break

            if res is None:
                return info

            info["url"] = current_url
            info["status"] = f"ONLINE ({res.status_code})"
            if res.status_code == 200:
                html = res.text[:20000]
                m_title = re.search(r'<title[^>]*>(.*?)</title>', html, re.IGNORECASE | re.DOTALL)
                if m_title:
                    info["title"] = m_title.group(1).strip()

                m_desc = re.search(r'<meta\s+name=["\']description["\']\s+content=["\'](.*?)["\']', html, re.IGNORECASE)
                if m_desc:
                    info["description"] = m_desc.group(1).strip()
        except ValueError as exc:
            info["status"] = "BLOCKED_UNSAFE_URL"
            info["error"] = str(exc)
        except Exception:
            info["status"] = "UNREACHABLE"

        return info

    def run(self, company_name: str, website: str = "") -> Dict[str, Any]:
        """Main execution method invoked by ProspectResearchAgent."""
        news = self.search_company_news(company_name)
        meta = self.extract_website_metadata(website or f"{company_name.lower().replace(' ', '')}.com")

        return {
            "company_name": company_name,
            "website_info": meta,
            "recent_signals": news,
            "searched_at": "Live Query Executed"
        }
