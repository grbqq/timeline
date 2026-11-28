"""timeline — birden çok log kaynağından olay zaman çizelgesi üretir.

Bir olay incelemesinde (incident response) ilk iş: "ne, hangi sırayla oldu?"
Loglar farklı formatlarda, farklı zaman dilimlerinde, farklı dosyalarda.

timeline:
  1. her satırdan zaman damgası + seviye + mesaj çıkarır
  2. zaman dilimlerini UTC'ye normalize eder
  3. kaynağa göre etiketler
  4. kronolojik sıraya dizer
  5. Markdown / HTML / JSON çıktısı verir

Sıfır harici bağımlılık.
"""

__version__ = "0.1.0"
