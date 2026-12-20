"""
HABERLESME KATMANI - SCPI cihaz suruculeri.

Bu dosya yalnizca "cihaza ne gonderilir / cevap nasil yorumlanir" sorusunu cevaplar;
limit, PASS/FAIL gibi test mantigi icermez (o katman: steps.py).

Siniflar OpenTap.ScpiInstrument'tan turetilir. Boylece:
  * VISA adresi (VisaAddress) ve haberlesme zaman asimi (IoTimeout, ms) OpenTAP'in
    standart cihaz ayarlari olarak Editor/Bench ayarlarindan degistirilebilir,
  * VISA erisimi OpenTAP -> PythonVisa -> PyVISA(-sim) zinciri uzerinden yapilir.

Gercek cihaza gecis: ayni metod imzalarini koruyup SCPI komutlari farkli olan bir alt
sinif yazmak (ornek: class KeysightE36313A(ScpiPowerSupply)) yeterlidir; test adimlari
degismez.
"""
from opentap import *
import OpenTap
from System import String


class InstrumentError(Exception):
    """Cihazin hata kuyrugunda hata varsa veya beklenen cevap alinamazsa firlatilir."""


class _ScpiBase(OpenTap.ScpiInstrument):
    """PSU ve DMM icin ortak SCPI yardimcilari."""
    __clr_abstract__ = True

    def __init__(self):
        super().__init__()
        self.log = Trace(self)

    # --- dusuk seviye G/C -------------------------------------------------
    def write(self, command: str):
        self.ScpiCommand(command)

    def query(self, command: str) -> str:
        return str(self.ScpiQuery[String](command)).strip()

    def query_float(self, command: str) -> float:
        raw = self.query(command)
        try:
            return float(raw)
        except ValueError:
            raise InstrumentError(f"'{command}' sorgusuna sayisal olmayan cevap: '{raw}'")

    # --- ortak SCPI (IEEE 488.2) komutlari -------------------------------
    def identify(self) -> str:
        return self.query("*IDN?")

    def reset(self):
        self.write("*RST")
        self.write("*CLS")

    def read_errors(self, max_count: int = 10) -> list:
        """SYST:ERR? ile hata kuyrugunu bosaltir. '+0,"No error"' gelene kadar okur."""
        errors = []
        for _ in range(max_count):
            answer = self.query("SYST:ERR?")
            code = answer.split(",", 1)[0].strip()
            try:
                if int(code) == 0:
                    break
            except ValueError:
                pass
            errors.append(answer)
        return errors

    def check_errors(self, context: str):
        errors = self.read_errors()
        if errors:
            raise InstrumentError(f"{self.Name}: {context} sonrasi cihaz hatasi: {'; '.join(errors)}")


@attribute(OpenTap.Display("SCPI DC Guc Kaynagi", "Programlanabilir tek kanalli DC guc kaynagi (SCPI).", "PSU Board Test"))
class ScpiPowerSupply(_ScpiBase):

    def __init__(self):
        super().__init__()
        self.Name = "PSU"
        self.VisaAddress = "TCPIP0::192.168.10.11::5025::SOCKET"

    def set_voltage(self, volts: float):
        self.write(f"VOLT {volts:.4f}")

    def get_voltage_setting(self) -> float:
        return self.query_float("VOLT?")

    def set_current_limit(self, amps: float):
        self.write(f"CURR {amps:.4f}")

    def get_current_limit(self) -> float:
        return self.query_float("CURR?")

    def set_output(self, enabled: bool):
        self.write("OUTP 1" if enabled else "OUTP 0")

    def is_output_on(self) -> bool:
        return self.query("OUTP?").strip() in ("1", "ON")


@attribute(OpenTap.Display("SCPI Dijital Multimetre", "Cok kanalli (tarama kartli) dijital multimetre (SCPI).", "PSU Board Test"))
class ScpiMultimeter(_ScpiBase):

    def __init__(self):
        super().__init__()
        self.Name = "DMM"
        self.VisaAddress = "TCPIP0::192.168.10.12::5025::SOCKET"

    def measure_dc_voltage(self, channel: int) -> float:
        """Tek kanalda DC gerilim olcumu (MEAS:VOLT:DC? (@kanal)). Cevap gelmezse VISA timeout."""
        return self.query_float(f"MEAS:VOLT:DC? (@{int(channel)})")
