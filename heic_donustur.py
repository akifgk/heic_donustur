#!/usr/bin/env python3
"""iPhone'dan gelen HEIC/HEIF fotoğrafları toplu olarak JPEG veya PNG'ye çevirir.

Kullanım:
    python heic_donustur.py KLASOR                  # alt klasörler dahil, yanına .jpg yazar
    python heic_donustur.py KLASOR --format png     # PNG ister
    python heic_donustur.py KLASOR --cikti D:/Cikti  # ağaç yapısını koruyarak başka klasöre
    python heic_donustur.py KLASOR --sil            # başarılı çevirimden sonra orijinali siler
    python heic_donustur.py KLASOR --dene           # ne yapacağını söyler, dokunmaz

EXIF (çekim tarihi, konum, kamera) korunur; yön bilgisi piksellere işlenir; dosyanın
değiştirilme zamanı orijinalinkiyle eşitlenir ki Windows'ta sıralama bozulmasın.
"""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

from PIL import Image, ImageOps
import pillow_heif

pillow_heif.register_heif_opener()

# Windows konsolu cp1254 olabilir; Türkçe çıktı kırılmasın. Pencereli exe'de (pyinstaller
# --windowed) konsol yoktur, akışlar None gelir; o durumda dokunma.
for _akis in (sys.stdout, sys.stderr):
    if _akis is not None and hasattr(_akis, "reconfigure"):
        _akis.reconfigure(errors="replace")

UZANTILAR = {".heic", ".heif", ".hif"}
EXIF_IFD, MAKERNOTE = 0x8769, 37500
JPEG_EXIF_SINIRI = 65533  # JPEG'de EXIF tek bir APP1 bölümüne sığmak zorunda


def tara(kok: Path) -> list[Path]:
    """Klasördeki (alt klasörler dahil) HEIC/HEIF dosyalarını sıralı döndürür."""
    return sorted(f for f in kok.rglob("*") if f.is_file() and f.suffix.lower() in UZANTILAR)


def hedef_yol(kaynak: Path, kok: Path, cikti: Path | None, uzanti: str) -> Path:
    if cikti is None:
        return kaynak.with_suffix(uzanti)
    return (cikti / kaynak.relative_to(kok)).with_suffix(uzanti)


def hedefleri_ayir(hedefler: list[Path]) -> list[Path]:
    """Aynı yola düşen çıktıları "ad (2).jpg" diye ayırır; yoksa ikincisi ilkini ezer.
    Örnek: IMG_1.HEIC ile IMG_1.HEIF. Sıra aynıysa sonuç da aynıdır."""
    anahtar = lambda y: os.path.normcase(y)  # noqa: E731  (Windows büyük/küçük harf ayırmaz)
    istenen = {anahtar(h) for h in hedefler}
    verilen: set[str] = set()
    sonuc = []
    for h in hedefler:
        aday, n = h, 2
        while anahtar(aday) in verilen or (aday != h and anahtar(aday) in istenen):
            aday = h.with_name(f"{h.stem} ({n}){h.suffix}")
            n += 1
        verilen.add(anahtar(aday))
        sonuc.append(aday)
    return sonuc


def _jpeg_exif(exif: bytes) -> bytes:
    """JPEG sınırını aşan EXIF'ten yalnız üreticiye özel MakerNote bloğunu çıkarır;
    tarih, konum ve kamera bilgisi kalır."""
    if len(exif) <= JPEG_EXIF_SINIRI:
        return exif
    e = Image.Exif()
    e.load(exif)
    e.get_ifd(EXIF_IFD).pop(MAKERNOTE, None)
    return e.tobytes()


def _rgb_yap(img: Image.Image) -> Image.Image:
    """JPEG saydamlık tutmaz; saydam yerler siyah değil beyaz olsun."""
    if not img.has_transparency_data:
        return img.convert("RGB")
    rgba = img.convert("RGBA")
    zemin = Image.new("RGB", img.size, "white")
    zemin.paste(rgba, mask=rgba.getchannel("A"))
    return zemin


def cevir(kaynak: Path, hedef: Path, fmt: str, kalite: int) -> None:
    gecici = hedef.with_name(hedef.name + ".part")
    with Image.open(kaynak) as img:
        img = ImageOps.exif_transpose(img)  # yönü piksellere işle, Orientation etiketini sıfırla
        exif = img.info.get("exif")
        kayit = {}
        if exif:
            kayit["exif"] = _jpeg_exif(exif) if fmt == "jpeg" else exif
        # iPhone Display P3 çeker; profil yazılmazsa renkler sRGB sanılıp soluk görünür.
        # Pillow bunu PNG'de kendisi taşır, JPEG'de taşımaz.
        if img.info.get("icc_profile"):
            kayit["icc_profile"] = img.info["icc_profile"]
        if fmt == "jpeg":
            if img.mode not in ("RGB", "L"):
                img = _rgb_yap(img)
            kayit.update(quality=kalite, optimize=True)
        else:  # png
            kayit.update(compress_level=6)
        hedef.parent.mkdir(parents=True, exist_ok=True)
        try:
            img.save(gecici, format=fmt.upper(), **kayit)
            st = kaynak.stat()
            os.utime(gecici, (st.st_atime, st.st_mtime))
            os.replace(gecici, hedef)
        except BaseException:  # disk doldu, hedef kilitli, Ctrl+C: yarım dosya bırakma
            gecici.unlink(missing_ok=True)
            raise


def _kalite(metin: str) -> int:
    deger = int(metin)
    if not 1 <= deger <= 100:
        raise argparse.ArgumentTypeError("1 ile 100 arasında olmalı")
    return deger


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("klasor", type=Path, help="taranacak klasör (alt klasörler dahil)")
    p.add_argument("--format", choices=["jpeg", "png"], default="jpeg")
    p.add_argument("--kalite", type=_kalite, default=92, help="JPEG kalitesi, 1-100 (varsayılan 92)")
    p.add_argument("--cikti", type=Path, help="çıktı klasörü; verilmezse orijinalin yanına yazar")
    p.add_argument("--sil", action="store_true", help="başarılı çevirimden sonra orijinali sil")
    p.add_argument("--zorla", action="store_true", help="hedef varsa üstüne yaz")
    p.add_argument("--dene", action="store_true", help="hiçbir şey yazma, sadece listele")
    a = p.parse_args()

    kok: Path = a.klasor.resolve()
    if not kok.is_dir():
        print(f"klasör yok: {kok}", file=sys.stderr)
        return 2
    uzanti = ".jpg" if a.format == "jpeg" else ".png"

    dosyalar = tara(kok)
    if not dosyalar:
        print("HEIC/HEIF dosyası bulunamadı.")
        return 0

    ok = atlandi = hata = silinemedi = 0
    hedefler = hedefleri_ayir([hedef_yol(d, kok, a.cikti, uzanti) for d in dosyalar])
    for i, (kaynak, hedef) in enumerate(zip(dosyalar, hedefler), 1):
        etiket = f"[{i}/{len(dosyalar)}] {kaynak.relative_to(kok)}"
        if hedef.exists() and not a.zorla:
            atlandi += 1
            print(f"{etiket}  -> atlandı (var: {hedef.name})")
            continue
        if a.dene:
            print(f"{etiket}  -> {hedef}")
            continue
        try:
            cevir(kaynak, hedef, a.format, a.kalite)
        except Exception as e:  # noqa: BLE001
            hata += 1
            print(f"{etiket}  -> HATA: {e}", file=sys.stderr)
            continue
        ok += 1
        if a.sil:
            try:
                kaynak.unlink()
            except OSError as e:  # kilitli/salt okunur dosya kalan fotoğrafları durdurmasın
                silinemedi += 1
                print(f"{etiket}  -> çevrildi ama orijinal silinemedi: {e}", file=sys.stderr)
                continue
        print(f"{etiket}  -> {hedef.name}")

    print(f"\nbitti: {ok} çevrildi, {atlandi} atlandı, {hata} hata"
          + (f", {silinemedi} orijinal silinemedi" if silinemedi else "")
          + (" (deneme modu)" if a.dene else ""))
    return 1 if hata or silinemedi else 0


if __name__ == "__main__":
    sys.exit(main())
