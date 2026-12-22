# OpenTAP ile güç kaynağı kartı test otomasyonu

12 V DC girişli, 5 V ve 3.3 V çıkışlı bir güç kaynağı kartının (DUT) fonksiyonel testi bu projede **OpenTAP** ile otomatikleştiriliyor.
Ölçüm cihazları (programlanabilir DC güç kaynağı ve dijital multimetre) **PyVISA-sim** ile simüle ediliyor.
OpenTAP bu cihazlarla **PythonVisa** üzerinden gerçek bir VISA/SCPI oturumu kuruyor. Fiziksel kart ya da cihaz gerekmiyor.

Öne çıkanlar:

- Test mantığı ile cihaz haberleşmesi ayrı katmanlarda (`steps.py` / `instruments.py`). Gerçek cihaza geçmek için yalnız sürücü katmanı değişiyor.
- Bütün parametreler (giriş gerilimi, akım limiti, limitler, VISA adresleri, timeout) OpenTAP'ten, **kaynak kod değiştirilmeden** ayarlanıyor.
- Zorunlu 4 senaryo ve bir ek senaryo, test planı ve kod değişmeden, sadece **simülasyon konfigürasyonu** değiştirilerek çalışıyor.
  Senaryo, Editor'daki açılır menüden ya da tek bir komutla seçiliyor.
- PASS, FAIL ve ERROR'un hepsinde güç kaynağı kapatılıyor ve kapatıldığı `OUTP?` ile doğrulanıyor. Kapatma başarısız olursa bu **ayrıca** ERROR olarak raporlanıyor.
- Sonuçlar bir OpenTAP Result Listener ile CSV'ye yazılıyor. Her satırda tarih-saat, senaryo, adım, değer ve birim, limitler, adım sonucu, genel sonuç ve hata mesajı var.

---

## İçindekiler
1. [Araçlar ve sürümler](#1-araçlar-ve-sürümler)
2. [Sistem mimarisi](#2-sistem-mimarisi)
3. [Kurulum](#3-kurulum)
4. [Cihaz konfigürasyonu](#4-cihaz-konfigürasyonu)
5. [Haberleşme yöntemi](#5-haberleşme-yöntemi)
6. [Test akışı ve limitler](#6-test-akışı-ve-limitler)
7. [Testlerin çalıştırılması](#7-testlerin-çalıştırılması)
8. [Hata senaryolarının oluşturulması](#8-hata-senaryolarının-oluşturulması)
9. [Test sonuçlarının kaydedilmesi](#9-test-sonuçlarının-kaydedilmesi)
10. [Gerçek cihazlara geçiş](#10-gerçek-cihazlara-geçiş)
11. [Karşılaşılan problemler ve çözümler](#11-karşılaşılan-problemler-ve-çözümler)
12. [Bilinen kısıtlamalar ve yapılmayanlar](#12-bilinen-kısıtlamalar-ve-yapılmayanlar)
13. [Repo yapısı](#13-repo-yapısı)

---

## 1. Araçlar ve sürümler

Geliştirme ve test ortamı: **Windows 11 Pro (64 bit)**.

| Araç / paket | Sürüm | Görevi |
|---|---|---|
| [OpenTAP](https://opentap.io/) | 9.35.3+0200ae73 | Test sıralayıcı (CLI: `tap.exe`) |
| OpenTAP **Python** eklentisi | 3.2.2+060d8322 | Python ile OpenTAP eklentisi yazmak (pythonnet / Python.Runtime 3.0.5) |
| [PythonVisa](https://github.com/opentap/PythonVisa) | 1.0.1+4501b527 (upstream commit `4501b527` üzerine yerel yama, bkz. §11) | OpenTAP'in VISA çağrılarını PyVISA'ya yönlendirir |
| Python | 3.11.9 (64 bit) | `setup.ps1` 3.8–3.12 arasını kabul ediyor; test edilen sürüm 3.11 |
| [PyVISA](https://pyvisa.readthedocs.io/) | 1.16.2 | VISA API |
| PyVISA-py | 0.8.1 | Saf Python VISA backend'i (PythonVisa'nın gereksinimi) |
| [PyVISA-sim](https://pyvisa.readthedocs.io/projects/pyvisa-sim/en/latest/) | 0.7.1 | YAML ile tanımlanan sanal cihazlar |
| PyYAML | 6.0.5 | PyVISA-sim'in bağımlılığı |
| Keysight Test Automation **Editor** *(isteğe bağlı)* | 9.35.3+14f381c4 | Grafik test planı editörü; ücretsiz Community lisansıyla kullanıldı |
| OpenTAP **TUI** *(isteğe bağlı)* | 1.1.1+507fd903 | Terminal arayüzü (lisans gerektirmez) |
| Git | 2.56.1 | Sürüm kontrolü |

Test planını çalıştırmak için Editor gerekmiyor. `tap.exe` (CLI) ve kurulum betiği lisanssız çalışıyor.

---

## 2. Sistem mimarisi

```
┌──────────────────────────────────────────────────────────────────────────────┐
│ OpenTAP  (tap.exe / Editor / TUI)                                            │
│                                                                              │
│  plans/PsuBoardTest.TapPlan ── harici parametreler: InputVoltage, CurrentLimit│
│        │                       Limit5V_Low/High, Limit3V3_Low/High            │
│        ▼                                                                     │
│  ┌─────────────────────────┐   ┌──────────────────────────┐                  │
│  │ TEST MANTIĞI            │   │ SONUÇ KAYDI              │                  │
│  │ PsuTest/steps.py        │──▶│ PsuTest/report.py        │──▶ results/*.csv │
│  │ adımlar, limitler,      │   │ Result Listener          │                  │
│  │ PASS/FAIL/ERROR kararı  │   └──────────────────────────┘                  │
│  └──────────┬──────────────┘                                                 │
│             │ set_voltage(), measure_dc_voltage(ch) ...  (SCPI metni yok)     │
│             ▼                                                                │
│  ┌─────────────────────────┐   ┌──────────────────────────┐                  │
│  │ HABERLEŞME KATMANI      │   │ SİMÜLASYON AYARI         │                  │
│  │ PsuTest/instruments.py  │   │ PsuTest/simulation.py    │                  │
│  │ ScpiPowerSupply         │   │ senaryo seçimi (Editor   │                  │
│  │ ScpiMultimeter          │   │ açılır menüsü)           │                  │
│  │ (OpenTap.ScpiInstrument)│   └────────────┬─────────────┘                  │
│  └──────────┬──────────────┘                │ plan başlamadan backend'i ayarlar│
│             │ OpenTAP VISA (IVisa)           │                                │
│             ▼                                ▼                                │
│  ┌─────────────────────────────────────────────────────────┐                 │
│  │ PythonVisa  (IVisaProvider → PyVISA)                     │                 │
│  └──────────┬──────────────────────────────────────────────┘                 │
└─────────────┼────────────────────────────────────────────────────────────────┘
              ▼
   PyVISA ── backend "…\sim\<senaryo>.yaml@sim" ──▶ PyVISA-sim
                                                      ├─ Sanal PSU  TCPIP0::192.168.10.11::5025::SOCKET
                                                      └─ Sanal DMM  TCPIP0::192.168.10.12::5025::SOCKET
```

| Katman | Dosya | Sorumluluğu | Bilmediği |
|---|---|---|---|
| Test mantığı | `PsuTest/steps.py` | Adım sırası, limit karşılaştırma, verdict, güvenli sonlandırma | SCPI komutları, VISA |
| Haberleşme | `PsuTest/instruments.py` | SCPI komutları, cevapların çözümlenmesi, cihaz hata kuyruğu | Limitler, PASS/FAIL |
| Sonuç kaydı | `PsuTest/report.py` | Sonuç satırlarını senaryo ve genel sonuçla birleştirip CSV'ye yazmak | Cihazlar |
| Simülasyon seçimi | `PsuTest/simulation.py` | Hangi YAML'ın kullanılacağı, pyvisa önbelleğinin temizlenmesi | Test mantığı |
| Sanal cihazlar | `sim/*.yaml` | Cihazların SCPI cevapları (her senaryo ayrı dosya) | — |

Cihaz sınıfları OpenTAP'in `ScpiInstrument` sınıfından türüyor. Bu yüzden **VISA adresi** (`VisaAddress`) ve **haberleşme zaman aşımı** (`IoTimeout`), OpenTAP'in standart cihaz ayarı olarak geliyor ve Editor'da *Bench → Instruments* altından değiştirilebiliyor.

---

## 3. Kurulum

### Gereksinimler
- Windows 10/11, 64 bit
- **Python 3.8–3.12, 64 bit**, `python` PATH'te olmalı (ya da betiğe `-PythonExe` ile verilmeli)
- İnternet bağlantısı (OpenTAP ve paketleri `packages.opentap.io`'dan, Python paketleri PyPI'dan iniyor)
- Yönetici izni **gerekmiyor**: OpenTAP kullanıcı klasörüne taşınabilir olarak kuruluyor

### Tek komutla kurulum

```powershell
git clone <repo-url> Antsis_Task
cd Antsis_Task
powershell -ExecutionPolicy Bypass -File scripts\setup.ps1             # yalnızca CLI
powershell -ExecutionPolicy Bypass -File scripts\setup.ps1 -WithEditor # + Keysight grafik Editor
powershell -ExecutionPolicy Bypass -File scripts\setup.ps1 -WithTui    # + terminal arayüzü
```

`scripts/setup.ps1` sırasıyla şunları yapıyor:

| # | Ne yapıyor | Komut / ayrıntı |
|---|---|---|
| 1 | Python paketlerini kurar | `pip install -r requirements.txt` |
| 2 | OpenTAP yoksa indirip açar | `%USERPROFILE%\OpenTAP` (değiştirmek için: `-TapDir`) |
| 3 | OpenTAP Python eklentisini kurar | `tap package install Python --version 3.2.2` |
| 4 | Eklentiyi bu Python'a bağlar | `tap python set-path <python klasörü>` |
| 5 | Yamalı PythonVisa'yı paketleyip kurar | `third_party/PythonVisa` → `tap package create` + `install` |
| 6 | Bu repoyu Python eklenti arama yoluna ekler | `tap python search-path --add <repo>` (bu sayede `PsuTest` eklentisi yüklenir) |
| 7 | Ayar şablonlarını kopyalar | `settings/**` → `<TapDir>\Settings` (`{REPO}` yerine gerçek yol yazılır, var olan dosyalar `.bak` olarak yedeklenir) |
| 8 | Duman testi | PASS senaryosunu çalıştırır |

Betik, var olan bir OpenTAP kurulumuna da uygulanabiliyor: `-TapDir "C:\Program Files\OpenTAP"`.
Editor kuruluysa ilk açılışta lisans istiyor; ücretsiz *Community* lisansı yeterli.

### Elle kurulum (betik kullanılmadan)
```powershell
pip install -r requirements.txt
# OpenTAP: https://opentap.io/ kurulum dosyası ya da packages.opentap.io'daki OpenTAP.TapPackage (zip) açılır
tap package install Python --version 3.2.2
tap python set-path "C:\...\Python311"
cd third_party\PythonVisa; tap package create package.xml -o PythonVisa.TapPackage; tap package install PythonVisa.TapPackage
tap python search-path --add "<repo klasörü>"
# settings\ altındaki dosyaları <OpenTAP>\Settings altına kopyalayın, {REPO} yerine repo yolunu yazın
```

---

## 4. Cihaz konfigürasyonu

### OpenTAP tarafı (Bench ayarları: `settings/Bench/Default/Instruments.xml`)

| Cihaz | Sınıf | VISA adresi | Timeout |
|---|---|---|---|
| `PSU` | `PsuTest.instruments.ScpiPowerSupply` | `TCPIP0::192.168.10.11::5025::SOCKET` | 2000 ms |
| `DMM` | `PsuTest.instruments.ScpiMultimeter` | `TCPIP0::192.168.10.12::5025::SOCKET` | 2000 ms |

Editor'da: *Settings → Bench → Instruments → PSU/DMM → VISA Address, IO Timeout*.
VISA adresi değiştirilirse, sanal cihaz da aynı adreste tanımlı olmalı (aşağıdaki `resources:` bölümü).

### Simülasyon tarafı (`sim/`)

```
sim/
├─ common/psu.yaml          ortak sanal PSU tanımları: psu, psu_output_stuck
├─ pass.yaml                 ┐
├─ fail_5v.yaml              │  her dosya = bir senaryo: kendi DMM cevapları
├─ fail_3v3.yaml             │  + PSU'yu common/psu.yaml'dan kullanır
├─ dmm_no_response.yaml      │
└─ psu_output_stuck.yaml     ┘
```

Bir senaryo dosyası şöyle görünüyor (`sim/pass.yaml`'dan kısaltılmış):

```yaml
spec: "1.1"
devices:
  dmm:
    dialogues:
      - q: "*IDN?"
        r: "ANTSIS-SIM,DMM-6500,SN-DMM-0001,1.0.0"
      - q: "MEAS:VOLT:DC? (@101)"     # 5 V çıkış
        r: "+5.01200000E+00"
      - q: "MEAS:VOLT:DC? (@102)"     # 3.3 V çıkış
        r: "+3.29700000E+00"
resources:
  TCPIP0::192.168.10.11::5025::SOCKET:
    device: psu
    filename: common/psu.yaml          # PSU ortak dosyadan
  TCPIP0::192.168.10.12::5025::SOCKET:
    device: dmm
```

Sanal PSU **durumlu** bir cihaz: `VOLT`, `CURR` ve `OUTP` değerleri PyVISA-sim `properties` ile tutuluyor ve `VOLT?`, `CURR?`, `OUTP?` ile geri okunabiliyor.
Değer aralıkları gerçek bir cihaz gibi tanımlı (0–30 V, 0–5 A). Aralık dışı bir değer ya da bilinmeyen bir komut **cevapsız** kalıyor ve `SYST:ERR?` hata kuyruğuna `-100,"Command error"` yazılıyor.

### Senaryo seçimi (`PsuTest/simulation.py`)
Editor'da: *Settings → PSU Board Test → PSU Board Simulasyonu*.

| Ayar | Açıklama |
|---|---|
| **Senaryo** | Açılır menü; `sim/` klasöründeki `*.yaml` dosyalarından otomatik doluyor |
| Senaryo açıklaması | Seçili YAML'ın başındaki yorum satırları (salt okunur) |
| Simülasyonu kullan | Kapatılırsa backend'e dokunulmuyor (gerçek cihaz kullanımı) |
| Her çalıştırmada YAML'ı yeniden yükle | Editor açıkken YAML'da yapılan değişiklik bir sonraki çalıştırmada geçerli oluyor |
| Senaryo klasörü | Boş bırakılırsa repodaki `sim/` kullanılıyor |

Mekanizma: ayar sınıfı OpenTAP'in `ITestPlanRunMonitor` arayüzünü uyguluyor. Her test planı başlamadan, **cihazlar açılmadan önce**, PythonVisa'nın backend ayarını `<sim>\<senaryo>.yaml@sim` yapıyor ve PyVISA'nın kütüphane önbelleğini temizliyor.
Bu ayar dosya olarak `<TapDir>\Settings\PSU Board Test\PSU Board Simulasyonu.xml` konumunda tutuluyor; komut satırı betiği de aynı dosyayı değiştiriyor.

---

## 5. Haberleşme yöntemi

```
ScpiPowerSupply.set_voltage(12)                 (instruments.py)
  └─ ScpiInstrument.ScpiCommand("VOLT 12.0000")  (OpenTAP)
       └─ IVisa.viWrite(...)                     (OpenTAP VISA katmanı)
            └─ PythonVisa.PyVisa.viWrite          (IVisaProvider, LoadFirst=true)
                 └─ pyvisa ResourceManager("<yaml>@sim")
                      └─ pyvisa-sim: YAML'daki "VOLT {:.4f}" setter'ı → voltage = 12.0
```

- **Arayüz:** VISA `TCPIP0::<ip>::5025::SOCKET` (raw socket, SCPI cihazlarında yaygın olan 5025 portu). Sonlandırıcı `\n`.
- **Bağlantı açılışı (OpenTAP ScpiInstrument):** device clear → `*IDN?` (log'a "Now connected to: …" yazılır) → `*CLS`.
- **Komutlar:** IEEE 488.2 ortak komutları (`*IDN?`, `*RST`, `*CLS`) ve SCPI alt kümesi (`VOLT`, `CURR`, `OUTP`, `MEAS:VOLT:DC?`, `SYST:ERR?`).
- **Hata denetimi:** ayar komutlarından sonra `SYST:ERR?` kuyruğu boşaltılıyor; ayarlar geri okunarak doğrulanıyor (`VOLT?`, `CURR?`, `OUTP?`).
- **Timeout:** her cihazın `IoTimeout` ayarı (ms). Cevap gelmezse VISA `VI_ERROR_TMO` dönüyor ve adım ERROR oluyor.

Bütün komutların, cevap formatlarının ve hangi adımda kullanıldıklarının listesi: **[docs/SCPI_Commands.md](docs/SCPI_Commands.md)**

---

## 6. Test akışı ve limitler

```
PSU Karti Testi (guvenli sonlandirmali)        [SafeTestSequence]
 ├─ 1. Cihaz kimliklerini oku                   *IDN? (PSU, DMM)
 ├─ 2. Guc kaynagini ayarla                     *RST/*CLS, VOLT 12, CURR 0.5, SYST:ERR?, VOLT?/CURR? doğrulaması
 ├─ 3. Guc kaynagi cikisini ac                  OUTP 1, OUTP? = 1 doğrulaması
 ├─ 4a. 5 V cikisini olc                        MEAS:VOLT:DC? (@101) → 4.75 ≤ V ≤ 5.25
 ├─ 4b. 3.3 V cikisini olc                      MEAS:VOLT:DC? (@102) → 3.135 ≤ V ≤ 3.465
 ├─ 5. Genel sonuc            [Her durumda]     önceki adımlardan PASS / FAIL / ERROR
 └─ 6. Guc kaynagi cikisini kapat [Her durumda] OUTP 0, OUTP? = 0 doğrulaması
```

| Parametre | Nominal | Alt limit | Üst limit | Plan parametresi |
|---|---|---|---|---|
| Giriş gerilimi | 12 V | — | — | `InputVoltage` |
| Akım limiti | 0.5 A | — | — | `CurrentLimit` |
| 5 V çıkış | 5.00 V | 4.75 V | 5.25 V | `Limit5V_Low`, `Limit5V_High` |
| 3.3 V çıkış | 3.30 V | 3.135 V | 3.465 V | `Limit3V3_Low`, `Limit3V3_High` |

**Ayarların yeri.** Bu 6 değer test planının **harici parametreleri**. OpenTAP bunları adım ayarlarından alıp planın kendi ayarlarına taşıyor.
Editor'da hiçbir adım seçili değilken (plan seviyesindeyken) görünüyorlar; komut satırında `-e` ile değiştiriliyorlar.
DMM kanalı, nominal değer ve geri okuma toleransı gibi diğer ayarlar adıma tıklayınca adım ayarlarında görünüyor.

**Verdict kuralları:**

| Durum | Adım sonucu |
|---|---|
| Ölçüm limit içinde | PASS |
| Ölçüm limit dışında | FAIL |
| Cevap yok (timeout), sayısal olmayan cevap, cihaz hata kuyruğunda hata, ayar geri okumada tutmuyor | ERROR |

Genel sonuç önceki adımların en kötüsü oluyor (ERROR > FAIL > PASS). Değerler cihaz cevaplarından hesaplanıyor; hiçbir sonuç sabit kodlanmış değil.

**Güvenli sonlandırma (ödev §6.1).** `SafeTestSequence` alt adımları sırayla çalıştırıyor:
- Bir adım ERROR verirse kalan ölçüm adımları atlanıyor ve rapora `SKIPPED` olarak yazılıyor. *"Her durumda çalıştır"* işaretli adımlar (5 ve 6) yine de çalışıyor.
- Adım 6 `OUTP 0` gönderiyor ve `OUTP?` ile çıkışın gerçekten kapandığını doğruluyor. Kapanmadıysa adım ERROR oluyor ve mesaja cihazın hata kuyruğu ekleniyor.
- Adım 6 hiç çalışamazsa (adım devre dışı bırakılmışsa ya da beklenmeyen bir istisna olmuşsa), ebeveyn adım PSU'yu kendisi kapatmayı deniyor (fail-safe).
- Kapatma hatası, kartın kendi sonucundan **ayrı** raporlanıyor: "5. Genel sonuc" kartın sonucunu (örneğin PASS) gösteriyor, test planının sonucu ise ERROR oluyor.

---

## 7. Testlerin çalıştırılması

### Komut satırı (önerilen)
```powershell
.\scripts\run_scenario.ps1 -Scenario pass                # tek senaryo
.\scripts\run_scenario.ps1 -Scenario all                 # 5 senaryonun hepsi + özet tablo
.\scripts\run_scenario.ps1 -Scenario pass -External "Limit5V_High=5.0","InputVoltage=11.5"
.\scripts\run_scenario.ps1 -Scenario pass -TapDir "D:\OpenTAP"   # başka OpenTAP kurulumu
```
Doğrudan OpenTAP ile (senaryo, son seçilen değer olarak kalıyor):
```powershell
tap run plans\PsuBoardTest.TapPlan
tap run plans\PsuBoardTest.TapPlan -e InputVoltage=11 -e Limit3V3_Low=3.2
tap run plans\PsuBoardTest.TapPlan --list-external-parameters
```
`tap run` çıkış kodu verdict'i gösteriyor: **0 = PASS, 30 = FAIL, 50 = ERROR**. CI'da kullanılabilir.

### Keysight Editor (grafik arayüz)
1. `<TapDir>\Editor.exe` → *File → Open* → `plans\PsuBoardTest.TapPlan`
2. *Settings → PSU Board Test → PSU Board Simulasyonu* → **Senaryo** seç
3. **Run**. Sonuç adım listesinde ve log panelinde görünüyor; CSV `results\` altına yazılıyor.

### TUI (terminal arayüzü)
`<TapDir>\tap.exe tui plans\PsuBoardTest.TapPlan`

---

## 8. Hata senaryolarının oluşturulması

Senaryolar, test planına ve koda dokunmadan, sadece seçilen **PyVISA-sim YAML dosyası** değiştirilerek oluşturuluyor.

| Senaryo | Dosya | Nasıl oluşturuldu | Beklenen | Elde edilen |
|---|---|---|---|---|
| Her iki çıkış limit içinde | `pass.yaml` | DMM: 5.012 V / 3.297 V | PASS | **PASS** (çıkış kodu 0) |
| 5 V çıkış limit dışında | `fail_5v.yaml` | DMM: **5.430 V** / 3.301 V | FAIL | **FAIL** (30) |
| 3.3 V çıkış limit dışında | `fail_3v3.yaml` | DMM: 5.008 V / **3.020 V** | FAIL | **FAIL** (30) |
| Multimetre ölçüm komutuna cevap vermiyor | `dmm_no_response.yaml` | `MEAS:VOLT:DC?` dialoğunda `r:` (cevap) yok. `*IDN?` cevaplanıyor, yani bağlantı var | ERROR | **ERROR** (50): `VI_ERROR_TMO`, 3.3 V ölçümü `SKIPPED`, PSU kapatıldı |
| *Ek:* PSU çıkışı kapanmıyor | `psu_output_stuck.yaml` | `psu_output_stuck` cihazı: `output` sadece `1` kabul ediyor, `OUTP 0` → `-100,"Command error"` | Kapatma hatası ayrıca ERROR | Kart **PASS**, adım 6 **ERROR**, plan **ERROR** (50) |

Bu senaryoların örnek çıktıları **[results/samples/](results/samples/)** altında.

PyVISA-sim'de "cevap vermeyen cihaz" şöyle elde ediliyor: bir dialogda `r:` anahtarı yoksa cihaz o sorguya cevap üretmiyor (`NoResponse`). Okuma da `IoTimeout` süresinin sonunda `VI_ERROR_TMO` ile bitiyor.

### Yeni senaryo eklemek
1. `sim\pass.yaml` dosyasını `sim\<yeni_ad>.yaml` olarak kopyalayın ve DMM cevaplarını değiştirin (ya da `resources:` altında farklı bir PSU cihazı seçin).
2. Senaryo Editor'daki açılır menüde kendiliğinden görünüyor. Komut satırında `run_scenario.ps1 -Scenario` listesine eklenmesi gerekiyor (`ValidateSet`), ya da doğrudan ayar dosyası ile seçilebiliyor.

### Canlı değişiklik örnekleri
| İstek | Nereden |
|---|---|
| 5 V üst limitini 5.0 V yap | Editor: plan parametresi `Limit5V_High`, CLI: `-e Limit5V_High=5.0` → PASS senaryosu FAIL oluyor |
| Giriş gerilimini 11.5 V yap | `InputVoltage` (sanal PSU 0–30 V kabul ediyor; 45 V girilirse cihaz reddediyor → adım 2 ERROR) |
| 5 V çıkışını 5.4 V yap | `sim\pass.yaml` → `+5.40000000E+00`. Editor açıkken bir sonraki çalıştırmada geçerli |
| DMM timeout'unu 500 ms yap | *Bench → Instruments → DMM → IO Timeout* → ERROR senaryosu daha hızlı bitiyor |
| DMM'nin VISA adresini değiştir | *Bench → Instruments → DMM → VISA Address* + YAML'daki `resources:` anahtarı |

---

## 9. Test sonuçlarının kaydedilmesi

`PsuTest/report.py` (`PsuReportListener`, Editor'da *Settings → Results* altında "PSU Rapor") her çalıştırmada iki dosya yazıyor:

- `results\<yyyyMMdd_HHmmss>_<senaryo>_<GENEL SONUÇ>.csv`: ayrıntılı kayıt, her ölçüm ya da kontrol bir satır
- `results\history.csv`: her çalıştırma bir satır (başlangıç, senaryo, genel sonuç, süre, hatalar, backend, rapor dosyası)

| Sütun | Örnek |
|---|---|
| `Timestamp` | `2026-12-20 22:10:33.512` |
| `Scenario` | `fail_5v`: PythonVisa backend'inden otomatik okunuyor, elle girilmiyor |
| `Step` | `4a. 5 V cikisini olc` |
| `Parameter` | `5V cikis gerilimi` |
| `Value`, `Unit` | `5.43`, `V` |
| `LowLimit`, `HighLimit` | `4.75`, `5.25` |
| `StepResult` | `PASS` / `FAIL` / `ERROR` / `SKIPPED` / `INFO` |
| `OverallResult` | Test planının genel sonucu (kapatma hatası dahil) |
| `ErrorMessage` | `5.4300 V limit disinda [4.75 .. 5.25] V`, `VisaIOError: VI_ERROR_TMO …` |

Ek olarak OpenTAP'in kendi oturum logları `<TapDir>\SessionLogs\` altında tutuluyor; buradaki SCPI trafiği `VerboseLoggingEnabled` ile ayrıntılı görülebiliyor.

---

## 10. Gerçek cihazlara geçiş

1. *PSU Board Simulasyonu → Simülasyonu kullan* kapatılır. Bu ayar artık PythonVisa backend'ine dokunmuyor; ancak backend **son seçilen YAML'ı** göstermeye devam ediyor, bu yüzden 2. adım gerekli.
2. VISA katmanı seçilir. PythonVisa'nın ayarları Editor'da gizli olduğu için `<TapDir>\Settings\PythonVisa.xml` dosyasında:
   - Sistemde kurulu gerçek VISA kullanılacaksa (Keysight IO Libraries, NI-VISA): `<LoadFirst>false</LoadFirst>` (ya da PythonVisa paketi kaldırılır).
   - PyVISA-py ile LAN/USB/Seri cihazlara VISA kurmadan bağlanılacaksa: `<Backend>@py</Backend>`.
3. *Bench → Instruments* altında gerçek VISA adresleri girilir.
4. Cihazın komutları farklıysa `ScpiPowerSupply` veya `ScpiMultimeter`'dan bir alt sınıf yazılıp ilgili metodlar ezilir; test adımları değişmez. Seçilen komutlar SCPI'nin yaygın alt kümesi: Keysight E36xx güç kaynaklarında `VOLT`, `CURR`, `OUTP` aynı; DAQ970A/34970A gibi tarama kartlı DMM'lerde `MEAS:VOLT:DC? (@kanal)` aynı.

---

## 11. Karşılaşılan problemler ve çözümler

| # | Problem | Çözüm |
|---|---|---|
| 1 | `winget install Keysight.OpenTAP` yönetici izni (UAC) penceresi onaylanamadığı için iptal oldu | Resmi `OpenTAP.TapPackage` (zip) indirilip kullanıcı klasörüne açıldı: yönetici izni gerektirmeyen taşınabilir kurulum. `setup.ps1` de böyle kuruyor. |
| 2 | PythonVisa, OpenTAP paket deposunda yok; README'si `dotnet build` istiyor ve makinede .NET SDK yok | `PythonVisa.Api.csproj` içinde hiç kaynak kod olmadığı görüldü; eklentinin bütün işi `PyVisa.py`'de. Python dosyası kendi `package.xml`'imizle paketlendi (`third_party/PythonVisa`), .NET SDK gerekmedi. |
| 3 | Bir çalıştırmada, cihazlar açılırken **bir kez** `VISAException: General error` oluştu. Sonraki 22 OpenTAP çalıştırmasında tekrarlanmadı | OpenTAP cihazları paralel açıyor; PythonVisa ise paylaşılan `_rm` değişkenini kilitsiz değiştiriyor. Saf Python'la yapılan eşzamanlılık testi (40 deneme) hatayı üretmedi, yani **neden kanıtlanamadı**. En güçlü aday olduğu için `viOpenDefaultRM` ve `viOpen` bir `RLock` ile seri hale getirildi (savunma amaçlı). Ayrıntı: [third_party/PythonVisa/PATCHES.md](third_party/PythonVisa/PATCHES.md) |
| 4 | PythonVisa'nın backend ayarı Editor'da gizli (`Browsable(False)`). PyVISA da kütüphaneyi YAML yoluna göre süreç boyunca önbellekte tuttuğu için Editor açıkken YAML değişikliği görülmüyor | `PsuTest/simulation.py`: görünür bir senaryo menüsü ve `ITestPlanRunMonitor` kancası. Her çalıştırmadan önce backend ayarlanıyor ve `pyvisa.highlevel.VisaLibraryBase._registry` önbelleğinden PyVISA-sim kütüphaneleri çıkarılıyor. |
| 5 | pythonnet, alt adımları `ITestStep` arayüzü olarak döndürüyor; Python özelliklerine (`AlwaysRun`, `ErrorMessage`) `getattr` ile ulaşılamıyor | Özellikler OpenTAP reflection API'si (`TypeData.GetTypeData(step).GetMember(...)`) ile okunuyor. |
| 6 | Editor planı kaydederken çıktı alanlarını (`Measured`) da plan dosyasına yazıyordu | Çıktı alanları `XmlIgnore` ile kayıt dışı bırakıldı. |
| 7 | PyVISA-sim'de çıkışı kapanmayan PSU tanımlanırken `default: 0` geçerli değerler listesinde (`valid: [1]`) olmadığı için YAML yüklenmedi | Senaryo gerçekçi bir arızaya çevrildi: yapışık çıkış rölesi, çıkış hep açık (`default: 1`). |
| 8 | Windows PowerShell 5: `-Encoding utf8` dosyalara BOM ekliyor (`.gitignore`'u bozdu). `$ErrorActionPreference = "Stop"` iken `tap`'ın stderr'e yazdığı ERROR logları ölümcül hata sayılıp çıktı yarıda kesiliyordu | Dosyalar BOM'suz UTF-8'e çevrildi. Betiklerde `tap` çağrıları "Continue" modunda yapılıyor. |
| 9 | Küçük API farkları: `TestPlan.Name` salt okunur; `TraceSource.Info` bir extension metodu; ComponentSettings dosyası `Settings\<Display grubu>\<ad>.xml` altında | `OpenTap.Log.Info(kaynak, mesaj)` kullanıldı; ayar yolu `ComponentSettings.GetSaveFilePath` ile doğrulandı. |

Test planı, XML elle yazılmadan, OpenTAP API'si ile (`TestPlan`, `ParameterExtensions.Parameterize`, `TestPlan.Save`) geçici bir CLI eylemiyle oluşturuldu. Bu sayede dosya OpenTAP'in kendi biçiminde ve harici parametreleriyle birlikte çıktı. Sonraki değişiklikler doğrudan `.TapPlan` dosyası ya da Editor üzerinden yapılıyor.

---

## 12. Bilinen kısıtlamalar ve yapılmayanlar

- **Sanal cihazlar birbirine dinamik olarak bağlı değil** (ödevde zorunlu değil). DMM'nin okuduğu değerler senaryo dosyasında sabit. PSU çıkışı kapalıyken ya da giriş gerilimi 11 V iken de DMM aynı değeri döndürüyor. Daha gerçekçi bir model için PyVISA-sim yerine küçük bir TCP SCPI sunucusu (bir DUT modeliyle) yazılabilir.
- **Kurulum betikleri yalnızca Windows için.** OpenTAP, Python eklentisi ve PyVISA Linux'ta da çalışıyor, ama `setup.ps1` ve `run_scenario.ps1` PowerShell betikleri; Linux için eşdeğer bir `setup.sh` yazılmadı.
- **Temiz kurulum testi:** `setup.ps1` boş bir OpenTAP klasörüne kurularak test edildi. Ancak test edilen makinede Python paketleri zaten kuruluydu, yani pip'in sıfırdan indirmesi ayrıca denenmedi.
- **PythonVisa'nın kaynak arama fonksiyonları (`viFindRsrc`/`viFindNext`) upstream'de çalışmıyor.** VISA kaynaklarını listeleme özellikleri kullanılamıyor; adresler elle giriliyor.
- **Tek seferlik açılış hatası** (§11, madde 3): yama sonrasında tekrar görülmedi, ama nedeni kesin olarak kanıtlanmadı.
- **Grafik Editor lisans istiyor** (Community lisansı ücretsiz). CLI ve TUI lisanssız.
- Arayüz metinleri ve log mesajları, konsol kodlama sorunlarını önlemek için Türkçe karakter kullanılmadan yazıldı.
- Gerçek bir cihazla test edilmedi; gerçek cihaza geçiş adımları §10'da.

---

## 13. Repo yapısı

```
├─ PsuTest/                      OpenTAP Python eklentisi
│  ├─ instruments.py             haberleşme katmanı: ScpiPowerSupply, ScpiMultimeter
│  ├─ steps.py                   test mantığı: SafeTestSequence + adım 1-6
│  ├─ report.py                  Result Listener → CSV
│  └─ simulation.py              Editor senaryo menüsü + ITestPlanRunMonitor
├─ plans/PsuBoardTest.TapPlan     OpenTAP test planı
├─ sim/                          PyVISA-sim YAML konfigürasyonları (senaryolar)
├─ settings/                     OpenTAP ayar şablonları ({REPO} yer tutuculu)
├─ scripts/
│  ├─ setup.ps1                  kurulum
│  └─ run_scenario.ps1           senaryo seçip çalıştırma
├─ docs/SCPI_Commands.md          kullanılan SCPI komutları
├─ results/samples/              5 senaryonun örnek sonuçları
├─ third_party/PythonVisa/       PythonVisa (MIT) + yerel yama
└─ requirements.txt              Python paketleri
```

---

*Geliştirme sürecinde yapay zekâ asistanı (Claude) kullanıldı. Ödev metninde serbest bırakılmış.*
