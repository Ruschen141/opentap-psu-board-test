"""
SIMULASYON AYARLARI - Editor'da "Settings > PSU Board Test > PSU Board Simulasyonu".

* "Senaryo" acilir menusu sim/ klasorundeki YAML dosyalarindan otomatik doldurulur.
* Her test plani calismadan ONCE (ITestPlanRunMonitor.EnterTestPlanRun, cihazlar acilmadan):
    - PythonVisa backend'i secilen senaryoya yonlendirilir: "<sim>/<senaryo>.yaml@sim"
    - "Her calistirmada YAML'i yeniden yukle" aciksa pyvisa'nin kutuphane onbellegi
      temizlenir; boylece Editor acikken YAML'da yapilan degisiklik bir sonraki
      calistirmada gecerli olur (pyvisa ayni YAML yolunu surec boyunca onbellekte tutar).
* "Simulasyonu kullan" kapatilirsa bu ayar hicbir sey yapmaz; PythonVisa backend'i
  (veya sistemdeki gercek VISA) oldugu gibi kullanilir -> gercek cihaza gecis.
"""
import os

from opentap import *
import OpenTap
from OpenTap import Display
from System import String, Boolean
from System.Collections.Generic import List
from System.ComponentModel import Browsable

_DEFAULT_SIM_DIR = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "sim"))
_log = OpenTap.Log.CreateSource("Simulasyon")


def _pyvisa_settings():
    from PythonVisa.PyVisa import PyVisaSettings
    return OpenTap.ComponentSettings.GetCurrent(PyVisaSettings)


def _drop_pyvisa_sim_cache():
    """pyvisa VisaLibraryBase._registry'den pyvisa-sim kutuphanelerini cikarir -> YAML yeniden okunur."""
    import pyvisa.highlevel as hl
    removed = 0
    for key in list(hl.VisaLibraryBase._registry.keys()):
        if getattr(key[0], "__name__", "") == "SimVisaLibrary":
            del hl.VisaLibraryBase._registry[key]
            removed += 1
    return removed


@attribute(Display("PSU Board Simulasyonu",
                   "pyvisa-sim senaryo secimi. Test plani her calistiginda secili senaryo yuklenir.",
                   "PSU Board Test"))
class SimulationSettings(OpenTap.ComponentSettings, OpenTap.ITestPlanRunMonitor):
    UseSimulation = property(Boolean, True)\
        .add_attribute(Display("Simulasyonu kullan",
                               "Kapaliysa PythonVisa backend'ine dokunulmaz (gercek cihaz / mevcut ayar).", "", 0))
    Scenario = property(String, "pass")\
        .add_attribute(OpenTap.AvailableValues("AvailableScenarios"))\
        .add_attribute(OpenTap.EnabledIf("UseSimulation", True))\
        .add_attribute(Display("Senaryo", "Calistirilacak simulasyon senaryosu (sim/<senaryo>.yaml).", "", 1))
    SimFolder = property(String, "")\
        .add_attribute(OpenTap.DirectoryPath())\
        .add_attribute(OpenTap.EnabledIf("UseSimulation", True))\
        .add_attribute(Display("Senaryo klasoru", "Bos birakilirsa eklentinin yanindaki sim/ klasoru kullanilir.", "", 3))
    ReloadEachRun = property(Boolean, True)\
        .add_attribute(OpenTap.EnabledIf("UseSimulation", True))\
        .add_attribute(Display("Her calistirmada YAML'i yeniden yukle",
                               "Editor acikken YAML degisikliklerinin hemen gecerli olmasi icin.", "", 4))

    def __init__(self):
        super().__init__()

    # --- Editor'da gosterilen yardimci (hesaplanan) ozellikler ---------------
    def _sim_dir(self) -> str:
        d = str(self.SimFolder or "").strip()
        return d if d else _DEFAULT_SIM_DIR

    def _scenario_path(self) -> str:
        return os.path.join(self._sim_dir(), f"{self.Scenario}.yaml")

    @property(List[String])
    @attribute(Browsable(False))
    def AvailableScenarios(self):
        names = List[String]()
        d = self._sim_dir()
        if os.path.isdir(d):
            for f in sorted(os.listdir(d)):
                if f.lower().endswith(".yaml"):
                    names.Add(os.path.splitext(f)[0])
        return names

    @property(String)
    @attribute(Display("Senaryo aciklamasi", "Secili YAML dosyasinin basindaki aciklama.", "", 2))
    def ScenarioDescription(self):
        try:
            lines = []
            with open(self._scenario_path(), encoding="utf-8") as f:
                for line in f:
                    if not line.startswith("#"):
                        break
                    lines.append(line.lstrip("# ").rstrip())
            return "\n".join(lines)
        except OSError:
            return "(dosya bulunamadi)"

    # --- ITestPlanRunMonitor ---------------------------------------------------
    @method(None, [OpenTap.TestPlanRun])
    def EnterTestPlanRun(self, planRun):
        if not self.UseSimulation:
            return
        path = self._scenario_path()
        if not os.path.isfile(path):
            # Burada firlatilan hata test planini cihazlar acilmadan durdurur (bilincli).
            raise FileNotFoundError(f"Simulasyon senaryo dosyasi bulunamadi: {path}")
        _pyvisa_settings().Backend = f"{path}@sim"
        if self.ReloadEachRun:
            _drop_pyvisa_sim_cache()
        OpenTap.Log.Info(_log, f"Simulasyon senaryosu: {self.Scenario}  ({path})")
    @method(None, [OpenTap.TestPlanRun])
    def ExitTestPlanRun(self, planRun):
        pass
