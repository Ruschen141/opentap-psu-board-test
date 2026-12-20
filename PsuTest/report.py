"""
SONUC KAYDI - OpenTAP Result Listener.

Adimlarin "PsuBoardTest" tablosuna yayinladigi satirlari toplar; test plani bitince
her satira senaryo adini ve genel (plan) sonucunu ekleyerek CSV'ye yazar:

  <ResultsDirectory>/<yyyyMMdd_HHmmss>_<senaryo>_<GENEL SONUC>.csv   (ayrintili kayit)
  <ResultsDirectory>/history.csv                                       (her calisma bir satir)

Senaryo adi elle girilmez: PythonVisa backend ayarindaki YAML dosyasinin adindan
(or. "...\\sim\\fail_5v.yaml@sim" -> "fail_5v") otomatik okunur.
"""
import csv
import datetime
import os

from opentap import *
import OpenTap
from OpenTap import Display
from System import String

from .steps import RESULT_TABLE, verdict_text

CSV_COLUMNS = ["Timestamp", "Scenario", "Step", "Parameter", "Value", "Unit",
               "LowLimit", "HighLimit", "StepResult", "OverallResult", "ErrorMessage"]


def current_backend() -> str:
    try:
        from PythonVisa.PyVisa import PyVisaSettings
        return str(OpenTap.ComponentSettings.GetCurrent(PyVisaSettings).Backend)
    except Exception:
        return ""


def scenario_name(backend: str) -> str:
    if backend.endswith("@sim"):
        path = backend[:-4]
        return os.path.splitext(os.path.basename(path))[0] if path else "pyvisa-sim-default"
    return "hardware" if not backend else backend.lstrip("@")


def _cell(value) -> str:
    if value is None:
        return ""
    if isinstance(value, float):
        return f"{value:.6g}"
    return str(value)


@attribute(Display("PSU Board Raporu",
                   "PSU kart testi sonuclarini senaryo ve genel sonucla birlikte CSV dosyasina yazar.",
                   "PSU Board Test"))
class PsuReportListener(ResultListener):
    ResultsDirectory = property(String, "results")\
        .add_attribute(Display("Sonuc klasoru", "Goreli yol calisma klasorune goredir.", "Cikti", 0))

    def __init__(self):
        super().__init__()
        self.Name = "PSU Rapor"
        self._rows = []
        self._start = datetime.datetime.now()

    def OnTestPlanRunStart(self, planRun):
        self._rows = []
        self._start = datetime.datetime.now()
        backend = current_backend()
        self.log.Info(f"Senaryo: {scenario_name(backend)}  (PythonVisa backend: {backend or '-'})")

    def OnTestStepRunStart(self, stepRun):
        pass

    def OnResultPublished(self, stepRunId, result):
        self.OnActivity()
        if str(result.Name) != RESULT_TABLE:
            return
        names = [str(c.Name) for c in result.Columns]
        for r in range(result.Rows):
            self._rows.append({names[c]: result.Columns[c].Data.GetValue(r) for c in range(len(names))})

    def OnTestStepRunCompleted(self, stepRun):
        pass

    def OnTestPlanRunCompleted(self, planRun, logStream):
        try:
            overall = verdict_text(planRun.Verdict)
            backend = current_backend()
            scenario = scenario_name(backend)
            out_dir = os.path.abspath(str(self.ResultsDirectory))
            os.makedirs(out_dir, exist_ok=True)

            fname = os.path.join(out_dir, f"{self._start:%Y%m%d_%H%M%S}_{scenario}_{overall}.csv")
            with open(fname, "w", newline="", encoding="utf-8-sig") as f:
                w = csv.writer(f)
                w.writerow(CSV_COLUMNS)
                for row in self._rows:
                    w.writerow([
                        _cell(row.get("Timestamp")), scenario, _cell(row.get("Step")),
                        _cell(row.get("Parameter")), _cell(row.get("Value")), _cell(row.get("Unit")),
                        _cell(row.get("LowLimit")), _cell(row.get("HighLimit")),
                        _cell(row.get("StepResult")), overall, _cell(row.get("ErrorMessage")),
                    ])

            errors = " | ".join(_cell(r.get("ErrorMessage")) for r in self._rows
                                if _cell(r.get("ErrorMessage")) and _cell(r.get("Parameter")) != "Genel sonuc")
            hist = os.path.join(out_dir, "history.csv")
            new = not os.path.exists(hist)
            with open(hist, "a", newline="", encoding="utf-8-sig" if new else "utf-8") as f:
                w = csv.writer(f)
                if new:
                    w.writerow(["Start", "Scenario", "OverallResult", "Duration_s", "Errors", "Backend", "ReportFile"])
                dur = (datetime.datetime.now() - self._start).total_seconds()
                w.writerow([f"{self._start:%Y-%m-%d %H:%M:%S}", scenario, overall, f"{dur:.2f}",
                            errors, backend, os.path.basename(fname)])

            self.log.Info(f"Rapor yazildi: {fname}  (GENEL SONUC: {overall})")
            if hasattr(planRun, "PublishArtifact"):
                planRun.PublishArtifact(fname)
        except Exception as e:
            self.log.Error(f"Rapor yazilamadi: {e}")
