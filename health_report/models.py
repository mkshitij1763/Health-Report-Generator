from __future__ import annotations
from datetime import date
from typing import Optional
from pydantic import BaseModel, field_validator, model_validator


class HormoneReading(BaseModel):
    cycle_day: int
    date: str
    time: Optional[str] = None
    fertility: Optional[str] = None  # "low" | "high" | "peak" | "ovulation" | "pdg_rise"
    e3g: Optional[float] = None
    pdg: Optional[float] = None
    lh: Optional[float] = None
    fsh: Optional[float] = None
    bbt: Optional[float] = None

    def has_hormone_data(self) -> bool:
        return any(v is not None for v in [self.e3g, self.pdg, self.lh, self.fsh])

    def has_fertility_rating(self) -> bool:
        return self.fertility is not None


class SymptomLog(BaseModel):
    cycle_day: int
    date: str
    flow: Optional[str] = None          # "none"|"spotting"|"light"|"medium"|"heavy"
    pelvic_pain: Optional[str] = None   # "none"|"light"|"moderate"|"severe"
    sex: Optional[str] = None           # "unprotected"|"protected"
    sex_drive: Optional[str] = None     # "low"|"medium"|"high"
    mood: Optional[list[str]] = None
    vaginal_discharge: Optional[str] = None
    symptoms: Optional[list[str]] = None
    pregnancy_test: Optional[str] = None  # "negative"|"positive"
    bbt: Optional[float] = None

    def has_non_sex_data(self) -> bool:
        return any([
            self.flow,
            self.pelvic_pain,
            self.sex_drive,
            self.mood,
            self.vaginal_discharge,
            self.symptoms,
            self.pregnancy_test,
            self.bbt,
        ])


class Cycle(BaseModel):
    cycle_id: str
    start_date: str
    end_date: str
    cycle_length: int
    is_pregnancy: bool = False
    pregnancy_confirmed_cd: Optional[int] = None
    hormone_readings: list[HormoneReading] = []
    symptom_logs: list[SymptomLog] = []

    @field_validator("hormone_readings")
    @classmethod
    def sort_hormone_readings(cls, v):
        return sorted(v, key=lambda r: r.cycle_day)

    @field_validator("symptom_logs")
    @classmethod
    def sort_symptom_logs(cls, v):
        return sorted(v, key=lambda s: s.cycle_day)

    def reading_by_cd(self, cd: int) -> Optional[HormoneReading]:
        for r in self.hormone_readings:
            if r.cycle_day == cd:
                return r
        return None

    def symptom_by_cd(self, cd: int) -> Optional[SymptomLog]:
        for s in self.symptom_logs:
            if s.cycle_day == cd:
                return s
        return None

    def has_any_hormone_tests(self) -> bool:
        return any(r.has_hormone_data() for r in self.hormone_readings)

    def has_non_sex_symptoms(self) -> bool:
        return any(s.has_non_sex_data() for s in self.symptom_logs)


class UserInfo(BaseModel):
    name: Optional[str] = None
    generated_date: Optional[str] = None


class ReportInput(BaseModel):
    user: UserInfo = UserInfo()
    cycles: list[Cycle]

    @model_validator(mode="after")
    def validate_cycles(self):
        for c in self.cycles:
            if not c.has_any_hormone_tests():
                raise ValueError(f"Cycle {c.cycle_id} has zero hormone tests and cannot be included.")
        return self
