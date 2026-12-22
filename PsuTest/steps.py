"""
TEST MANTIGI KATMANI - OpenTAP test adimlari.

Adimlar cihazlarla yalnizca instruments.py'deki yuksek seviye metodlar uzerinden
konusur (set_voltage, measure_dc_voltage ...). SCPI metni burada yoktur.

Akis (plans/PsuBoardTest.TapPlan):
  [Guvenli Test Dizisi]                      <- hata olursa kalan olcumleri atlar,
      1. Cihaz kimliklerini oku                 "Her durumda calistir" isaretli adimlari
      2. Guc kaynagini ayarla (12 V / 0.5 A)    (5 ve 6) mutlaka calistirir; 6 calisamazsa
      3. Guc kaynagi cikisini ac                PSU'yu kendisi kapatmaya calisir.
      4. 5 V cikisini olc  / 3.3 V cikisini olc
      5. Genel sonuc                (her durumda)
      6. Guc kaynagi cikisini kapat (her durumda; basarisizsa AYRICA ERROR raporlanir)

Her adim "PsuBoardTest" tablosuna bir sonuc satiri yayinlar; PsuReportListener bu
satirlari senaryo ve genel sonucla birlestirip dosyaya yazar.
"""
import datetime

from opentap import *
import OpenTap
from OpenTap import Display, Unit, Verdict
from System import Double, Int32, String, Boolean
from System.ComponentModel import Browsable
from System.Xml.Serialization import XmlIgnore  # cikti alanlari plan dosyasina yazilmasin

from .instruments import ScpiPowerSupply, ScpiMultimeter

RESULT_TABLE = "PsuBoardTest"
RESULT_COLUMNS = ["Timestamp", "Step", "Parameter", "Value", "Unit",
                  "LowLimit", "HighLimit", "StepResult", "ErrorMessage"]

VERDICT_TEXT = {
    int(Verdict.NotSet): "NOT RUN",
    int(Verdict.Pass): "PASS",
    int(Verdict.Inconclusive): "ERROR",
    int(Verdict.Fail): "FAIL",
    int(Verdict.Aborted): "ERROR",
    int(Verdict.Error): "ERROR",
}
BREAKING_VERDICTS = (int(Verdict.Inconclusive), int(Verdict.Aborted), int(Verdict.Error))


def verdict_text(v) -> str:
    return VERDICT_TEXT.get(int(v), str(v))


def step_member(step, name, default=None):
    """Bir adimin ayarini OpenTAP reflection (TypeData) ile okur.
    pythonnet alt adimlari ITestStep arayuzu olarak dondurebildigi icin getattr yetmez."""
    td = OpenTap.TypeData.GetTypeData(step)
    member = td.GetMember(name)
    if member is None:
        return default
    return member.GetValue(step)


def step_type_name(step) -> str:
    return str(OpenTap.TypeData.GetTypeData(step).Name)


def _fmt(x):
    """Sonuc tablosuna yazilacak deger: sayi -> float, bos -> ''."""
    if x is None:
        return ""
    return x


# ---------------------------------------------------------------------------
# Ortak taban sinif
# ---------------------------------------------------------------------------
class PsuBoardStep(TestStep):
    __clr_abstract__ = True

    AlwaysRun = property(Boolean, False)\
        .add_attribute(Display("Her durumda calistir",
                               "Guvenli Test Dizisi icinde onceki adimlar hata verse bile bu adim calistirilir.",
                               "Akis", 90))
    ErrorMessage = property(String, "")\
        .add_attribute(Display("Hata mesaji", "Adimin son calismasinda olusan hata (salt okunur).", "Sonuc", 99))\
        .add_attribute(OpenTap.Output())\
        .add_attribute(Browsable(False))\
        .add_attribute(XmlIgnore())

    def __init__(self):
        super().__init__()

    def record(self, parameter, value, unit="", low=None, high=None, result="INFO", error=""):
        """Tek bir sonuc satiri yayinla (tarih-saat, adim, deger, birim, limitler, sonuc, hata)."""
        ts = datetime.datetime.now().isoformat(sep=" ", timespec="milliseconds")
        row = [ts, self.Name, parameter, _fmt(value), unit, _fmt(low), _fmt(high), result, error]
        # bos degerler string, sayilar Double olarak yayinlanir
        self.PublishResult(RESULT_TABLE, RESULT_COLUMNS, [("" if v is None else v) for v in row])

    def fail_with_error(self, parameter, exc, unit="", low=None, high=None):
        msg = f"{type(exc).__name__}: {exc}".replace("\r", " ").replace("\n", " ")
        self.ErrorMessage = msg
        self.log.Error(f"{self.Name}: {msg}")
        self.record(parameter, "", unit, low, high, "ERROR", msg)
        self.UpgradeVerdict(Verdict.Error)

    def Run(self):
        super().Run()
        self.ErrorMessage = ""


# ---------------------------------------------------------------------------
# Guvenli Test Dizisi (ebeveyn adim)
# ---------------------------------------------------------------------------
@attribute(Display("Guvenli Test Dizisi",
                   "Alt adimlari sirayla calistirir. Bir adim ERROR verirse kalan olcum adimlarini atlar, "
                   "'Her durumda calistir' isaretli adimlari (genel sonuc, cikisi kapat) yine de calistirir. "
                   "Kapatma adimi hic calisamazsa PSU cikisini kendisi kapatmaya calisir.",
                   "PSU Board Test"))
@attribute(OpenTap.AllowAnyChild())
class SafeTestSequence(TestStep):
    Psu = property(ScpiPowerSupply, None)\
        .add_attribute(Display("Guc kaynagi", "Son care (fail-safe) kapatma icin kullanilan PSU.", "Kaynaklar", 0))

    def __init__(self):
        super().__init__()

    def Run(self):
        super().Run()
        stop_normal_steps = False
        shutdown_ran = False
        try:
            for child in self.EnabledChildSteps:
                always = bool(step_member(child, "AlwaysRun", False))
                if stop_normal_steps and not always:
                    self.log.Warning(f"'{child.Name}' atlandi (onceki adimda hata olustu).")
                    ts = datetime.datetime.now().isoformat(sep=" ", timespec="milliseconds")
                    self.PublishResult(RESULT_TABLE, RESULT_COLUMNS,
                                       [ts, child.Name, "-", "", "", "", "", "SKIPPED",
                                        "onceki adimda hata olustugu icin calistirilmadi"])
                    continue
                try:
                    self.RunChildStep(child, False)
                except Exception as e:  # beklenmeyen hata: diziyi kesme, guvenli sonlandirmaya devam et
                    self.log.Error(f"'{child.Name}' calistirilirken beklenmeyen hata: {e}")
                    self.UpgradeVerdict(Verdict.Error)
                if step_type_name(child).endswith("PsuOutputOff"):
                    shutdown_ran = True
                if int(child.Verdict) in BREAKING_VERDICTS:
                    stop_normal_steps = True
        finally:
            if not shutdown_ran:
                self._fail_safe_shutdown()

    def _fail_safe_shutdown(self):
        if self.Psu is None:
            return
        self.log.Warning("Kapatma adimi calismadi: fail-safe PSU kapatma uygulanıyor.")
        try:
            self.Psu.set_output(False)
            if self.Psu.is_output_on():
                raise RuntimeError("OUTP? = 1, cikis kapanmadi")
            self.log.Info("Fail-safe kapatma basarili.")
        except Exception as e:
            self.log.Error(f"Fail-safe kapatma BASARISIZ: {e}")
            self.UpgradeVerdict(Verdict.Error)


# ---------------------------------------------------------------------------
# 1. Cihaz kimlikleri
# ---------------------------------------------------------------------------
@attribute(Display("Cihaz Kimliklerini Oku", "*IDN? ile PSU ve DMM kimliklerini okur ve kaydeder.", "PSU Board Test"))
class IdentifyInstruments(PsuBoardStep):
    Psu = property(ScpiPowerSupply, None).add_attribute(Display("Guc kaynagi", "", "Kaynaklar", 0))
    Dmm = property(ScpiMultimeter, None).add_attribute(Display("Multimetre", "", "Kaynaklar", 1))

    def __init__(self):
        super().__init__()

    def Run(self):
        super().Run()
        for label, inst in (("PSU IDN", self.Psu), ("DMM IDN", self.Dmm)):
            try:
                idn = inst.identify()
                if not idn:
                    raise RuntimeError("bos *IDN? cevabi")
                self.log.Info(f"{label}: {idn}  ({inst.VisaAddress})")
                self.record(label, idn, result="PASS")
                self.UpgradeVerdict(Verdict.Pass)
            except Exception as e:
                self.fail_with_error(label, e)
                return


# ---------------------------------------------------------------------------
# 2. PSU ayarlari
# ---------------------------------------------------------------------------
@attribute(Display("Guc Kaynagini Ayarla", "Cikis gerilimi ve akim limitini ayarlar, geri okuyarak dogrular.", "PSU Board Test"))
class ConfigurePowerSupply(PsuBoardStep):
    Psu = property(ScpiPowerSupply, None).add_attribute(Display("Guc kaynagi", "", "Kaynaklar", 0))
    Voltage = property(Double, 12.0)\
        .add_attribute(Unit("V"))\
        .add_attribute(Display("Giris gerilimi", "DUT'a uygulanacak gerilim.", "Ayarlar", 1))
    CurrentLimit = property(Double, 0.5)\
        .add_attribute(Unit("A"))\
        .add_attribute(Display("Akim limiti", "PSU akim limiti.", "Ayarlar", 2))
    ResetFirst = property(Boolean, True)\
        .add_attribute(Display("Once *RST/*CLS", "Ayardan once cihazi bilinen duruma getir.", "Ayarlar", 3))
    ReadbackTolerance = property(Double, 0.001)\
        .add_attribute(Display("Geri okuma toleransi", "Ayar ile geri okunan deger arasindaki izin verilen fark.", "Ayarlar", 4))

    def __init__(self):
        super().__init__()
        self.Rules.Add(Rule("Voltage", lambda: self.Voltage > 0, lambda: "Gerilim 0'dan buyuk olmali."))
        self.Rules.Add(Rule("CurrentLimit", lambda: self.CurrentLimit > 0, lambda: "Akim limiti 0'dan buyuk olmali."))

    def Run(self):
        super().Run()
        try:
            if self.ResetFirst:
                self.Psu.reset()
            self.Psu.set_voltage(self.Voltage)
            self.Psu.set_current_limit(self.CurrentLimit)
            self.Psu.check_errors("VOLT/CURR ayari")
            v = self.Psu.get_voltage_setting()
            i = self.Psu.get_current_limit()
        except Exception as e:
            self.fail_with_error("PSU ayari", e, "V")
            return

        ok = True
        for name, target, actual, unit in (("Gerilim ayari", self.Voltage, v, "V"),
                                           ("Akim limiti ayari", self.CurrentLimit, i, "A")):
            match = abs(actual - target) <= self.ReadbackTolerance
            err = "" if match else f"geri okunan {actual} {unit} != ayarlanan {target} {unit}"
            self.record(name, actual, unit, target - self.ReadbackTolerance, target + self.ReadbackTolerance,
                        "PASS" if match else "ERROR", err)
            ok = ok and match
        if ok:
            self.log.Info(f"PSU ayarlandi: {v} V, akim limiti {i} A")
            self.UpgradeVerdict(Verdict.Pass)
        else:
            self.ErrorMessage = "PSU ayari geri okumada dogrulanamadi"
            self.UpgradeVerdict(Verdict.Error)


# ---------------------------------------------------------------------------
# 3 / 6. PSU cikisi ac / kapat
# ---------------------------------------------------------------------------
class _PsuOutputBase(PsuBoardStep):
    __clr_abstract__ = True
    Psu = property(ScpiPowerSupply, None).add_attribute(Display("Guc kaynagi", "", "Kaynaklar", 0))
    TARGET = True

    def __init__(self):
        super().__init__()

    def Run(self):
        super().Run()
        state_txt = "ON" if self.TARGET else "OFF"
        try:
            self.Psu.set_output(self.TARGET)
            actual = self.Psu.is_output_on()
            errors = self.Psu.read_errors()
            if actual != self.TARGET:
                detail = f" Cihaz hatasi: {'; '.join(errors)}" if errors else ""
                raise RuntimeError(f"Cikis {state_txt} yapilamadi, OUTP? = {int(actual)}.{detail}")
        except Exception as e:
            self.fail_with_error(f"Cikis {state_txt}", e)
            return
        self.log.Info(f"PSU cikisi {state_txt} (OUTP? = {int(actual)})")
        self.record(f"Cikis {state_txt}", int(actual), "", result="PASS")
        self.UpgradeVerdict(Verdict.Pass)


@attribute(Display("Guc Kaynagi Cikisini Ac", "OUTP 1 gonderir ve OUTP? ile dogrular.", "PSU Board Test"))
class PsuOutputOn(_PsuOutputBase):
    TARGET = True

    def __init__(self):
        super().__init__()


@attribute(Display("Guc Kaynagi Cikisini Kapat",
                   "OUTP 0 gonderir ve OUTP? ile dogrular. Basarisizsa AYRICA ERROR olarak raporlanir.",
                   "PSU Board Test"))
class PsuOutputOff(_PsuOutputBase):
    TARGET = False

    def __init__(self):
        super().__init__()
        self.AlwaysRun = True


# ---------------------------------------------------------------------------
# 4. Cikis gerilimi olcumu
# ---------------------------------------------------------------------------
@attribute(Display("Cikis Gerilimini Olc", "DMM ile bir kanalda DC gerilim olcer ve alt/ust limitle karsilastirir.",
                   "PSU Board Test"))
class MeasureRail(PsuBoardStep):
    Dmm = property(ScpiMultimeter, None).add_attribute(Display("Multimetre", "", "Kaynaklar", 0))
    RailName = property(String, "5V")\
        .add_attribute(Display("Cikis adi", "Raporda gorunecek cikis adi.", "Olcum", 1))
    Channel = property(Int32, 101)\
        .add_attribute(Display("DMM kanali", "Cikisin bagli oldugu DMM kanali (MEAS:VOLT:DC? (@kanal)).", "Olcum", 2))
    Nominal = property(Double, 5.0)\
        .add_attribute(Unit("V"))\
        .add_attribute(Display("Nominal", "", "Limitler", 3))
    LowLimit = property(Double, 4.75)\
        .add_attribute(Unit("V"))\
        .add_attribute(Display("Alt limit", "", "Limitler", 4))
    HighLimit = property(Double, 5.25)\
        .add_attribute(Unit("V"))\
        .add_attribute(Display("Ust limit", "", "Limitler", 5))
    Measured = property(Double, 0.0)\
        .add_attribute(Unit("V"))\
        .add_attribute(Display("Olculen", "Son olculen deger (salt okunur).", "Sonuc", 6))\
        .add_attribute(OpenTap.Output())\
        .add_attribute(XmlIgnore())

    def __init__(self):
        super().__init__()
        self.Rules.Add(Rule("HighLimit", lambda: self.HighLimit > self.LowLimit,
                            lambda: "Ust limit alt limitten buyuk olmali."))

    def Run(self):
        super().Run()
        param = f"{self.RailName} cikis gerilimi"
        try:
            value = self.Dmm.measure_dc_voltage(self.Channel)
        except Exception as e:
            self.fail_with_error(param, e, "V", self.LowLimit, self.HighLimit)
            return
        self.Measured = value
        passed = self.LowLimit <= value <= self.HighLimit
        result = "PASS" if passed else "FAIL"
        err = "" if passed else f"{value:.4f} V limit disinda [{self.LowLimit} .. {self.HighLimit}] V"
        self.log.Info(f"{param}: {value:.4f} V  [{self.LowLimit} .. {self.HighLimit}] -> {result}")
        self.record(param, value, "V", self.LowLimit, self.HighLimit, result, err)
        if not passed:
            self.ErrorMessage = err
        self.UpgradeVerdict(Verdict.Pass if passed else Verdict.Fail)


# ---------------------------------------------------------------------------
# 5. Genel sonuc
# ---------------------------------------------------------------------------
@attribute(Display("Genel Sonuc", "Ayni dizideki onceki adimlarin sonucundan genel test sonucunu (PASS/FAIL/ERROR) belirler.",
                   "PSU Board Test"))
class OverallResult(PsuBoardStep):

    def __init__(self):
        super().__init__()
        self.AlwaysRun = True

    def Run(self):
        super().Run()
        worst = int(Verdict.NotSet)
        messages = []
        my_id = str(self.Id)
        for step in self.Parent.ChildTestSteps:
            if str(step.Id) == my_id:
                break
            if not step.Enabled:
                continue
            worst = max(worst, int(step.Verdict))
            msg = str(step_member(step, "ErrorMessage", "") or "")
            if msg:
                messages.append(f"{step.Name}: {msg}")
        by_int = {int(v): v for v in (Verdict.Pass, Verdict.Inconclusive, Verdict.Fail, Verdict.Aborted, Verdict.Error)}
        overall = Verdict.Pass if worst <= int(Verdict.Pass) else by_int.get(worst, Verdict.Error)
        text = verdict_text(overall)
        joined = " | ".join(messages)
        self.ErrorMessage = joined
        self.log.Info(f"==== GENEL SONUC: {text} ====")
        if joined:
            self.log.Info(f"Hatalar: {joined}")
        self.record("Genel sonuc", text, result=text, error=joined)
        self.UpgradeVerdict(overall)
