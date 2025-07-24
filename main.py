import requests
import re
from bs4 import BeautifulSoup
from openai import OpenAI
import os

client = OpenAI(api_key=os.environ["OPENAI_API_KEY"])

HEADERS = {
    "User-Agent": "Anas EARNALYZER tool - Contact: anas@example.com"
}

def cik_lookup(ticker):
    print(f"Looking up CIK for ticker: {ticker}")
    url = f"https://www.sec.gov/files/company_tickers.json"
    r = requests.get(url, headers=HEADERS)
    r.raise_for_status()
    companies = r.json()

    for c in companies.values():
        if c['ticker'].lower() == ticker.lower():
            cik = str(c['cik_str']).zfill(10)
            print(f"Found CIK: {cik}")
            return cik
    raise ValueError("CIK not found")

def get_filings(cik):
    print(f"Fetching filings for CIK: {cik}")
    url = f"https://data.sec.gov/submissions/CIK{cik}.json"
    r = requests.get(url, headers=HEADERS)
    r.raise_for_status()
    data = r.json()
    filings = data["filings"]["recent"]

    filtered = []
    for i, form in enumerate(filings["form"]):
        if form in ["10-K", "10-Q"]:
            accession = filings["accessionNumber"][i].replace("-", "")
            date = filings["filingDate"][i]
            filtered.append({
                "type": form,
                "date": date,
                "accession": accession
            })
    print(f"Found {len(filtered)} relevant reports")
    return filtered

def choose_report(reports):
    for i, r in enumerate(reports):
        print(f"[{i}] {r['type']} - {r['date']}")
    idx = int(input("Choose report number to analyze: "))
    print(f"User chose: {reports[idx]['type']} - {reports[idx]['date']}")
    return reports[idx]

def extract_report_html(cik, accession):
    print("Fetching filing index and extracting earnings content...")
    
    filing_url = f"https://data.sec.gov/api/xbrl/companyconcept/CIK{cik}/us-gaap/NetIncomeLoss.json"
    print(f"[DEBUG] Trying fallback SEC Filing Detail JSON (if HTML unavailable): {filing_url}")

    # Construct accurate base folder path
    base = f"https://www.sec.gov/Archives/edgar/data/{int(cik)}/{accession}"

    # Try standard document file
    possible_docs = [
        f"{base}/Financial_Report.xlsx",
        f"{base}/Financial_Report.pdf",
        f"{base}/{accession}.txt",
        f"{base}/{accession}.htm",
        f"{base}/{accession}-index.html"
    ]

    # Also attempt index fetch and find links from there
    index_url = f"{base}-index.htm"
    try:
        r = requests.get(index_url, headers=HEADERS)
        r.raise_for_status()
        soup = BeautifulSoup(r.text, "html.parser")
        doc_links = [a["href"] for a in soup.find_all("a", href=True)
                     if accession in a["href"] and a["href"].endswith(".htm")]

        if doc_links:
            final_url = "https://www.sec.gov" + doc_links[0]
            print(f"[DEBUG] Downloading document from: {final_url}")
            r = requests.get(final_url, headers=HEADERS)
            r.raise_for_status()
            return r.text
    except Exception as e:
        print(f"[WARN] Index fetch failed or document not found in index: {e}")

    # Try fallback direct guesses
    for url in possible_docs:
        try:
            r = requests.get(url, headers=HEADERS)
            if r.status_code == 200:
                print(f"[DEBUG] Downloaded fallback doc from: {url}")
                return r.text
        except:
            continue

    print("[ERROR] Could not retrieve earnings report HTML.")
    return None


def analyze_with_gpt(html):
    print("Sending to GPT-4o...")
    prompt = f"""
You're a financial analysis AI. Summarize the key metrics from this earnings report:

{html[:10000]}  # truncated to avoid token limit

Return this JSON:

{{
    "Revenue": "...",
    "Net_Income": "...",
    "EPS_GAAP": "...",
    "EPS_Non_GAAP": "...",
    "Forward_Guidance": "...",
    "Expectations": "...",
    "Tone": "Bullish / Bearish / Neutral"
}}
"""

    response = client.chat.completions.create(
        model="gpt-4o",
        messages=[{"role": "user", "content": prompt}],
        temperature=0.4
    )
    return response.choices[0].message.content.strip()

def main():
    print("EARNALYZER GPT-4o Terminal Tool")
    ticker = input("Enter ticker symbol: ").upper()

    try:
        cik = cik_lookup(ticker)
        reports = get_filings(cik)
        report = choose_report(reports)
        html = extract_report_html(cik, report["accession"])
        if not html:
            print("Failed to fetch report document.")
            return
        summary = analyze_with_gpt(html)
        print("─" * 80)
        print(summary)
        print("─" * 80)
    except Exception as e:
        print(f"Error: {e}")

if __name__ == "__main__":
    main()
