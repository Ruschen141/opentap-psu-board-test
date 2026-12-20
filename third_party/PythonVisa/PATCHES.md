# PythonVisa — yerel değişiklikler

Kaynak: https://github.com/opentap/PythonVisa, commit `4501b527` (26.05.2023), MIT lisansı (`LICENSE`).

## 1. Paketleme (yalnızca Python)
Upstream `package.xml`, `PythonVisa.Api.dll` dosyasını da pakete koyuyor. Bu dll, içinde hiç `.cs` dosyası olmayan
boş bir C# projesinden derleniyor; projenin tek işi derleme sırasında bağımlılıkları çekmek. Bu yüzden
paket burada sadece `PyVisa.py` ile oluşturuluyor ve .NET SDK gerekmiyor. PythonVisa, OpenTAP paket
deposunda (packages.opentap.io) yayınlanmış değil.

## 2. Eşzamanlı açılış kilidi (`threading.RLock`)
OpenTAP, test planı başlarken cihazları **paralel** açıyor. Upstream `viOpenDefaultRM`, her çağrıda paylaşılan
`PyVisa._rm` değişkenine yeni bir `ResourceManager` atıyor ve bunu kilitsiz yapıyor. `viOpen` de bu değişkeni kullanıyor.

Geliştirme sırasında bir çalıştırmada, cihazlar açılırken `VISAException: General error` /
`Error while opening resource "DMM ..."` hatası **bir kez** görüldü. Sonraki 22 OpenTAP çalıştırmasında tekrarlanmadı.
Saf Python'la yapılan bir eşzamanlılık testi de (`ResourceManager` + `open`, 2 thread, 40 deneme) hatayı
üretmedi. Kesin neden kanıtlanamadı. En güçlü aday bu kilitsiz paylaşılan durum olduğu için
`viOpenDefaultRM` ve `viOpen` bir `RLock` ile seri hale getirildi; bu savunma amaçlı bir değişiklik.

## Upstream'de bilinen, burada düzeltilmeyen sorunlar
Bu projede kullanılmadıkları için düzeltilmedi:
- `viFindNext` bir taslak (stub); `viFindRsrc` içindeki `_foundLists[...]` ifadesi bir atama değil.
- `viParseRsrc` / `viParseRsrcEx` tanımsız bir `StatusCode` adını döndürüyor.
