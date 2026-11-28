# timeline

**Birden çok log kaynağından tek bir olay zaman çizelgesi üretir.**

Bir olay incelemesinde (incident response) ilk soru: *"ne, hangi sırayla oldu?"*
Loglar farklı formatlarda, farklı dosyalarda, farklı zaman dilimlerinde.
`timeline` hepsini tek kronolojik çizelgeye indirger.

Sıfır harici bağımlılık.

## Kurulum

```bash
git clone https://github.com/grbqq/timeline.git
cd timeline
# bağımlılık yok
```

## Kullanım

```bash
# bir dizindeki tüm logları birleştir
python -m timeline build logs/

# birden çok dosya
python -m timeline build auth.log app.log fw.log

# Markdown / HTML raporu
python -m timeline build logs/ --format markdown --out olaylar.md
python -m timeline build logs/ --format html --out rapor.html

# yalnızca uyarı ve üstü
python -m timeline build logs/ --min-level warn

# zaman aralığı
python -m timeline build logs/ --since "2026-11-29 10:00" --until "2026-11-29 11:00"

# metin ara
python -m timeline build logs/ --grep "203.0.113.9"

# yalnızca belirli bir dosya
python -m timeline build logs/ --source auth

# JSON
python -m timeline build logs/ --json

# desteklenen zaman biçimleri
python -m timeline formats
```

## Örnek çıktı

Üç farklı log dosyası (syslog, ISO-8601 uygulama logu, firewall logu):

```
aralık: 2026-11-29T10:00:01 → 2026-11-29T10:00:11 (10 sn)
olay  : 8 / 8 · dosya: 3

[i] 10:00:01         auth.log   web01 sshd[1234]: Failed password for root from 203.0.113.9
[i] 10:00:02 (+1s)   fw.log     firewall BLOCK src=203.0.113.9 dst=10.0.0.5:22
[i] 10:00:03 (+1s)   auth.log   web01 sshd[1234]: Failed password for admin from 203.0.113.9
[i] 10:00:05 (+2s)   app.log    login attempt user=root ip=203.0.113.9
[i] 10:00:07 (+1s)   auth.log   web01 sshd[1234]: Accepted publickey for naim
[!] 10:00:09 (+2s)   app.log    suspicious path traversal /../../etc/passwd
[i] 10:00:10         fw.log     firewall BLOCK src=203.0.113.9 dst=10.0.0.5:80
[x] 10:00:11 (+1s)   app.log    db connection refused
```

Bu çizelge tek bakışta saldırı zincirini gösterir: aynı IP'den başarısız
SSH denemeleri → firewall blokları → web uygulamasında path traversal.

## Desteklenen zaman biçimleri

| Biçim | Örnek |
|---|---|
| ISO 8601 + ms + Z | `2026-11-29T10:00:01.123Z` |
| ISO 8601 + Z | `2026-11-29T10:00:01Z` |
| ISO 8601 + offset | `2026-11-29T10:00:01+03:00` |
| ISO + ms | `2026-11-29 10:00:01.500` |
| ISO | `2026-11-29 10:00:01` |
| Gün/Ay/Yıl | `29/11/2026 10:00:01` |
| Ay/Gün/Yıl | `11/29/2026 10:00:01` |
| Syslog (yıl yok) | `Nov 29 10:00:01` |
| Epoch | `1700000000` |

**Zaman dilimi:** offset içeren damgalar UTC'ye çevrilir. Offset'siz
damgalar UTC kabul edilir (belgelenmiş varsayım).

**Syslog yılı:** `Nov 29 10:00:01` gibi satırlarda yıl yoktur. Varsayılan
olarak içinde bulunulan yıl kullanılır; `--year 2025` ile sabitlenebilir.
Gelecekteki bir tarih çıkarsa otomatik olarak bir önceki yıla düşülür.

## Özellikler

- **Kronolojik sıralama** — kaynaklar arası birleştirme
- **Seviye çıkarma** — TRACE/DEBUG/INFO/WARN/ERROR/CRITICAL/ALERT/FATAL
- **Zaman farkı** — konsol çıktısında `(+2s)` olarak olaylar arası süre
- **Filtreler** — seviye, zaman aralığı, kaynak adı, metin araması
- **Üç çıktı biçimi** — konsol, Markdown (tablo), HTML (koyu tema, seviye renkleri)
- **Satır referansı** — her olay `dosya:satır` olarak izlenebilir

## Neden JSON değil de satır tabanlı?

`json` formatlı loglar da çalışır (zaman damgası metin içinde geçiyorsa).
Ama asıl hedef **karışık ve eski** loglar: syslog, nginx, sshd, uygulama
logları. Bunlar yapılandırılmamıştır ve hepsinin zaman biçimi farklıdır.

## Test

```bash
python -m pytest tests/ -q      # 36 test
```

Testler 9 zaman biçimini, seviye çıkarmayı, çoklu kaynak birleştirmeyi ve
tüm filtreleri doğrular.

## Sınırlar

- Zaman damgası **olmayan** satırlar atlanır (sayısı raporlanır)
- Çok satırlı log kayıtları (stack trace) tek tek satır sayılır
- Offset'siz damgalar UTC kabul edilir — yerel saat varsayımı yapılmaz
- Karmaşık gömülü formatlar (EVTX, JSON iç içe) için `logslice` ile önce
  düzleştirme yapılması önerilir
- 500.000 olaydan sonra keser (`max_events`)

## İlgili

- [logslice](https://github.com/grbqq/logslice) — EVTX/JSON loglarını düzleştir, sonra buraya ver
- [logmask](https://github.com/grbqq/logmask) — zaman çizelgesini paylaşmadan önce hassas veriyi temizle

## Lisans

MIT
