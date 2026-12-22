"""Settings files named in the game's language (plan block U4, after F2: "ajustes.ini" wasn't found), and that 00B's
protections hold in those languages too: templates, copies, saved games and what nothing tells apart are never taken.

Plain script: python3 tests/test_local_names.py. Fictional files in temporary folders."""
import os
import shutil
import sys
import tempfile
import traceback
import unicodedata
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "py_modules"))
from advisor import discovery as D  # noqa: E402

TMP = Path(tempfile.mkdtemp(prefix="sweetspot-names-"))
INI = "[Graphics]\nShadowQuality=High\nTextureQuality=High\nReflectionQuality=High\nVSync=true\n"
TESTS, _n = [], [0]

SETTINGS = {
    "es": ["ajustes.ini", "Configuración.cfg", "opciones.txt", "gráficos.ini", "AjustesGraficos.ini", "pantalla.ini"],
    "pt": ["configurações.ini", "definições.cfg", "opções.ini"], "fr": ["Paramètres.ini", "réglages.cfg", "affichage.ini"],
    "it": ["impostazioni.ini", "opzioni.cfg", "configurazione.ini"], "de": ["Einstellungen.ini", "Grafik.cfg", "Anzeigeoptionen.ini", "Spieleinstellungen.ini"],
    "nl": ["instellingen.ini"], "pl": ["ustawienia.ini", "opcje.cfg"], "cs": ["nastavení.ini"], "tr": ["ayarlar.ini"],
    "sv": ["inställningar.ini"], "da": ["indstillinger.ini"], "no": ["innstillinger.ini"], "fi": ["asetukset.ini"],
    "hu": ["beállítások.ini"], "ro": ["setări.ini"], "id": ["pengaturan.ini"], "ru": ["настройки.ini", "Параметры.cfg", "графика.ini"],
    "uk": ["налаштування.ini"], "el": ["ρυθμίσεις.ini"], "ja": ["設定.ini", "グラフィック設定.ini", "オプション.cfg"],
    "zh": ["设置.ini", "設定檔.ini", "画质选项.cfg"], "ko": ["설정.ini", "그래픽 옵션.cfg"], "ar": ["إعدادات.ini"], "he": ["הגדרות.ini"], "th": ["การตั้งค่า.ini"],
}
# every language whose settings are known must also know a copy, a default and a saved game
DECOYS = {
    "es": ("ajustes - copia", "ajustes_por_defecto", "ajustes_partida1", "ajustes_de_fabrica", "ajustes iniciales", "PlantillaAjustes", "configuración predeterminada"),
    "pt": ("opções - cópia", "definições padrão", "definições_partida_guardada", "opções - copia (2)"), "fr": ("réglages - copie", "paramètres par défaut", "paramètres_sauvegarde", "paramètres_usine"),
    "it": ("impostazioni - copia", "impostazioni predefinite", "opzioni_salvataggio"), "de": ("Einstellungen - Kopie", "Standardeinstellungen", "Einstellungen Spielstand", "Einstellungen_Vorgabe", "Einstellungen_alt", "Einstellungen Standard", "Vorlage_Grafik"),
    "nl": ("instellingen - kopie", "standaard instellingen", "opgeslagen instellingen"), "pl": ("ustawienia - kopia", "ustawienia domyślne", "ustawienia_zapis"),
    "cs": ("nastavení - kopie", "výchozí nastavení", "uložené nastavení"), "tr": ("ayarlar - kopya", "varsayılan ayarlar", "ayarlar_kayıt"), "sv": ("inställningar - kopia", "standardinställningar", "sparade inställningar"),
    "da": ("indstillinger - Kopi", "standard indstillinger", "gemte indstillinger"), "no": ("innstillinger - Kopi", "standard innstillinger", "lagrede innstillinger"), "fi": ("asetukset - Kopio", "oletusasetukset", "tallennus_asetukset"),
    "hu": ("beállítások - másolat", "alapértelmezett beállítások", "mentés_beállítások"), "ro": ("setări - Copiere", "setări implicite", "setări salvate"), "id": ("pengaturan - Salinan", "pengaturan bawaan", "pengaturan tersimpan"),
    "ru": ("настройки — копия", "настройки по умолчанию", "настройки сохранение", "стандартные настройки"), "uk": ("налаштування - копія", "налаштування за замовчуванням", "налаштування збереження"),
    "el": ("ρυθμίσεις - Αντίγραφο", "ρυθμίσεις προεπιλογή", "ρυθμίσεις αποθήκευση"), "ja": ("設定 - コピー", "設定_既定", "セーブ設定", "設定 - 複製", "標準設定"), "zh": ("设置_备份", "默认设置", "存档设置", "設定 - 副本"),
    "ko": ("설정_백업", "기본값 설정", "저장 설정"), "ar": ("إعدادات - نسخة", "إعدادات افتراضية", "إعدادات حفظ"), "he": ("הגדרות - עותק", "הגדרות ברירת מחדל", "הגדרות שמורות"), "th": ("การตั้งค่า - สำเนา", "การตั้งค่าเริ่มต้น", "การตั้งค่า บันทึก"),
}


def test(f):
    TESTS.append(f)
    return f


def eq(a, b, what=""):
    assert a == b, f"{what}: {a!r} != {b!r}"


def game(files, mtimes=None):
    """A game's prefix with these files under AppData/Local: {relative path: contents}. → what a search takes."""
    _n[0] += 1
    pfx = TMP / f"{_n[0]}/pfx"
    for rel, text in files.items():
        p = pfx / "drive_c/users/steamuser/AppData/Local/Faro" / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text)
        t = (mtimes or {}).get(rel, 1_700_000_000)
        os.utime(p, (t, t))
    why = {}
    best, _ = D.choose(D.discover(pfx, None), None, 0, why)
    return (best["file"].rsplit("/Faro/", 1)[1] if best else None), why.get("reason")


@test
def a_settings_file_in_its_language_is_found():
    for lang, names in SETTINGS.items():
        for n in names:
            eq(game({n: INI})[0], n, lang)
            eq(game({n.upper() if n.isascii() else n: INI})[0] is not None, True, lang)
            nfd = unicodedata.normalize("NFD", n)  # (as macOS and some archives write accents)
            eq(game({nfd: INI})[0], nfd, (lang, "decomposed"))


@test
def copies_defaults_and_saved_games_in_every_language_are_never_taken():
    """Alone, or next to the real file and newer than it."""
    eq(set(DECOYS), set(SETTINGS), "a language known by halves")
    for lang, names in DECOYS.items():
        real = SETTINGS[lang][0]
        for n in names:
            n += ".ini"
            eq(game({n: INI})[0], None, (lang, n))
            eq(game({n: INI, real: INI}, {n: 1_700_009_000})[0], real, (lang, n, "newer"))
    for n in ("settings - copia.ini", "options - copie.ini", "graphics - Kopie (2).ini", "config - コピー.ini"):  # what a file manager calls it
        eq(game({n: INI})[0], None, n)
    for d in ("Plantillas", "Copia de seguridad", "Vorlagen", "Шаблоны", "バックアップ", "备份"):
        eq(game({f"{d}/ajustes.ini": INI})[0], None, d)
    for d in ("Partidas guardadas", "Sauvegardes", "Salvataggi", "Spielstände", "Сохранения", "存档"):
        eq(game({f"{d}/ajustes.ini": INI})[0], None, d)


CLEAR = ["Copias/ajustes.ini", "Copia/ajustes.ini", "Partidas guardadas/ajustes_video.ini", "configuración_partida1.ini", "ajustes_partida1_video.ini",  # (review of 461fe58)
         "Copia (2)/ajustes_video.ini", "Kopien/Videoeinstellungen.ini", "Copies/config.ini", "コピー/設定.ini", "Partidas guardadas/config.ini", "Juegos guardados/settings.ini",
         "Partida 1/ajustes_video.ini", "Sauvegardes/config.ini", "Spielstände/Videoeinstellungen.ini", "存档/config.ini", "Сохранения/video.ini",
         "config_partida_02.ini", "PartidaGuardadaVideo.ini", "config_partida_guardada.ini", "video_sauvegarde.ini", "partie3_config.ini", "Videoeinstellungen_Spielstand.ini",
         "config_partita2.ini", "video_salvataggio.ini", "сохранение2_config.ini", "セーブ1_config.ini", "存档_config.ini", "저장1_video.ini", "ajustes_video_ranura2.ini",
         "Gemte spil/indstillinger.ini", "Lagrede spill/innstillinger.ini", "Sparade spel/inställningar.ini", "Tallennukset/asetukset.ini", "Mentések/beállítások.ini", "Salvări/setări.ini",
         "Αποθηκεύσεις/ρυθμίσεις.ini", "保存/设置.ini", "保存/設定.ini", "حفظ/إعدادات.ini", "Partidas guardadas 1/ajustes.ini", "Partida guardada 3/ajustes.ini",
         "Mis partidas guardadas/ajustes.ini", "Ranura 1/ajustes.ini", "Slot 2/ajustes.ini", "Copia1/ajustes.ini", "Copia de seguridad 2023-12-01/ajustes.ini",
         "Copia de config.ini", "Kopie von config.ini", "config_copia1.ini", "copia de ajustes.ini", "config_partida_007.ini", "config_partida20.ini",
         "config_guardado_1.ini", "Autoguardado/config.ini", "autoguardado_video.ini", "Guardado 1/ajustes.ini", "保存1_config.ini",
         "Ranura 21/ajustes.ini", "Slot 100/ajustes.ini", "configuración_partida21.ini", "config_partida_60.ini", "partita90_config.ini", "ajustes_ranura100.ini", "config_slot33.ini",
         "Partida 250/ajustes_video.ini", "Emplacement 1000/config.ini", "config_partida_0001.ini", "partida2147_video.ini", "スロット21/設定.ini", "セーブ120_config.ini",
         "Ranura 1 - Ana/ajustes.ini", "Slot 1 auto/ajustes.ini", "Ranura n21/ajustes.ini", "Ranura nº 21/ajustes.ini", "21 Ranura/ajustes.ini", "ajustes_slot_A.ini"]


@test
def clear_evidence_counts_whatever_english_word_the_name_has():
    """A folder named only as copies or saved games, or a numbered slot: "video" or "config" in the file's name doesn't
    undo it. Alone, next to an older real file, and in what a session or Learn sees change."""
    for i, n in enumerate(CLEAR):
        eq(game({n: INI})[0], None, (n, "alone"))
        for real in ("ajustes.ini", "settings.ini"):
            eq(game({n: INI, real: INI}, {n: 1_700_009_000})[0], real, (n, "newer than the real one"))
        pfx = TMP / f"clear{i}/pfx"
        base = pfx / "drive_c/users/steamuser/AppData/Local/Faro"
        (base / n).parent.mkdir(parents=True)
        before = D.snapshot(pfx, None)
        (base / n).write_text(INI)
        eq(D.passive_pick(D.learn(before, pfx, None, True)), None, (n, "at close"))
        (base / "ajustes.ini").write_text(INI)
        got = D.pick_observed(D.learn(before, pfx, None), passive=False)  # (a copy that changed with it: none, as in 00B)
        assert got is None or got["path"] == str(base / "ajustes.ini"), (n, "Learn", got["path"])


@test
def two_that_nothing_tells_apart_are_left_alone():
    for a, b in (("ajustes.ini", "settings.ini"), ("ajustes.ini", "opciones.ini"), ("設定.ini", "config.ini"), ("a/ajustes.ini", "b/ajustes.ini")):
        eq(game({a: INI, b: INI}), (None, "ambiguous"), (a, b))
    eq(game({"ajustes.ini": INI, "settings.ini": INI}, {"ajustes.ini": 1_700_009_000})[0], "ajustes.ini", "two copies: the one in use")


@test
def what_was_found_before_still_is():
    """A file in another language never takes the place of one the English names already found, whatever it holds."""
    more = INI.replace("Shadow", "Foliage").replace("Texture", "Water").replace("Reflection", "Fog").replace("VSync", "Bloom") + "ParticleQuality=High\nGrassQuality=High\n"
    eq(game({"settings.ini": INI, "ajustes.ini": more})[0], "settings.ini")
    same = INI.replace("Shadow", "Foliage").replace("Texture", "Water").replace("Reflection", "Fog").replace("VSync", "Bloom")
    eq(game({"settings.ini": INI, "ajustes.ini": same}, {"ajustes.ini": 1_700_009_000})[0], "settings.ini", "as many keys, others")
    # its English words were enough before: an ordinary word next to them says nothing
    for n in ("ConfiguracionPartida.ini", "configuracion_guardada.ini", "configurazione_partita.ini", "configuracion_modelo.ini",
              "Grafikoptionen Standard.ini", "Videoeinstellungen_alt.ini", "Modelos/config.ini", "Guardado/config.ini", "Partida Doble/video.cfg"):
        eq(game({n: INI})[0], n)
    # at close, too
    pfx = TMP / "close/pfx"
    base = pfx / "drive_c/users/steamuser/AppData/Local/Faro"
    base.mkdir(parents=True)
    before = D.snapshot(pfx, None)
    (base / "settings.ini").write_text(INI)
    (base / "Grafikprofile.ini").write_text(more)
    got = D.passive_pick(D.learn(before, pfx, None, True))
    eq(got and Path(got["path"]).name, "settings.ini", "at close")


@test
def other_names_are_still_not_settings():
    for n in ("datos.ini", "alarm.ini", "ajedrez.ini", "Tutorial.ini", "misiones.ini", "personaje.txt", "объект.ini", "地図.ini", "readme.txt", "idiomas.ini"):
        eq(game({n: INI})[0], None, n)
    for n in ("ajustes.ini", "настройки.ini"):  # and the name alone isn't enough: it must hold graphics settings
        eq(game({n: "[Audio]\nVolume=7\nMusic=3\nVoice=2\nLanguage=es\n"})[0], None, n)
        eq(game({n: "[Graphics]\nVSync=true\n"})[0], None, (n, "only one"))


@test
def a_games_title_is_not_a_kind_of_file():
    """A game called "Partida Doble" or "Copia Perfecta" keeps being found, in its folder and in its files' names."""
    for title in ("Partida Doble", "Copia Perfecta", "Ejemplo", "Guardado del Rey", "Modelo 3000", "Partie", "存档之王"):
        for n in ("settings.ini", "ajustes.ini", "video.cfg"):
            eq(game({f"{title}/{n}": INI})[0], f"{title}/{n}", title)
    # a title with a number is told from a slot by the game's own folder, not by how high the number is
    for i, (where, n, inst) in enumerate((("Partida 3", "config.ini", None), ("Partida3000", "Partida3000_config.ini", None), ("Partida 3000", "ajustes partida 3000.ini", None),
                                          ("Slot 21", "slot21_config.ini", None), ("Partida Doble", "ajustes partida doble.ini", None), ("Estudio", "Partida3000_config.ini", "Partida 3000"))):
        pfx = TMP / f"title{i}/pfx"
        f = pfx / f"drive_c/users/steamuser/AppData/Local/{where}/{n}"
        f.parent.mkdir(parents=True)
        f.write_text(INI)
        inst = TMP / f"title{i}/{inst}" if inst else None
        if inst:
            inst.mkdir()
        eq((D.choose(D.discover(pfx, inst), None)[0] or {}).get("path"), str(f), (where, n))
        for its in ("config_partida21.ini", "ajustes_guardados.ini", "opciones_partida.ini"):  # and its slots and saves are still that
            slot = f.with_name(its)
            slot.write_text(INI)
            os.utime(slot, (4_000_000_000, 4_000_000_000))
            eq((D.choose(D.discover(pfx, inst), None)[0] or {}).get("path"), str(f), (where, its))
    for i, where in enumerate(("Saved Games/Partida 3000", "Documents/My Games/Partida 3000")):
        pfx = TMP / f"saved{i}/pfx"
        f = pfx / f"drive_c/users/steamuser/{where}/config.ini"
        f.parent.mkdir(parents=True)
        f.write_text(INI)
        eq((D.choose(D.discover(pfx, None), None)[0] or {}).get("path"), str(f), where)
    pfx = TMP / "native/pfx"  # its install folder, or a native game's own one
    f = TMP / "native/Partida 3000/Partida3000_config.ini"
    f.parent.mkdir(parents=True)
    f.write_text(INI)
    eq(D.choose(D.discover(pfx, f.parent), None)[0]["path"], str(f))
    eq(D.choose(D.discover(pfx, None, None, [f.parent]), None)[0]["path"], str(f))
    for n in ("PartidaDobleSettings.ini", "CopiaPerfecta_config.ini", "GuardadoGraphics.ini", "partida_doble_video.ini",
              "Partida Doble 2/config.ini", "La Copia/video.cfg", "Copia Perfecta 2/ajustes.ini", "Slot1Racing_config.ini", "config_1.ini",
              "partida4k_video.ini", "partida12k_video.ini", "config_partida_16x9.ini", "config_partida21v21.ini", "partida2v2_config.ini", "config_partida_1vs1.ini", "video_partita_3d.ini",
              "partida 2D config.ini", "Mentes 2/config.ini", "mentes3_config.ini", "存档之王_config.ini"):
        eq(game({n: INI})[0], n)


@test
def ordinary_words_are_only_copies_next_to_settings_of_their_language():
    for n in ("GraphicsStandard.ini", "standard_options.ini", "modelo_config.ini"):
        eq(game({n: INI})[0], n)


if __name__ == "__main__":
    ok = 0
    for fn in TESTS:
        try:
            fn()
            ok += 1
        except Exception:
            print(f"FAIL {fn.__name__}")
            traceback.print_exc(limit=3)
    shutil.rmtree(TMP, True)
    print(f"\n{ok}/{len(TESTS)} passed")
    sys.exit(ok != len(TESTS))
