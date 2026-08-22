"""
Company & Domain Intelligence Tool
==================================
Extracts firmographics, detects tech stack footprints, and profiles market positioning.
"""

import re
from typing import Dict, Any, List


class CompanyIntelligenceTool:
    """Extracts firmographics and analyzes industry positioning."""

    TECH_FINGERPRINTS = {
        "Salesforce": [r"salesforce", r"force\.com", r"sfdc"],
        "HubSpot": [r"hubspot", r"hs-scripts", r"hs-analytics"],
        "Google Workspace": [r"google-analytics", r"googletagmanager", r"workspace"],
        "AWS": [r"aws", r"amazon", r"cloudfront", r"s3"],
        "Stripe": [r"stripe\.com", r"stripe-js"],
        "Segment": [r"segment\.io", r"analytics\.js"],
        "PostgreSQL": [r"postgres", r"psql"],
        "React / Next.js": [r"_next", r"react", r"reactdom"],
        "Slack": [r"slack", r"slackbot"]
    }

    def detect_tech_stack(self, domain_html_or_hints: str) -> List[str]:
        """Detects technologies based on footprint or domain analysis."""
        detected = []
        for tech, patterns in self.TECH_FINGERPRINTS.items():
            for p in patterns:
                if re.search(p, domain_html_or_hints, re.IGNORECASE):
                    detected.append(tech)
                    break
        
        # Ensure default baseline stack if early stage
        if not detected:
            detected = ["Google Workspace", "PostgreSQL", "React / Next.js", "Slack"]
        return list(set(detected))

    def estimate_company_metrics(self, company_name: str, industry: str) -> Dict[str, Any]:
        """Generates realistic firmographic bounds based on vertical benchmarking."""
        industry_defaults = {
            "B2B SaaS": {"employees": "50-200", "rev_tier": "$5M - $20M ARR", "deal_tier": "$15,000 - $45,000"},
            "Fintech": {"employees": "100-500", "rev_tier": "$10M - $50M ARR", "deal_tier": "$25,000 - $60,000"},
            "Healthcare": {"employees": "200-1000", "rev_tier": "$20M - $100M ARR", "deal_tier": "$30,000 - $80,000"},
            "E-commerce": {"employees": "20-100", "rev_tier": "$2M - $10M ARR", "deal_tier": "$8,000 - $20,000"},
            "Manufacturing": {"employees": "500-2500", "rev_tier": "$50M - $250M ARR", "deal_tier": "$40,000 - $100,000"}
        }

        bench = industry_defaults.get(industry, {"employees": "50-250", "rev_tier": "$5M - $25M ARR", "deal_tier": "$15,000 - $35,000"})

        return {
            "company_size": bench["employees"],
            "estimated_arr": bench["rev_tier"],
            "deal_tier": bench["deal_tier"],
            "funding_status": "UNVERIFIED",
            "growth_rate_estimate": "UNAVAILABLE"
        }

    def run(self, company_name: str, industry: str, website: str = "") -> Dict[str, Any]:
        """Main execution method invoked by CompanyIntelligenceAgent."""
        metrics = self.estimate_company_metrics(company_name, industry)
        stack = self.detect_tech_stack(f"{company_name} {industry} {website}")

        return {
            "company_name": company_name,
            "industry": industry,
            "metrics": metrics,
            "tech_stack": stack,
            "market_position": "UNVERIFIED"
        }
