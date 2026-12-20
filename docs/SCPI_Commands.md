# Kullanılan SCPI komutları

Bu listedeki komutların hepsi `PsuTest/instruments.py` içinde tanımlı; test adımları SCPI metnini doğrudan kullanmıyor.
Sanal cihazların bu komutlara verdiği cevaplar `sim/*.yaml` dosyalarında tanımlı.

**Bağlantı:** VISA `TCPIP0::<ip>::5025::SOCKET` (raw socket). Gönderilen ve alınan mesajlar `\n` ile bitiyor.
OpenTAP `ScpiInstrument`, cihazı açarken kendiliğinden `*IDN?` ve `*CLS` gönderiyor (`SendIDNOnConnect` ve `SendCLSOnConnect` ayarları).
`SendClearOnConnect` ayarı açıksa bunlardan önce bir VISA device clear (`viClear`) gönderiliyor.

## Ortak komutlar (IEEE 488.2, iki cihazda da var)

| Komut | Tür | Cevap örneği | Nerede kullanılıyor | Açıklama |
|---|---|---|---|---|
| `*IDN?` | sorgu | `ANTSIS-SIM,PSU-3005,SN-PSU-0001,1.0.0` | bağlantı açılırken, Adım 1 | Üretici, model, seri no, firmware |
| `*RST` | komut | (cevap yok) | Adım 2 (`Once *RST/*CLS` açıksa) | Cihazı varsayılan duruma getirir |
| `*CLS` | komut | (cevap yok) | bağlantı açılırken, Adım 2 | Hata kuyruğunu ve durum yazmaçlarını temizler |
| `SYST:ERR?` | sorgu | `+0,"No error"` / `-100,"Command error"` | Adım 2, 3, 6 | Hata kuyruğundan bir kayıt okur. Kuyruk `+0` dönene kadar okunuyor (`read_errors`) |

## DC güç kaynağı (`ScpiPowerSupply`)

| Komut | Tür | Parametre / cevap | Metod | Adım |
|---|---|---|---|---|
| `VOLT <V>` | komut | `VOLT 12.0000`; geçerli aralık 0–30 V | `set_voltage()` | 2 |
| `VOLT?` | sorgu | `+1.2000E+01` | `get_voltage_setting()` | 2 (geri okuma doğrulaması) |
| `CURR <A>` | komut | `CURR 0.5000`; geçerli aralık 0–5 A | `set_current_limit()` | 2 |
| `CURR?` | sorgu | `+5.0000E-01` | `get_current_limit()` | 2 (geri okuma doğrulaması) |
| `OUTP 1` / `OUTP 0` | komut | — | `set_output()` | 3 (aç), 6 (kapat), fail-safe kapatma |
| `OUTP?` | sorgu | `1` / `0` | `is_output_on()` | 3, 6 (gerçekten açıldı/kapandı mı?) |

## Dijital multimetre (`ScpiMultimeter`)

| Komut | Tür | Cevap | Metod | Adım |
|---|---|---|---|---|
| `MEAS:VOLT:DC? (@101)` | sorgu | `+5.01200000E+00` | `measure_dc_voltage(101)` | 4a (5 V çıkış) |
| `MEAS:VOLT:DC? (@102)` | sorgu | `+3.29700000E+00` | `measure_dc_voltage(102)` | 4b (3.3 V çıkış) |

Kanal numaraları sabit kodlanmış değil; ölçüm adımının `DMM kanalı` ayarından geliyor.

## Hatalı durumlar ve nasıl ele alındıkları

| Durum | Cihaz davranışı | Yazılımın tepkisi |
|---|---|---|
| Sınır dışı değer (`VOLT 45.0000`) veya bilinmeyen komut | Cevap yok; kuyruğa `-100,"Command error"` yazılır, ayar değişmez | `check_errors()` / geri okuma uyuşmazlığı → adım **ERROR** |
| Ölçüm komutuna cevap gelmiyor (`dmm_no_response`) | Cevap yok | `IoTimeout` (varsayılan 2000 ms) dolunca `VI_ERROR_TMO` → adım **ERROR**, kalan ölçümler atlanır |
| Çıkış kapanmıyor (`psu_output_stuck`) | `OUTP 0` reddedilir, `OUTP?` = `1` | Adım 6 **ERROR**, hata mesajına cihazın hata kuyruğu eklenir, plan sonucu **ERROR** |
| Sayı olmayan ölçüm cevabı | — | `InstrumentError` → adım **ERROR** |

## Gerçek cihaza geçiş notu
Komutlar SCPI-1999'un yaygın alt kümesinden seçildi. Örneğin Keysight E36xx güç kaynaklarında aynı komutlar,
34970A/DAQ970A tarama kartlı multimetrelerde aynı `MEAS:VOLT:DC? (@kanal)` sözdizimi bulunuyor.
Komutları farklı olan bir cihaz için `ScpiPowerSupply` veya `ScpiMultimeter`'dan bir alt sınıf yazıp
ilgili metodları ezmek yeterli; test adımları değişmez.
