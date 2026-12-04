"""
Generate 1080x1350 PNG recap slides in AuxBass Dark Neumorphism style using headless Chrome.
"""
import subprocess
import tempfile
from pathlib import Path

CHROME_EXE = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
OUT_DIR = Path(__file__).resolve().parent.parent / "recap_slides"

STATS = {
    "app_name": "AuxBass",
    "year": 2026,
    "tracks": "6 713",
    "users": "60",
    "hours": "402 ч",
    "gb": "59.9 ГБ",
    "plays": "5 750",
    "likes": "102",
    "albums": "2 864",
    "playlists": "39",
    "tags": "6 216",
    "lyrics": "76",
    "peak_month": "Январь",
    "peak_tracks": "2 705",
    "avg_duration": "3:37",
    "longest_track": "Excision — Shambhala 2013 Mix",
    "longest_duration": "87:33",
    "months": [
        ("ЯНВ", 2705, True),
        ("ФЕВ", 1489, False),
        ("МАР", 0, False),
        ("АПР", 0, False),
        ("МАЙ", 0, False),
        ("ИЮН", 0, False),
        ("ИЮЛ", 0, False),
        ("АВГ", 120, False),
        ("СЕН", 536, False),
        ("ОКТ", 689, False),
        ("НОЯ", 659, False),
        ("ДЕК", 345, False),
    ],
    "genres": [
        ("Electronic", 1325),
        ("Hip-Hop", 719),
        ("Cloud Rap", 717),
        ("Russian", 182),
        ("Trap", 103),
        ("Rock", 102),
    ],
    "artists": [
        ("BLADEE", "488"),
        ("YUNG LEAN", "281"),
        ("ECCO2K", "95"),
        ("Excision", "89"),
        ("ThaiBoy Digital", "81"),
    ],
    "top_tracks": [
        ("Dying feat. Ultraviolet Sound & Emily Hudson", "Kill The Noise", "22"),
        ("ARMOR BREACH", "GANJAMONSTA", "19"),
        ("YUNG SHERMAN", "Bladee", "15"),
    ],
    "top_users": [
        ("xFer Serum", "4 157", "5 151"),
        ("mmeetthh", "1 486", "378"),
        ("debiruboicanseeyou", "57", "0"),
        ("kurxxedemerald", "27", "7"),
        ("l4ym00n", "2", "0"),
    ],
    "bots": [
        ("Spotify", "844"),
        ("YouTube", "788"),
        ("SoundCloud", "699"),
        ("DeezLoad", "98"),
        ("Aux Bass", "1"),
    ],
    "links": [
        ("YouTube", "26"),
        ("SoundCloud", "24"),
    ],
    "internal": [
        ("Загружено напрямую", "6 427"),
        ("Поделились друзья", "235"),
        ("Из общего поиска", "13"),
    ],
}

BASE_CSS = """
* { box-sizing: border-box; margin: 0; padding: 0; }
html, body {
  width: 1080px;
  height: 1350px;
  overflow: hidden;
  background: #0d0d0d;
  color: #ffffff;
  font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
}
.canvas {
  width: 1080px;
  height: 1350px;
  padding: 64px 64px 56px;
  display: flex;
  flex-direction: column;
  justify-content: space-between;
  background:
    radial-gradient(circle at 18% 8%, rgba(29, 185, 84, 0.20), transparent 45%),
    radial-gradient(circle at 86% 90%, rgba(0, 188, 212, 0.14), transparent 45%),
    #0d0d0d;
  position: relative;
}
.topbar {
  display: flex;
  align-items: center;
  justify-content: space-between;
}
.brand {
  display: flex;
  align-items: center;
  gap: 14px;
}
.brand-dot {
  width: 16px;
  height: 16px;
  border-radius: 50%;
  background: #1db954;
  box-shadow: 0 0 18px rgba(29, 185, 84, 0.7);
}
.brand-name {
  font-size: 28px;
  font-weight: 800;
  letter-spacing: -0.02em;
}
.year-pill {
  padding: 6px 18px;
  border-radius: 9999px;
  background: #1a1a1a;
  color: #1db954;
  font-size: 20px;
  font-weight: 800;
  box-shadow: inset 3px 3px 6px rgba(0,0,0,0.8), inset -2px -2px 5px rgba(255,255,255,0.05);
}
.slide-num {
  font-size: 20px;
  font-weight: 700;
  color: #808080;
}
.kicker {
  display: inline-flex;
  align-items: center;
  gap: 10px;
  align-self: flex-start;
  padding: 10px 22px;
  border-radius: 9999px;
  background: #1a1a1a;
  color: #1db954;
  font-size: 18px;
  font-weight: 800;
  text-transform: uppercase;
  letter-spacing: 0.08em;
  box-shadow: 6px 6px 14px rgba(0,0,0,0.75), -4px -4px 10px rgba(255,255,255,0.05);
  border: 1px solid rgba(255,255,255,0.04);
  margin-bottom: 20px;
}
.hero-title {
  font-size: 62px;
  font-weight: 900;
  line-height: 1.08;
  letter-spacing: -0.03em;
  margin-bottom: 16px;
}
.sub-title {
  font-size: 26px;
  line-height: 1.4;
  color: #b3b3b3;
  margin-bottom: 36px;
}
.content {
  flex: 1;
  display: flex;
  flex-direction: column;
  justify-content: center;
}
.footer-bar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding-top: 24px;
  border-top: 1px solid rgba(255,255,255,0.06);
  font-size: 20px;
  font-weight: 600;
  color: #808080;
}
.footer-accent {
  color: #1db954;
  font-weight: 700;
}
.neu-card {
  background: #171717;
  border-radius: 28px;
  padding: 32px;
  box-shadow: 12px 12px 26px rgba(0,0,0,0.78), -6px -6px 16px rgba(255,255,255,0.045);
  border: 1px solid rgba(255,255,255,0.035);
}
.neu-card.glow {
  background: linear-gradient(145deg, rgba(29, 185, 84, 0.16), #171717);
  border: 1px solid rgba(29, 185, 84, 0.30);
}
.kpi-grid {
  display: grid;
  grid-template-columns: repeat(2, 1fr);
  gap: 24px;
  margin-bottom: 26px;
}
.kpi-val {
  font-size: 64px;
  font-weight: 900;
  letter-spacing: -0.03em;
  line-height: 1.05;
  margin-bottom: 8px;
}
.kpi-lbl {
  font-size: 22px;
  color: #b3b3b3;
  font-weight: 600;
}
.lcd-strip {
  background: #0a0a0a;
  border-radius: 22px;
  padding: 24px 30px;
  box-shadow: inset 5px 5px 12px rgba(0,0,0,0.85), inset -3px -3px 8px rgba(255,255,255,0.04);
  border: 1px solid rgba(0,0,0,0.5);
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  gap: 18px;
}
.lcd-item-val {
  font-size: 30px;
  font-weight: 800;
  color: #00bcd4;
}
.lcd-item-lbl {
  font-size: 18px;
  color: #808080;
  margin-top: 4px;
}
.chart-well {
  background: #141414;
  border-radius: 28px;
  padding: 36px 28px 24px;
  box-shadow: inset 6px 6px 14px rgba(0,0,0,0.85), inset -4px -4px 10px rgba(255,255,255,0.04);
  margin-bottom: 26px;
}
.bars {
  display: grid;
  grid-template-columns: repeat(12, 1fr);
  gap: 14px;
  height: 360px;
  align-items: end;
}
.bar-col {
  height: 100%;
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 10px;
}
.bar-num {
  font-size: 16px;
  font-weight: 700;
  color: #b3b3b3;
  height: 22px;
}
.bar-track {
  flex: 1;
  width: 100%;
  display: flex;
  align-items: flex-end;
  justify-content: center;
}
.bar-fill {
  width: 34px;
  border-radius: 10px 10px 4px 4px;
  background: linear-gradient(180deg, #00bcd4, rgba(0, 188, 212, 0.35));
}
.bar-fill.peak {
  background: linear-gradient(180deg, #1ed760, #169c46);
  box-shadow: 0 0 24px rgba(29, 185, 84, 0.5);
}
.bar-lbl {
  font-size: 16px;
  font-weight: 700;
  color: #808080;
}
.records-grid {
  display: grid;
  grid-template-columns: 1fr 2fr;
  gap: 22px;
}
.source-list {
  display: flex;
  flex-direction: column;
  gap: 20px;
}
.source-card {
  background: #171717;
  border-radius: 24px;
  padding: 26px 30px;
  box-shadow: 10px 10px 22px rgba(0,0,0,0.75), -5px -5px 14px rgba(255,255,255,0.04);
  border: 1px solid rgba(255,255,255,0.035);
}
.source-card.glow {
  border: 1px solid rgba(29, 185, 84, 0.30);
}
.source-head {
  font-size: 26px;
  font-weight: 800;
  margin-bottom: 14px;
  color: #ffffff;
}
.chips {
  display: flex;
  flex-wrap: wrap;
  gap: 12px;
}
.chip {
  padding: 10px 20px;
  border-radius: 9999px;
  background: #222222;
  color: #ffffff;
  font-size: 20px;
  font-weight: 700;
  box-shadow: inset 3px 3px 6px rgba(0,0,0,0.8), inset -2px -2px 4px rgba(255,255,255,0.04);
}
.chip span { color: #1db954; margin-left: 6px; }
.genre-list {
  display: flex;
  flex-direction: column;
  gap: 24px;
}
.genre-top {
  display: flex;
  justify-content: space-between;
  font-size: 26px;
  font-weight: 700;
  margin-bottom: 10px;
}
.genre-cnt { color: #1db954; }
.genre-well {
  height: 22px;
  border-radius: 9999px;
  background: #171717;
  box-shadow: inset 4px 4px 8px rgba(0,0,0,0.85), inset -2px -2px 5px rgba(255,255,255,0.04);
  overflow: hidden;
}
.genre-fill {
  height: 100%;
  border-radius: 9999px;
  background: linear-gradient(90deg, #169c46, #1ed760);
  box-shadow: 0 0 18px rgba(29, 185, 84, 0.45);
}
.rank-section-lbl {
  font-size: 18px;
  font-weight: 800;
  text-transform: uppercase;
  letter-spacing: 0.08em;
  color: #808080;
  margin: 12px 0 14px;
}
.rank-stack {
  display: flex;
  flex-direction: column;
  gap: 14px;
  margin-bottom: 20px;
}
.rank-row {
  display: flex;
  align-items: center;
  gap: 18px;
  padding: 18px 24px;
  border-radius: 20px;
  background: #171717;
  box-shadow: 8px 8px 18px rgba(0,0,0,0.75), -4px -4px 10px rgba(255,255,255,0.04);
}
.rank-idx {
  width: 42px;
  height: 42px;
  border-radius: 50%;
  background: #222222;
  color: #1db954;
  font-size: 22px;
  font-weight: 900;
  display: flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
}
.rank-info { flex: 1; min-width: 0; }
.rank-title {
  font-size: 24px;
  font-weight: 700;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
.rank-sub {
  font-size: 18px;
  color: #808080;
  margin-top: 2px;
}
.rank-badge {
  padding: 8px 18px;
  border-radius: 9999px;
  background: #222222;
  font-size: 22px;
  font-weight: 800;
  color: #ffffff;
}
.rank-badge.accent { color: #1db954; }
"""


def wrap_html(slide_index: int, total_slides: int, body_html: str) -> str:
    return f"""<!DOCTYPE html>
<html lang="ru">
<head>
<meta charset="utf-8" />
<style>{BASE_CSS}</style>
</head>
<body>
  <div class="canvas">
    <div class="topbar">
      <div class="brand">
        <div class="brand-dot"></div>
        <div class="brand-name">{STATS['app_name']}</div>
        <div class="year-pill">{STATS['year']}</div>
      </div>
      <div class="slide-num">0{slide_index} / 0{total_slides}</div>
    </div>
    <div class="content">
      {body_html}
    </div>
    <div class="footer-bar">
      <span>Итоги музыкального года</span>
      <span class="footer-accent">@auxbassbot</span>
    </div>
  </div>
</body>
</html>"""


def build_slides() -> list[tuple[str, str]]:
    s1 = f"""
    <div class="kicker">Итоги платформы</div>
    <h1 class="hero-title">Наш {STATS['year']} год в цифрах</h1>
    <p class="sub-title">За этот год плеер вырос в большой музыкальный архив внутри Telegram.</p>
    <div class="kpi-grid">
      <div class="neu-card glow">
        <div class="kpi-val">{STATS['tracks']}</div>
        <div class="kpi-lbl">Треков в базе</div>
      </div>
      <div class="neu-card">
        <div class="kpi-val">{STATS['users']}</div>
        <div class="kpi-lbl">Слушателей</div>
      </div>
      <div class="neu-card">
        <div class="kpi-val">{STATS['hours']}</div>
        <div class="kpi-lbl">Звучания музыки</div>
      </div>
      <div class="neu-card">
        <div class="kpi-val">{STATS['gb']}</div>
        <div class="kpi-lbl">Аудио в Telegram</div>
      </div>
    </div>
    <div class="lcd-strip">
      <div><div class="lcd-item-val">{STATS['plays']}</div><div class="lcd-item-lbl">Прослушиваний</div></div>
      <div><div class="lcd-item-val">{STATS['albums']}</div><div class="lcd-item-lbl">Альбомов</div></div>
      <div><div class="lcd-item-val">{STATS['playlists']}</div><div class="lcd-item-lbl">Плейлистов</div></div>
      <div><div class="lcd-item-val">{STATS['likes']}</div><div class="lcd-item-lbl">Лайков</div></div>
      <div><div class="lcd-item-val">{STATS['tags']}</div><div class="lcd-item-lbl">Тегов</div></div>
      <div><div class="lcd-item-val">{STATS['lyrics']}</div><div class="lcd-item-lbl">Текстов песен</div></div>
    </div>
    """

    max_m = max(m[1] for m in STATS["months"]) or 1
    bars_html = ""
    for lbl, val, is_peak in STATS["months"]:
        h = "8%" if val == 0 else f"{max(12, round(val / max_m * 100))}%"
        compact = f"{val/1000:.1f}k" if val >= 1000 else (str(val) if val > 0 else "")
        peak_cls = "peak" if is_peak else ""
        bars_html += f"""
        <div class="bar-col">
          <div class="bar-num">{compact}</div>
          <div class="bar-track"><div class="bar-fill {peak_cls}" style="height:{h}"></div></div>
          <div class="bar-lbl">{lbl}</div>
        </div>"""

    s2 = f"""
    <div class="kicker">Ритм года</div>
    <h1 class="hero-title">Пик загрузок — {STATS['peak_month']}</h1>
    <p class="sub-title">За первый месяц года коллекция пополнилась на {STATS['peak_tracks']} треков.</p>
    <div class="chart-well">
      <div class="bars">{bars_html}</div>
    </div>
    <div class="records-grid">
      <div class="neu-card">
        <div class="kpi-val" style="font-size:44px">{STATS['avg_duration']}</div>
        <div class="kpi-lbl">Средний трек</div>
      </div>
      <div class="neu-card glow">
        <div class="kpi-val" style="font-size:34px; line-height:1.2">{STATS['longest_track']}</div>
        <div class="kpi-lbl">Рекордсмен по длительности · {STATS['longest_duration']}</div>
      </div>
    </div>
    """

    bots_chips = "".join(f'<div class="chip">{n}<span>{c}</span></div>' for n, c in STATS["bots"])
    links_chips = "".join(f'<div class="chip">{n}<span>{c}</span></div>' for n, c in STATS["links"])
    internal_chips = "".join(f'<div class="chip">{n}<span>{c}</span></div>' for n, c in STATS["internal"])

    s3 = f"""
    <div class="kicker">Откуда музыка</div>
    <h1 class="hero-title">Все дороги вели в {STATS['app_name']}</h1>
    <p class="sub-title">Импорты плейлистов, пересылки от ботов, ссылки и обмен с друзьями.</p>
    <div class="source-list">
      <div class="source-card glow">
        <div class="source-head">Импорт плейлистов</div>
        <div class="chips"><div class="chip">Spotify<span>1 200 треков из 8 файлов</span></div></div>
      </div>
      <div class="source-card">
        <div class="source-head">Пересылки из ботов</div>
        <div class="chips">{bots_chips}</div>
      </div>
      <div class="source-card">
        <div class="source-head">Загрузки по ссылкам</div>
        <div class="chips">{links_chips}</div>
      </div>
      <div class="source-card">
        <div class="source-head">Внутри плеера</div>
        <div class="chips">{internal_chips}</div>
      </div>
    </div>
    """

    max_g = max(g[1] for g in STATS["genres"]) or 1
    genres_html = ""
    for i, (name, cnt) in enumerate(STATS["genres"], 1):
        w = max(8, round(cnt / max_g * 100))
        genres_html += f"""
        <div>
          <div class="genre-top"><span>{i}. {name}</span><span class="genre-cnt">{cnt:,}</span></div>
          <div class="genre-well"><div class="genre-fill" style="width:{w}%"></div></div>
        </div>""".replace(",", " ")

    s4 = f"""
    <div class="kicker">Звучание {STATS['year']}</div>
    <h1 class="hero-title">Главные жанры</h1>
    <p class="sub-title">Основа библиотеки — электроника, хип-хоп и клауд-рэп.</p>
    <div class="neu-card" style="padding: 36px;">
      <div class="genre-list">{genres_html}</div>
    </div>
    """

    artists_html = ""
    for i, (name, cnt) in enumerate(STATS["artists"], 1):
        artists_html += f"""
        <div class="rank-row">
          <div class="rank-idx">{i}</div>
          <div class="rank-info"><div class="rank-title">{name}</div></div>
          <div class="rank-badge">{cnt}</div>
        </div>"""

    tracks_html = ""
    for i, (title, artist, plays) in enumerate(STATS["top_tracks"], 1):
        tracks_html += f"""
        <div class="rank-row">
          <div class="rank-idx">{i}</div>
          <div class="rank-info">
            <div class="rank-title">{title}</div>
            <div class="rank-sub">{artist}</div>
          </div>
          <div class="rank-badge accent">{plays}</div>
        </div>"""

    s5 = f"""
    <div class="kicker">Лидеры чарта</div>
    <h1 class="hero-title">Артисты и хиты года</h1>
    <div class="rank-section-lbl">Топ артистов по числу треков</div>
    <div class="rank-stack">{artists_html}</div>
    <div class="rank-section-lbl">Чаще всего включали</div>
    <div class="rank-stack" style="margin-bottom:0">{tracks_html}</div>
    """

    users_html = ""
    for i, (name, tracks_cnt, plays_cnt) in enumerate(STATS["top_users"], 1):
        plays_label = f"{plays_cnt} прослушиваний" if plays_cnt != "0" else "коллекционер"
        glow_cls = " style=\"border: 1px solid rgba(29, 185, 84, 0.30); background: linear-gradient(145deg, rgba(29, 185, 84, 0.14), #171717);\"" if i == 1 else ""
        users_html += f"""
        <div class="rank-row"{glow_cls}>
          <div class="rank-idx">{i}</div>
          <div class="rank-info">
            <div class="rank-title">{name}</div>
            <div class="rank-sub">{plays_label}</div>
          </div>
          <div class="rank-badge accent">{tracks_cnt} треков</div>
        </div>"""

    s6 = f"""
    <div class="kicker">Сообщество</div>
    <h1 class="hero-title">Топ слушателей года</h1>
    <p class="sub-title">Самые активные участники, собравшие крупнейшие библиотеки.</p>
    <div class="rank-stack" style="gap: 18px; margin-bottom: 0;">{users_html}</div>
    """

    total = 6
    return [
        ("slide_1_overview.png", wrap_html(1, total, s1)),
        ("slide_2_rhythm.png", wrap_html(2, total, s2)),
        ("slide_3_sources.png", wrap_html(3, total, s3)),
        ("slide_4_genres.png", wrap_html(4, total, s4)),
        ("slide_5_charts.png", wrap_html(5, total, s5)),
        ("slide_6_users.png", wrap_html(6, total, s6)),
    ]


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    slides = build_slides()
    with tempfile.TemporaryDirectory() as tmpdir:
        tmp_path = Path(tmpdir)
        for filename, html in slides:
            html_file = tmp_path / filename.replace(".png", ".html")
            html_file.write_text(html, encoding="utf-8")
            out_png = OUT_DIR / filename
            cmd = [
                CHROME_EXE,
                "--headless=new",
                "--disable-gpu",
                "--hide-scrollbars",
                "--window-size=1080,1350",
                f"--screenshot={out_png}",
                html_file.as_uri(),
            ]
            subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            print(f"Rendered: {out_png}")


if __name__ == "__main__":
    main()
