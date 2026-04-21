from dataclasses import dataclass

SEC_BASE_URL = "https://data.sec.gov"
SEC_ARCHIVES_URL = "https://www.sec.gov/Archives/edgar/data"

# SEC requires a descriptive User-Agent identifying the application and contact
USER_AGENT = "Quartr DataAutomation remon.ibrahim.g@gmail.com"

# Stay safely under SEC's 10 req/s limit
RATE_LIMIT_DELAY_SECONDS = 0.15


@dataclass(frozen=True)
class Company:
    name: str
    cik: str  # zero-padded to 10 digits
    ticker: str


COMPANIES: list[Company] = [
    Company(name="Apple", cik="0000320193", ticker="AAPL"),
    Company(name="Meta", cik="0001326801", ticker="META"),
    Company(name="Alphabet", cik="0001652044", ticker="GOOGL"),
    Company(name="Amazon", cik="0001018724", ticker="AMZN"),
    Company(name="Netflix", cik="0001065280", ticker="NFLX"),
    Company(name="Goldman Sachs", cik="0000886982", ticker="GS"),
]
