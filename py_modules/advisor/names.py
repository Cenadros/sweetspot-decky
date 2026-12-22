"""What a file's or a folder's name says, in the languages games are made in: that it holds settings, that it's a
template, a default or a copy, or that it's a saved game. Names only: which file is a game's is decided from what it
holds, where it is and which copy is in use (discovery.py), with the same rules for every language.

Compared without case or accents ("Configuraci\u00f3n.ini" = "configuracion.ini"). Latin words are matched whole, or as the
start of a word when they end in "*", or anywhere when they begin with "+" (languages that join words: Spieleinstellungen); other scripts don't always separate words, so theirs are looked for anywhere.
"""
import re
import unicodedata

_PLAIN = str.maketrans({"\u0142": "l", "\u0141": "L", "\u00f8": "o", "\u00d8": "O", "\u0131": "i", "\u00df": "ss", "\u0111": "d", "\u0110": "D"})


def fold(name: str) -> str:
    """Without accents; upper and lower case kept (they separate words: ConfigGrafica)."""
    s = unicodedata.normalize("NFKD", name.translate(_PLAIN))
    return unicodedata.normalize("NFC", "".join(c for c in s if unicodedata.category(c) != "Mn"))


def words(name: str) -> set:
    return {w.lower() for w in re.findall(r"[A-Z]+(?![a-z])|[A-Z]?[a-z]+|\d+", fold(name))}


def _match(text: str):
    """A test for the words in text: Latin ones against whole words, the rest anywhere."""
    whole, start, other = set(), [], []
    for w in text.split():
        w = fold(w).lower()
        if not w.isascii() or w.startswith("+"):
            other.append(w.strip("+*"))
        elif w.endswith("*"):
            start.append(w[:-1])
        else:
            whole.add(w)

    def test(name: str) -> bool:
        ws, low = words(name), fold(name).lower()
        return bool(ws & whole) or any(w.startswith(p) for w in ws for p in start) or any(o in low for o in other)
    return test


# settings, options, preferences, graphics, display. English is discovery.NAME_HINT's
settings = _match("""
    ajuste* configurac* opcion* opcoes grafico* grafica* pantalla* definicoes parametro*
    reglage* parametre* graphisme* affichage* ecran*
    impostazion* opzion* parametri schermo* configurazion*
    +einstellung optionen grafik* anzeige* bildschirm* konfig*
    +instelling opties weergave* ustawieni* opcje nastaveni* moznosti
    +innstilling +installning +indstilling +asetuks beallitas* setari optiuni ayar* secenek* pengaturan
    настройк* параметр* график* конфигурац* опции налаштуван* параметри ρυθμισ* επιλογ*
    設定 オプション グラフィック 画質 設置 设置 选项 選項 配置 画质 画面 图形 圖形 설정 옵션 그래픽 환경설정
    إعدادات خيارات הגדרות การตั้งค่า ตัวเลือก
""")

# a default, a template, an example or a copy
template = _match("""
    copia copias plantilla* defecto predeterminad* ejemplo* respaldo* restaurar
    padrao exemplo* predefinid* predefinit* esempio* riserva
    defaut modele* exemple* copie copies
    vorlage* beispiel* kopie kopien sicherung* standardwerte standardeinstellung*
    standaard* voorbeeld* reservekopie* domysln* szablon* przyklad* kopia zapasow* vychozi zaloh* sablona
    varsayilan yedek* sablon* ornek* kopya fabrika
    fabrica iniciales inicial iniciais usine initiaux fabbrica iniziali vorgabe* werkseinstell* fabrieks* fabryczn* tovarni
    skabelon* eksempel* kopi sikkerhedskopi* sikkerhetskopi* mal mall exempel* sakerhetskopia* oletus* malli esimerk* kopio varmuuskopi*
    alapertelmezett* pelda* masolat* biztonsagi implicit* exemplu copiere bawaan contoh salinan cadangan templat
    шаблон пример приклад копия резервн умолчани замовчуванн копія стандарт заводск заводськ
    προεπιλογ προτυπο παραδειγμα αντιγραφο افتراضي قالب مثال نسخة احتياطي ברירת תבנית דוגמה עותק גיבוי ค่าเริ่มต้น แม่แบบ ตัวอย่าง สำเนา สำรอง
    既定 デフォルト バックアップ テンプレート 初期設定 コピー サンプル 默认 預設 预设 备份 備份 模板 範本 副本 示例 複製 标准 標準 出厂 出廠 工場出荷 공장 초기 복사 기본 기본값 백업 템플릿 사본 예제
""")

# only next to a settings word of its language: elsewhere they're ordinary (a game's "Standard" mode, a 3D model)
_loose = _match("standard* modelo* modello* modell reserva original* alt gammel gammal vanha regi vechi lama")

saved_game = _match("""
    partida* guardad* salvataggi* partita partite sauvegarde* partie parties
    spielstand* speicherstand* gespeichert* opgeslagen zapis* ulozen* kayit* sparfil* lagring*
    gemt gemte lagret lagrede sparad sparade tallenn* mentes* mentett salvat* salvare tersimpan simpanan
    сохранени збережен αποθηκευ حفظ محفوظ שמור שמירה บันทึก セーブ 存档 存檔 儲存 저장 세이브
""")


# "settings - copia.ini", "options - Kopie (2).ini": what a file manager calls a copy, at the end of any name
_COPY = {fold(w).lower() for w in "copia copie kopie kopia kopya kopi kopio masolat copiere salinan копия копія αντιγραφο コピー 複製 副本 사본 نسخة עותק สำเนา".split()}

# folders, by their whole name: a word in one is too often the game's or the studio's own ("Partida Doble")
_COPY_DIRS = {fold(x.strip()).lower() for x in """
    plantillas, plantilla, copia de seguridad, copias de seguridad, respaldo, respaldos, ejemplos, por defecto, predeterminados, exemplos,
    exemples, par défaut, esempi, copia di backup, predefiniti, vorlagen, vorlage, beispiele, sicherung, sicherungen,
    sicherungskopie, sicherungskopien, sjablonen, voorbeelden, reservekopie, szablony, kopia zapasowa, kopie zapasowe, domyślne, šablony, záloha,
    zálohy, şablonlar, yedek, yedekler, шаблоны, примеры, резервная копия, резервные копии, по умолчанию, шаблони, резервна копія,
    バックアップ, テンプレート, サンプル, デフォルト, 初期設定, 备份, 備份, 模板, 範本, 示例, 默认, 預設, 백업, 템플릿, 예제, 기본값
""".split(",")}
_SAVE_DIRS = {fold(x.strip()).lower() for x in """
    partidas, partidas guardadas, partida guardada, juegos guardados, guardado, guardados, guardadas, jogos salvos, jogos guardados,
    sauvegardes, sauvegarde, parties sauvegardées, salvataggi, salvataggio, partite salvate, spielstände, spielstaende, spielstand,
    speicherstände, gespeicherte spiele, opgeslagen spellen, zapisy, zapisane gry, zapisy gry, uložené hry, kayıtlar, kayıtlı oyunlar,
    sparfiler, сохранения, сохраненные игры, збереження, セーブ, セーブデータ, 存档, 存檔, 儲存檔, 저장, 세이브, 저장 데이터
""".split(",")}


def _whole(name: str) -> str:
    return re.sub(r"[\s_\-.()]+", " ", fold(name)).strip().lower()


def template_file(stem: str, english: bool = False) -> bool:
    """english: the name was already known as settings by its English words; an ordinary word in it says nothing."""
    if settings(stem) and (template(stem) or (not english and _loose(stem))):
        return True
    last = [w for w in _whole(stem).split() if not w.isdigit()][-1:]
    return bool(last) and last[0] in _COPY


def template_dir(name: str) -> bool:
    return re.sub(r" \d+$", "", _whole(name)) in _COPY_DIRS


def save_file(stem: str) -> bool:
    """Asked only of a name no English word says is settings: in one of those, such a word may be the game's title."""
    return settings(stem) and saved_game(stem)


def save_dir(name: str) -> bool:
    return _whole(name) in _SAVE_DIRS
