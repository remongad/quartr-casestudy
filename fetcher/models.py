from __future__ import annotations

from pydantic import BaseModel, model_validator


class FilingRecord(BaseModel):
    accession_number: str
    filing_date: str
    form: str
    primary_document: str


class RecentFilings(BaseModel):
    """
    EDGAR returns filings as parallel arrays (one entry per index).
    We validate that all arrays are the same length, then expose them
    as proper FilingRecord objects via to_records().
    """

    accessionNumber: list[str]
    filingDate: list[str]
    form: list[str]
    primaryDocument: list[str]
    # Optional — not always present for all filing types
    primaryDocDescription: list[str] = []

    @model_validator(mode="after")
    def _validate_parallel_lengths(self) -> RecentFilings:
        lengths = {
            "accessionNumber": len(self.accessionNumber),
            "filingDate": len(self.filingDate),
            "form": len(self.form),
            "primaryDocument": len(self.primaryDocument),
        }
        if len(set(lengths.values())) > 1:
            raise ValueError(f"EDGAR parallel arrays have mismatched lengths: {lengths}")
        return self

    def to_records(self) -> list[FilingRecord]:
        return [
            FilingRecord(
                accession_number=acc,
                filing_date=date,
                form=form,
                primary_document=doc,
            )
            for acc, date, form, doc in zip(
                self.accessionNumber,
                self.filingDate,
                self.form,
                self.primaryDocument,
            )
        ]


class FilingsBlock(BaseModel):
    recent: RecentFilings


class SubmissionsResponse(BaseModel):
    cik: str
    name: str
    filings: FilingsBlock
