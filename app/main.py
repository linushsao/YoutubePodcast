#!/usr/bin/env python3
# youtube_podcast.py
# YouTube 當 Podcast 聽：只顯示標題，背景播音訊 + 儲存清單管理員 + 隨機不重複 + 設定 + 記得上次位置 + 可改設定路徑
# 依賴：python3, yt-dlp, mpv
# 預設設定目錄：~/.config/youtube_podcast/，可在設定裡改到別的目錄
# 改過之後，指向檔會留在預設目錄：~/.config/youtube_podcast/config_dir.txt

import json, subprocess, threading, tkinter as tk, random, time, shutil, queue
from tkinter import ttk, messagebox, filedialog, simpledialog
import os, sys, socket, webbrowser, re
from urllib.parse import urlparse, urlunparse, parse_qsl, urlencode
from pathlib import Path

DEFAULT_CFG_DIR = Path.home() / ".config" / "youtube_podcast"
POINTER_FILE = DEFAULT_CFG_DIR / "config_dir.txt"

def resolve_config_dir():
    # 如果使用者改過設定路徑，預設目錄裡的 config_dir.txt 會指到新目錄
    try:
        if POINTER_FILE.exists():
            p = Path(POINTER_FILE.read_text(encoding="utf-8").strip())
            if p and str(p) != str(DEFAULT_CFG_DIR):
                p.mkdir(parents=True, exist_ok=True)
                return p
    except Exception: pass
    return DEFAULT_CFG_DIR

CFG_DIR = resolve_config_dir()
CFG_FILE = CFG_DIR / "playlists.json"
SETTINGS_FILE = CFG_DIR / "settings.json"
LAST_FILE = CFG_DIR / "last_state.json"
HISTORY_FILE = CFG_DIR / "history.json"      # 已聽過 / 已排除的影片
CACHE_FILE = CFG_DIR / "titles_cache.json"   # 各清單上次抓到的標題（開啟時先顯示、免等網路）
UPDATE_LOG_FILE = CFG_DIR / "update_log.json"
DEFAULT_PLAYLISTS = [
    {"name": "稍後觀看", "url": "https://www.youtube.com/playlist?list=WL"},
    {"name": "C-HitShow", "url": "https://www.youtube.com/playlist?list=PLNr6LTzSlP6nR5_2T6AeujQE8RGB4kPCW"},
]
DEFAULT_SETTINGS = {"auto_update_all_on_startup": False, "remember_last_position": True, "auto_resume_on_startup": False,
                    "speed": "1.0", "play_mode": "sequential", "cookie_file": "", "volume": 100, "muted": False,
                    "geometry": "", "col_widths": {}, "skip_played": True, "hide_played": False, "use_mpris": True,
                    "dblclick_autoplay": False, "group_filter": "",
                    "auto_update_hours": 0, "quick_count": 50, "skip_invalid": True, "last_auto_update": 0}

def refresh_config_paths(new_dir):
    global CFG_DIR, CFG_FILE, SETTINGS_FILE, LAST_FILE, HISTORY_FILE, CACHE_FILE, UPDATE_LOG_FILE
    CFG_DIR = Path(new_dir)
    CFG_FILE = CFG_DIR / "playlists.json"
    SETTINGS_FILE = CFG_DIR / "settings.json"
    LAST_FILE = CFG_DIR / "last_state.json"
    HISTORY_FILE = CFG_DIR / "history.json"
    CACHE_FILE = CFG_DIR / "titles_cache.json"
    UPDATE_LOG_FILE = CFG_DIR / "update_log.json"

def write_json_atomic(path, data, backup=False):
    """先寫暫存檔再改名，避免寫到一半當機造成檔案損毀；backup=True 時保留上一版為 .bak。"""
    path = Path(path); path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    if backup and path.exists():
        try:
            json.loads(path.read_text(encoding="utf-8"))
            shutil.copy2(path, path.with_name(path.name + ".bak"))
        except (OSError, ValueError): pass
    os.replace(tmp, path)

INVALID_TITLES = {"[deleted video]", "[private video]", "deleted video", "private video"}
def parse_entries(entries, fallback_url, skip_invalid=True):
    """把 yt-dlp 的 entries 轉成影片 dict；已刪除 / 私人 / 沒有 id 的項目可略過。回傳 (影片們, 略過數)。"""
    out = []; skipped = 0
    for e in entries or []:
        if not e: continue
        vid = e.get("id", ""); title = e.get("title") or "(無標題)"
        if skip_invalid and (not vid or title.strip().lower() in INVALID_TITLES): skipped += 1; continue
        out.append({"title": title, "channel": e.get("channel") or e.get("uploader") or "", "duration": e.get("duration"), "id": vid, "url": f"https://www.youtube.com/watch?v={vid}" if vid else fallback_url})
    return out, skipped

def find_ytdlp():
    """優先用目前 Python 環境（venv）內的 yt-dlp，避免 PATH 上較舊的系統 yt-dlp（舊版解析不了新版 YouTube 清單）。"""
    exe = Path(sys.executable).parent / "yt-dlp"
    if exe.is_file() and os.access(exe, os.X_OK): return str(exe)
    return shutil.which("yt-dlp") or "yt-dlp"
YTDLP = find_ytdlp()

def vkey(v):
    """影片的唯一鍵：優先用 YouTube id，沒有就用網址。隨機佇列、已聽過等都以它為準（索引會隨清單更新而變動）。"""
    return v.get("id") or v.get("url") or ""

class App(tk.Tk):
    startup_notice = ""
    SHUFFLE_MODES = ("shuffle_current", "shuffle_all")
    SPEEDS = [0.75, 1.0, 1.25, 1.5, 1.75, 2.0]
    MPRIS_PATHS = ["/usr/lib/mpv-mpris/mpris.so", "/usr/lib/x86_64-linux-gnu/mpv-mpris/mpris.so",
                   "/usr/local/lib/mpv-mpris/mpris.so", "/usr/share/mpv/scripts/mpris.so", "/etc/mpv/scripts/mpris.so",
                   str(Path.home() / ".config" / "mpv" / "scripts" / "mpris.so")]
    def __init__(self):
        super().__init__()
        self.title("YouTube Podcast")
        self.settings = self.load_settings()
        try: self.geometry(self.settings.get("geometry") or "1120x640")
        except tk.TclError: self.geometry("1120x640")
        self.videos = []
        self.video_index = {}      # 影片 key -> 在 self.videos 的索引
        self.view = []             # 目前顯示在清單裡的影片索引（已套用搜尋 / 排序 / 隱藏已聽過）
        self.current_index = -1    # 正在播放（或最後播放）的那一則
        self.sel_index = -1        # 清單裡被選取的那一列（與播放分開）
        self.active = False        # 是否處於「播放中」狀態（含解析網址期間）
        self.player = None
        self.speed = tk.StringVar(value=str(self.settings.get("speed") or "1.0"))
        mode = self.settings.get("play_mode")
        self.play_mode = tk.StringVar(value=mode if mode in ("sequential",) + self.SHUFFLE_MODES else "sequential")
        self.keep_playing = tk.BooleanVar(value=True)
        cookie = self.settings.get("cookie_file") or ""
        cookie_missing = bool(cookie) and not os.path.exists(cookie)
        self.cookie_file = tk.StringVar(value="" if cookie_missing else cookie)
        try: self.volume = tk.DoubleVar(value=float(self.settings.get("volume", 100)))
        except (TypeError, ValueError): self.volume = tk.DoubleVar(value=100.0)
        self.muted = bool(self.settings.get("muted", False))
        self.vol_label = tk.StringVar(value=f"{int(self.volume.get())}%")
        self.filter_text = tk.StringVar(value="")
        self.sort_col = None; self.sort_rev = False
        self.status = tk.StringVar(value="就緒")
        self.pos_var = tk.DoubleVar(value=0)
        self.time_label = tk.StringVar(value="00:00 / 00:00")
        self.duration_sec = 0
        self.seeking = False
        self.sock_path = "/tmp/ytpod.sock"
        self._paused = False
        self.mini = None
        self.saved = self.load_saved()
        self.played, self.excluded = self.load_history()
        self.current_saved_name = ""
        self.shuffle_history = []   # 影片 key 的播放歷史（上一則用）
        self.shuffle_queue = []     # 影片 key 的待播佇列
        self.shuffle_round = 1
        self.play_next_keys = []    # 「下一首播放」的插播佇列（影片 key）
        self.all_pool = []
        self.fetching_all = False
        self.pending_restore = None
        self.last_save_ts = 0
        self._req_id = 0          # mpv IPC request_id 計數
        self.play_token = 0       # 每次播放/停止遞增，用來丟棄過期的背景解析結果
        self.player_started = 0   # 目前 mpv 的啟動時間
        self.fail_count = 0       # mpv 連續快速失敗次數
        self.resume_point = None  # (索引, 秒數)：還原後等使用者按播放時的起點
        self.ui_queue = queue.Queue()   # 背景執行緒 -> 主執行緒的回呼佇列（Tk 不是執行緒安全的）
        self.fetch_token = 0            # 每次抓取遞增，較舊的抓取結果會被丟棄
        self.sleep_deadline = None; self.sleep_after_track = False
        self.url_cache = {}; self.prefetching = set()   # 預先解析的音訊網址：key -> (url, 時間)
        self._tip = None; self._tip_row = None; self._tip_job = None
        self._filter_job = None; self._hist_job = None; self._mpris = False
        self.loaded_url = None; self._vol_job = None
        self.undo_stack = []; self.autoplay_after_fetch = False; self.fetching_url = ""
        self.saved_view = []; self.manager_win = None; self.manager_refresh = None
        self.group_filter = tk.StringVar(value=self.settings.get("group_filter") or "")
        self.list_positions = self.load_list_positions(); self.pool_complete = False; self._run_complete = False
        self.cache, self.new_keys = self.load_cache(); self._cache_job = None
        self.pending_add = None     # 抓取完成後待加入的清單：{name, url, count}
        self.updating = False; self.update_cancel = None; self.update_run_id = 0
        self.sleep_info = tk.StringVar(value=""); self.mini_title = tk.StringVar(value="")
        self.build_ui()
        self.refresh_saved_list()
        if cookie_missing: self.status.set("先前設定的 Cookie 檔已不存在，已清除設定")
        if self.startup_notice: self.status.set(self.startup_notice)
        self.protocol("WM_DELETE_WINDOW", self.on_close)
        self.bind_shortcuts()
        self.after(100, self._drain_ui_queue)
        self.after(1000, self.check_player)
        self.after(500, self.update_progress)
        self.after(60000, self.auto_update_tick)
        if self.settings.get("auto_update_all_on_startup"):
            self.after(800, self.auto_update_all_on_startup)
        if self.settings.get("remember_last_position") or self.settings.get("auto_resume_on_startup"):
            self.after(1000, self.restore_last_state)

    # ---------- 設定 ----------
    def load_settings(self):
        try:
            if SETTINGS_FILE.exists():
                data = json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
                if isinstance(data, dict):
                    out = dict(DEFAULT_SETTINGS); out.update(data); return out
        except Exception: pass
        return dict(DEFAULT_SETTINGS)
    def save_settings(self):
        try: write_json_atomic(SETTINGS_FILE, self.settings)
        except Exception as e: messagebox.showerror("儲存設定失敗", str(e))
    def set_pref(self, key, value):
        self.settings[key] = value
        self.save_settings()
    def load_history(self):
        try:
            if HISTORY_FILE.exists():
                d = json.loads(HISTORY_FILE.read_text(encoding="utf-8"))
                played = d.get("played", {})
                if isinstance(played, list): played = {k: 0 for k in played}
                return dict(played), set(d.get("excluded", []))
        except Exception: pass
        return {}, set()
    def save_history(self):
        self._hist_job = None
        played = dict(sorted(self.played.items(), key=lambda kv: kv[1])[-5000:])
        try: write_json_atomic(HISTORY_FILE, {"played": played, "excluded": sorted(self.excluded)})
        except Exception as e: print(f"[history] {e}")
    def schedule_save_history(self):
        if self._hist_job is None: self._hist_job = self.after(2000, self.save_history)
    def find_mpris(self):
        """找 mpv-mpris 外掛（讓鍵盤媒體鍵 / 桌面播放控制可用）。找不到回傳空字串。"""
        for p in self.MPRIS_PATHS:
            if os.path.exists(p): return p
        return ""
    def open_settings(self):
        w = tk.Toplevel(self); w.title("設定"); w.geometry("620x720"); w.transient(self); w.grab_set()
        ttk.Label(w, text="設定", font=("", 12, "bold"), padding=10).pack(anchor="w")
        var_update = tk.BooleanVar(value=bool(self.settings.get("auto_update_all_on_startup")))
        var_remember = tk.BooleanVar(value=bool(self.settings.get("remember_last_position")))
        var_resume = tk.BooleanVar(value=bool(self.settings.get("auto_resume_on_startup")))
        ttk.Checkbutton(w, text="啟動時自動更新所有清單的標題", variable=var_update).pack(anchor="w", padx=12, pady=3)
        ttk.Label(w, text="打開程式會在背景先把每一份已儲存清單都抓一次最新標題，之後點「隨機播放所有清單」不用再等。", foreground="gray", wraplength=560).pack(anchor="w", padx=28)
        ttk.Checkbutton(w, text="記得上次播到哪一則、播到幾分幾秒", variable=var_remember).pack(anchor="w", padx=12, pady=3)
        ttk.Label(w, text="關掉再打開，會回到上次那一則，停在上次的位置，不會自動播，要你按播放才播。", foreground="gray", wraplength=560).pack(anchor="w", padx=28)
        ttk.Checkbutton(w, text="啟動時自動繼續播上次那一則", variable=var_resume).pack(anchor="w", padx=12, pady=3)
        ttk.Label(w, text="勾這個會自動連上面那個一起開。打開程式就會直接從上次的位置繼續播。", foreground="gray", wraplength=560).pack(anchor="w", padx=28)
        var_skip = tk.BooleanVar(value=bool(self.settings.get("skip_played")))
        ttk.Checkbutton(w, text="隨機播放時跳過已聽過的", variable=var_skip).pack(anchor="w", padx=12, pady=3)
        ttk.Label(w, text="播到 90% 以上或自然播完的影片會記為已聽過；全部都聽過時會自動重新開始。", foreground="gray", wraplength=560).pack(anchor="w", padx=28)
        var_dbl = tk.BooleanVar(value=bool(self.settings.get("dblclick_autoplay")))
        ttk.Checkbutton(w, text="在左側清單點兩下時，載入後自動開始播放", variable=var_dbl).pack(anchor="w", padx=12, pady=3)
        var_inv = tk.BooleanVar(value=bool(self.settings.get("skip_invalid", True)))
        ttk.Checkbutton(w, text="抓清單時略過已刪除 / 私人影片", variable=var_inv).pack(anchor="w", padx=12, pady=3)
        fq = ttk.Frame(w); fq.pack(anchor="w", padx=12, pady=3)
        ttk.Label(fq, text="自動更新間隔（小時，0 = 不自動）：").pack(side="left")
        var_hours = tk.IntVar(value=int(self.settings.get("auto_update_hours", 0) or 0))
        ttk.Spinbox(fq, from_=0, to=168, textvariable=var_hours, width=5).pack(side="left")
        ttk.Label(fq, text="　快速更新抓最新幾則：").pack(side="left")
        var_quick = tk.IntVar(value=int(self.settings.get("quick_count", 50) or 50))
        ttk.Spinbox(fq, from_=10, to=500, textvariable=var_quick, width=5).pack(side="left")
        mp = self.find_mpris()
        var_mpris = tk.BooleanVar(value=bool(self.settings.get("use_mpris")) and bool(mp))
        ttk.Checkbutton(w, text="啟用鍵盤媒體鍵 / 桌面播放控制（MPRIS）", variable=var_mpris, state=("normal" if mp else "disabled")).pack(anchor="w", padx=12, pady=3)
        ttk.Label(w, text=("已偵測到 mpv-mpris 外掛。" if mp else "尚未偵測到 mpv-mpris 外掛，Debian / Ubuntu 可用：sudo apt install mpv-mpris"), foreground="gray", wraplength=560).pack(anchor="w", padx=28)
        # Cookie
        ttk.Separator(w, orient="horizontal").pack(fill="x", padx=12, pady=8)
        ttk.Label(w, text="Cookie 檔（私人清單、會員影片用）", font=("", 10, "bold")).pack(anchor="w", padx=12)
        ttk.Label(w, text="沒有設定時，抓清單會嘗試讀取 Chrome 的 cookie，播放則不帶 cookie。", foreground="gray", wraplength=560).pack(anchor="w", padx=12, pady=2)
        ck = ttk.Frame(w, padding=(12,4,12,0)); ck.pack(fill="x")
        var_cookie = tk.StringVar(value=self.cookie_file.get())
        ttk.Entry(ck, textvariable=var_cookie, width=48).pack(side="left", fill="x", expand=True, padx=(0,6))
        def _pick_cookie():
            p = filedialog.askopenfilename(title="選擇 cookies.txt", filetypes=[("Text","*.txt"),("All","*.*")], parent=w)
            if p: var_cookie.set(p)
        ttk.Button(ck, text="選擇…", command=_pick_cookie).pack(side="left")
        ttk.Button(ck, text="清除", command=lambda: var_cookie.set("")).pack(side="left", padx=(4,0))
        # ---- 系統設定路徑 ----
        ttk.Separator(w, orient="horizontal").pack(fill="x", padx=12, pady=10)
        ttk.Label(w, text="系統設定路徑", font=("", 10, "bold")).pack(anchor="w", padx=12)
        ttk.Label(w, text="清單、設定、上次位置都存在這個目錄裡。改到新目錄後，舊檔案會自動複製過去。", foreground="gray", wraplength=560).pack(anchor="w", padx=12, pady=2)
        path_frame = ttk.Frame(w, padding=(12,4,12,0)); path_frame.pack(fill="x")
        var_path = tk.StringVar(value=str(CFG_DIR))
        path_entry = ttk.Entry(path_frame, textvariable=var_path, width=48)
        path_entry.pack(side="left", fill="x", expand=True, padx=(0,6))
        def _pick_dir():
            d = filedialog.askdirectory(title="選擇新的設定位置目錄", initialdir=str(CFG_DIR), parent=w)
            if d: var_path.set(d)
        ttk.Button(path_frame, text="選擇目錄…", command=_pick_dir).pack(side="left")
        ttk.Label(w, text="目前：", foreground="gray").pack(anchor="w", padx=12, pady=(4,0))
        ttk.Label(w, textvariable=var_path, wraplength=580).pack(anchor="w", padx=12)
        f = ttk.Frame(w, padding=10); f.pack(fill="x", side="bottom")
        def _save():
            new_dir = var_path.get().strip()
            if not new_dir:
                messagebox.showwarning("沒有路徑", "請先選擇一個設定位置目錄。", parent=w); return
            old_dir = str(CFG_DIR)
            self.settings["auto_update_all_on_startup"] = bool(var_update.get())
            if var_resume.get(): var_remember.set(True)
            self.settings["remember_last_position"] = bool(var_remember.get())
            self.settings["auto_resume_on_startup"] = bool(var_resume.get())
            self.settings["skip_played"] = bool(var_skip.get())
            self.settings["dblclick_autoplay"] = bool(var_dbl.get())
            self.settings["skip_invalid"] = bool(var_inv.get())
            try: self.settings["auto_update_hours"] = max(0, min(168, int(var_hours.get())))
            except (tk.TclError, ValueError): pass
            try: self.settings["quick_count"] = max(10, min(500, int(var_quick.get())))
            except (tk.TclError, ValueError): pass
            self.settings["use_mpris"] = bool(var_mpris.get())
            ckv = var_cookie.get().strip(); self.cookie_file.set(ckv); self.settings["cookie_file"] = ckv
            # 先存到舊位置，確保設定不丟
            self.save_settings()
            if Path(new_dir) != Path(old_dir):
                try:
                    nd = Path(new_dir); nd.mkdir(parents=True, exist_ok=True)
                    # 複製舊檔案到新目錄（新目錄已有檔案就不覆蓋）
                    for src in (CFG_FILE, SETTINGS_FILE, LAST_FILE, HISTORY_FILE, CACHE_FILE, UPDATE_LOG_FILE):
                        if src.exists() and not (nd / src.name).exists():
                            shutil.copy2(src, nd / src.name)
                    # 寫指向檔到預設目錄，下次啟動就去新目錄讀
                    DEFAULT_CFG_DIR.mkdir(parents=True, exist_ok=True)
                    POINTER_FILE.write_text(str(nd), encoding="utf-8")
                    refresh_config_paths(nd)
                    self.cfg_label.set(f"設定路徑：{nd}，換電腦複製這個目錄就能帶走。")
                    # 再存一次到新位置
                    self.save_settings()
                    self.status.set(f"設定路徑已改到：{nd}")
                    messagebox.showinfo("設定路徑已變更", f"已改到：\n{nd}\n\n舊檔案已複製過去。\n建議關掉程式再重開，之後就會從新目錄讀取。", parent=w)
                except Exception as e:
                    messagebox.showerror("變更路徑失敗", str(e), parent=w); return
            else:
                self.status.set("已儲存設定")
            w.destroy()
            if var_update.get() and not self.all_pool and not self.fetching_all:
                self.auto_update_all_on_startup()
        ttk.Button(f, text="儲存", command=_save).pack(side="right", padx=3)
        ttk.Button(f, text="取消", command=w.destroy).pack(side="right", padx=3)
    def auto_update_all_on_startup(self):
        if self.updating or self.fetching_all: return
        self.update_all(True, kind="啟動", startup_only=True)
    def auto_update_tick(self):
        """依「自動更新間隔」設定，在背景定期更新所有清單。"""
        try:
            hours = int(self.settings.get("auto_update_hours", 0) or 0)
            if hours > 0 and not self.updating and time.time() - float(self.settings.get("last_auto_update", 0) or 0) >= hours * 3600:
                self.settings["last_auto_update"] = time.time(); self.save_settings()
                self.update_all(True, kind="自動", startup_only=True)
        finally:
            try: self.after(300000, self.auto_update_tick)
            except tk.TclError: pass
    # ---------- 手動更新清單標題 ----------
    def load_cache(self):
        try:
            if CACHE_FILE.exists():
                d = json.loads(CACHE_FILE.read_text(encoding="utf-8"))
                if isinstance(d, dict) and isinstance(d.get("lists"), dict): return d["lists"], set(d.get("new", []))
        except Exception: pass
        return {}, set()
    def save_cache(self):
        self._cache_job = None
        try: write_json_atomic(CACHE_FILE, {"lists": self.cache, "new": sorted(self.new_keys)})
        except Exception as e: print(f"[cache] {e}")
    def schedule_save_cache(self):
        if self._cache_job is None: self._cache_job = self.after(1500, self.save_cache)
    def cache_store(self, url, fresh, quick):
        """把抓到的標題存進快取。quick=True 時保留較舊、這次沒抓到的項目。回傳 (合併後清單, 新出現的 key 們)。"""
        n = self.normalize_url(url)
        old = (self.cache.get(n) or {}).get("videos") or []
        fk = {vkey(v) for v in fresh}; ok_ = {vkey(v) for v in old}
        merged = fresh + [o for o in old if vkey(o) not in fk] if quick else list(fresh)
        newk = [vkey(v) for v in fresh if old and vkey(v) not in ok_]
        for k in newk:
            if k and k not in self.played: self.new_keys.add(k)
        self.cache[n] = {"videos": merged, "updated": int(time.time())}
        self.schedule_save_cache()
        return merged, newk
    def pool_from_cache(self):
        """用快取組出「隨機播放所有清單」的影片池；任何一份納入的清單沒有快取就回傳 None。"""
        inc = [p for p in self.saved if p.get("include_in_all", True)]
        if not inc: return None
        pool = []; seen = set()
        for p in inc:
            c = self.cache.get(self.normalize_url(p["url"]))
            if not c or not c.get("videos"): return None
            for v in c["videos"]:
                if v.get("id") and v["id"] not in seen:
                    seen.add(v["id"]); pool.append({"title": v["title"], "channel": v["channel"], "duration": v.get("duration"), "id": v["id"], "url": v["url"], "from_list": p["name"]})
        return pool
    def refresh_current(self, quick=True):
        url = self.normalize_url(self.url_entry.get())
        if not url: return
        ent = self.find_saved_by_url(url)
        self.start_update([{"name": ent["name"] if ent else "目前清單", "url": url}], quick, "目前清單")
    def update_selected(self):
        p, _ = self.get_selected_saved()
        if not p: messagebox.showwarning("沒有選擇", "左邊先點一份已儲存的清單。"); return
        self.start_update([p], True, "選取")
    def update_all(self, quick=True, kind="全部", startup_only=False):
        ents = [p for p in self.saved if (p.get("update_on_startup", True) if startup_only else True)]
        if not ents: self.status.set("沒有可更新的清單"); return
        self.start_update(ents, quick, kind)
    def start_update(self, entries, quick=True, kind="手動"):
        if self.updating:
            self.status.set("正在更新中，請等一下或先按「取消更新」"); return
        ents = [{"name": p["name"], "url": p["url"]} for p in entries]
        if not ents: return
        self.updating = True; self.update_run_id += 1; run_id = self.update_run_id
        ev = threading.Event(); self.update_cancel = ev
        self.upd_bar.configure(maximum=len(ents), value=0); self.upd_text.set(f"更新中 0/{len(ents)}")
        self.upd_frame.pack(fill="x", pady=(2,0))
        end = int(self.settings.get("quick_count", 50) or 50) if quick else None
        threading.Thread(target=self._update_worker, args=(run_id, ents, self.cookie_file.get(), end, kind, ev, bool(self.settings.get("skip_invalid", True))), daemon=True).start()
    def _update_worker(self, run_id, ents, cookies, end, kind, ev, skip_invalid):
        results = []
        for i, p in enumerate(ents):
            if ev.is_set(): break
            self.ui(self._update_progress, run_id, i, len(ents), p["name"])
            try:
                data = self.run_ytdlp_playlist(p["url"], cookies, end=end)
                vids, skipped = parse_entries(data.get("entries"), p["url"], skip_invalid)
                if not vids and not skipped: raise RuntimeError("沒有抓到任何影片（yt-dlp 可能過舊）")
                results.append((p, vids, skipped, None))
            except Exception as ex:
                results.append((p, None, 0, str(ex)))
        self.ui(self._update_done, run_id, results, len(ents), ev.is_set(), kind, end is not None)
    def _update_progress(self, run_id, i, n, name):
        if run_id != self.update_run_id: return
        self.upd_bar.configure(value=i); self.upd_text.set(f"更新中 {i+1}/{n}：{name}")
    def cancel_update(self):
        if self.updating and self.update_cancel:
            self.update_cancel.set(); self.upd_text.set("正在取消…（會在目前這份清單抓完後停止）")
        else: self.status.set("目前沒有進行中的更新")
    def _update_done(self, run_id, results, total, cancelled, kind, quick):
        if run_id != self.update_run_id: return
        self.updating = False; self.update_cancel = None; self.upd_frame.pack_forget()
        ok_n = 0; new_total = 0; failed = []; skipped_total = 0; shown_url = self.normalize_url(self.url_entry.get())
        for p, vids, skipped, err in results:
            ent = self.find_saved_by_url(p["url"])
            if err is not None:
                failed.append(f"{p['name']}（{err}）")
                if ent is not None: ent["last_error"] = err[:200]
                continue
            ok_n += 1; skipped_total += skipped
            merged, newk = self.cache_store(p["url"], vids, quick)
            new_total += len(newk)
            if ent is not None:
                ent["count"] = len(merged); ent["updated"] = int(time.time()); ent.pop("last_error", None)
            if self.normalize_url(p["url"]) == shown_url and self.loaded_url != "*all*":
                self.set_videos(merged); self.loaded_url = self.url_entry.get().strip()
        self.save_saved(); self.refresh_saved_list()
        # 合併池：所有「納入」的清單都有快取時就可用，隨機播放所有清單不必再等
        pool = self.pool_from_cache()
        if pool is not None:
            self.all_pool = pool; self.pool_complete = True
            if self.loaded_url == "*all*" and self.play_mode.get() == "shuffle_all": self.set_videos(self.pool_to_videos(pool))
        self.log_update(kind, quick, total, ok_n, new_total, failed, cancelled)
        tail = f"；失敗 {len(failed)} 份：{'、'.join(failed)}" if failed else ""
        inv = f"；略過 {skipped_total} 則已刪除 / 私人影片" if skipped_total else ""
        self.status.set(f"{'已取消，' if cancelled else ''}更新完成（{'快速' if quick else '完整'}）：{ok_n}/{total} 份成功，新增 {new_total} 則{inv}{tail}")
    def log_update(self, kind, quick, total, ok_n, new_total, failed, cancelled):
        try:
            log = []
            if UPDATE_LOG_FILE.exists():
                log = json.loads(UPDATE_LOG_FILE.read_text(encoding="utf-8"))
                if not isinstance(log, list): log = []
            log.append({"ts": int(time.time()), "kind": kind, "mode": "快速" if quick else "完整", "total": total, "ok": ok_n, "new": new_total, "failed": failed, "cancelled": bool(cancelled)})
            write_json_atomic(UPDATE_LOG_FILE, log[-200:])
        except Exception as e: print(f"[update_log] {e}")
    def show_update_log(self):
        w = tk.Toplevel(self); w.title("更新紀錄"); w.geometry("760x360"); w.transient(self)
        cols = ("time", "kind", "mode", "ok", "new", "failed")
        tv = ttk.Treeview(w, columns=cols, show="headings")
        for c, t, wd in (("time","時間",130),("kind","來源",70),("mode","方式",60),("ok","成功",70),("new","新增則數",70),("failed","失敗 / 備註",330)):
            tv.heading(c, text=t); tv.column(c, width=wd, anchor="w")
        tv.pack(fill="both", expand=True, padx=8, pady=8)
        try: log = json.loads(UPDATE_LOG_FILE.read_text(encoding="utf-8")) if UPDATE_LOG_FILE.exists() else []
        except Exception: log = []
        for r in reversed(log if isinstance(log, list) else []):
            note = "；".join(r.get("failed", [])) + ("（已取消）" if r.get("cancelled") else "")
            tv.insert("", "end", values=(self.fmt_ts(r.get("ts")), r.get("kind", ""), r.get("mode", ""), f"{r.get('ok',0)}/{r.get('total',0)}", r.get("new", 0), note))
        ttk.Button(w, text="關閉", command=w.destroy).pack(pady=(0,8))

    # ---------- 記得上次位置 ----------
    def load_last_state(self):
        try:
            if LAST_FILE.exists():
                data = json.loads(LAST_FILE.read_text(encoding="utf-8"))
                if isinstance(data, dict) and data.get("video_url"): return data
        except Exception: pass
        return None
    def save_last_state(self, force=False):
        if not self.settings.get("remember_last_position") and not self.settings.get("auto_resume_on_startup"): return
        if not (0 <= self.current_index < len(self.videos)): return
        now = time.time()
        if not force and now - self.last_save_ts < 5: return
        self.last_save_ts = now
        v = self.videos[self.current_index]
        pos = 0
        try: pos = float(self.pos_var.get())
        except Exception: pass
        # 「隨機播放所有清單」時 videos 是合併結果，要記錄影片實際來源的清單，下次才找得回來
        pl_name = self.current_saved_name; pl_url = self.url_entry.get().strip()
        src = v.get("from_list")
        if src:
            for p in self.saved:
                if p["name"] == src: pl_name, pl_url = p["name"], p["url"]; break
        try:
            CFG_DIR.mkdir(parents=True, exist_ok=True)
            rec = {"playlist_name": pl_name, "playlist_url": pl_url, "video_id": v.get("id",""), "video_url": v.get("url",""), "title": v.get("title",""), "position": pos, "duration": self.duration_sec, "play_mode": self.play_mode.get()}
            if pl_name: self.list_positions[pl_name] = {k: rec[k] for k in ("playlist_name","playlist_url","video_id","video_url","title","position")}
            names = {p["name"] for p in self.saved}
            self.list_positions = {k: x for k, x in self.list_positions.items() if k in names}
            write_json_atomic(LAST_FILE, dict(rec, per_list=self.list_positions))
        except Exception: pass
    def restore_last_state(self):
        last = self.load_last_state()
        if not last: return
        self.pending_restore = last
        if last.get("playlist_url"):
            self.url_entry.delete(0, tk.END); self.url_entry.insert(0, last["playlist_url"])
        if last.get("playlist_name"):
            self.current_saved_name = last["playlist_name"]; self.refresh_saved_list()
        self.status.set(f"正在回到上次：{last.get('title','')}")
        self.fetch_thread(silent=True)

    # ---------- 儲存清單 ----------
    UNGROUPED = "（未分組）"; ALL_GROUPS = "（全部）"
    def clean_saved(self, data):
        out = []
        for x in data:
            if isinstance(x, dict) and isinstance(x.get("name"), str) and isinstance(x.get("url"), str) and x["name"].strip() and x["url"].strip():
                out.append(x)
        return out
    def load_saved(self):
        bak = CFG_FILE.with_name(CFG_FILE.name + ".bak")
        corrupt = False
        for path in (CFG_FILE, bak):
            if not path.exists(): continue
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
                if isinstance(data, list):       # 空清單代表使用者刪光了，不要塞回預設清單
                    if path is bak: self.startup_notice = "playlists.json 損毀，已改用上一版備份（.bak）"
                    return self.clean_saved(data)
            except Exception: pass
            if path == CFG_FILE:
                corrupt = True
                try: shutil.copy2(CFG_FILE, CFG_FILE.with_name(CFG_FILE.name + ".corrupt"))
                except OSError: pass
        if corrupt: self.startup_notice = "playlists.json 無法讀取，也沒有可用備份；原檔已留為 .corrupt，目前使用預設清單"
        return [dict(x) for x in DEFAULT_PLAYLISTS]
    def save_saved(self):
        try: write_json_atomic(CFG_FILE, self.saved, backup=True)
        except Exception as e: messagebox.showerror("儲存失敗", str(e))
    def load_list_positions(self):
        try:
            if LAST_FILE.exists():
                d = json.loads(LAST_FILE.read_text(encoding="utf-8")).get("per_list", {})
                if isinstance(d, dict): return d
        except Exception: pass
        return {}
    # --- 網址 ---
    def normalize_url(self, u):
        """整理網址：補 https、去掉追蹤參數；影片網址帶 list= 時改成播放清單網址。"""
        u = (u or "").strip().strip('"\'')
        if not u: return ""
        if not re.match(r"^[a-zA-Z][a-zA-Z0-9+.-]*://", u): u = "https://" + u
        p = urlparse(u)
        host = p.netloc.lower()
        q = [(k, v) for k, v in parse_qsl(p.query, keep_blank_values=True) if k not in ("si", "feature", "pp", "utm_source", "utm_medium", "utm_campaign", "index", "t")]
        qd = dict(q)
        if host in ("youtube.com", "m.youtube.com"): host = "www.youtube.com"
        if host.endswith("youtube.com") and p.path == "/watch" and qd.get("list"):
            return f"https://www.youtube.com/playlist?list={qd['list']}"
        return urlunparse((p.scheme.lower(), host, p.path.rstrip("/") if p.path != "/" else p.path, "", urlencode(q), ""))
    def valid_url(self, u):
        p = urlparse(u or "")
        return p.scheme in ("http", "https") and "." in p.netloc and not re.search(r"\s", u)
    def find_saved_by_url(self, url):
        n = self.normalize_url(url)
        for p in self.saved:
            if self.normalize_url(p["url"]) == n: return p
        return None
    def auto_name(self, url, taken):
        p = urlparse(url); qd = dict(parse_qsl(p.query))
        base = qd.get("list") or (p.path.strip("/").split("/")[-1] if p.path.strip("/") else p.netloc) or "清單"
        name = base; n = 2
        while name in taken: name = f"{base}-{n}"; n += 1
        return name
    def groups(self):
        return sorted({p.get("group", "").strip() for p in self.saved if p.get("group", "").strip()})
    # --- 對話框 ---
    def entry_dialog(self, title, entry=None, url_hint=""):
        """新增 / 編輯共用的單一對話框。回傳欄位 dict；取消回傳 None。"""
        e = entry or {}
        w = tk.Toplevel(self); w.title(title); w.transient(self); w.grab_set(); w.resizable(False, False)
        v_name = tk.StringVar(value=e.get("name", "")); v_url = tk.StringVar(value=e.get("url", url_hint)); v_group = tk.StringVar(value=e.get("group", ""))
        v_all = tk.BooleanVar(value=e.get("include_in_all", True)); v_start = tk.BooleanVar(value=e.get("update_on_startup", True))
        f = ttk.Frame(w, padding=12); f.pack(fill="both")
        ttk.Label(f, text="名稱：").grid(row=0, column=0, sticky="e", pady=3)
        en = ttk.Entry(f, textvariable=v_name, width=46); en.grid(row=0, column=1, sticky="we", pady=3)
        ttk.Label(f, text="網址：").grid(row=1, column=0, sticky="e", pady=3)
        ttk.Entry(f, textvariable=v_url, width=46).grid(row=1, column=1, sticky="we", pady=3)
        ttk.Label(f, text="分組：").grid(row=2, column=0, sticky="e", pady=3)
        ttk.Combobox(f, textvariable=v_group, values=self.groups(), width=44).grid(row=2, column=1, sticky="we", pady=3)
        ttk.Checkbutton(f, text="納入「隨機播放所有清單」", variable=v_all).grid(row=3, column=1, sticky="w")
        ttk.Checkbutton(f, text="啟動時自動更新這份清單", variable=v_start).grid(row=4, column=1, sticky="w")
        ttk.Label(f, text="網址會自動整理（補 https、去掉追蹤參數；影片網址帶 list= 會改成播放清單）。", foreground="gray", wraplength=380).grid(row=5, column=1, sticky="w", pady=(6,0))
        result = {}
        def ok(_=None):
            name = v_name.get().strip(); url = self.normalize_url(v_url.get())
            if not name: messagebox.showwarning("缺少名稱", "請輸入清單名稱。", parent=w); return
            if not self.valid_url(url): messagebox.showwarning("網址不正確", "請輸入 http(s) 網址。", parent=w); return
            for p in self.saved:
                if p is entry: continue
                if p["name"] == name: messagebox.showwarning("名稱重複", f"已有一份叫「{name}」的清單，請換一個名稱。", parent=w); return
            dup = self.find_saved_by_url(url)
            if dup is not None and dup is not entry and not messagebox.askyesno("網址重複", f"這個網址已存在於「{dup['name']}」，仍要新增嗎？", parent=w): return
            result.update(name=name, url=url, group=v_group.get().strip(), include_in_all=bool(v_all.get()), update_on_startup=bool(v_start.get()))
            w.destroy()
        bf = ttk.Frame(w, padding=(12,0,12,12)); bf.pack(fill="x")
        ttk.Button(bf, text="確定", command=ok).pack(side="right", padx=3)
        ttk.Button(bf, text="取消", command=w.destroy).pack(side="right", padx=3)
        w.bind("<Return>", ok); w.bind("<Escape>", lambda e: w.destroy())
        en.focus_set(); self.wait_window(w)
        return result or None
    # --- 清單操作 ---
    def on_group_change(self):
        g = self.group_filter.get()
        self.set_pref("group_filter", "" if g in ("", self.ALL_GROUPS) else g)
        self.refresh_saved_list()
    def refresh_saved_list(self):
        gl = self.groups()
        vals = [self.ALL_GROUPS] + gl + ([self.UNGROUPED] if any(not p.get("group", "").strip() for p in self.saved) and gl else [])
        self.group_cb.configure(values=vals)
        g = self.group_filter.get()
        if g not in vals: g = self.ALL_GROUPS
        self.group_filter.set(g)
        def match(p):
            pg = p.get("group", "").strip()
            return g == self.ALL_GROUPS or (g == self.UNGROUPED and not pg) or pg == g
        self.saved_view = [i for i, p in enumerate(self.saved) if match(p)]
        keep = self.get_selected_saved()[1]
        self.saved_list.delete(0, tk.END)
        for i in self.saved_view:
            p = self.saved[i]
            mark = "▶ " if p["name"] == self.current_saved_name else ""
            warn = "⚠ " if p.get("last_error") else ""
            off = "" if p.get("include_in_all", True) else "（不納入隨機）"
            self.saved_list.insert(tk.END, f"{mark}{warn}{p['name']}{off}")
            if p.get("last_error"): self.saved_list.itemconfig(tk.END, foreground="#b00020")
        if keep in self.saved_view:
            self.saved_list.selection_set(self.saved_view.index(keep))
        n = len(self.saved); shown = len(self.saved_view)
        self.saved_count.set(f"已儲存 {n} 份清單" if shown == n else f"顯示 {shown} / {n} 份清單")
        if self.pending_add and self.find_saved_by_url(self.pending_add["url"]) is not None: self.hide_add_bar()
        if self.manager_refresh:
            try: self.manager_refresh()
            except Exception: self.manager_refresh = None
    def on_saved_click(self, e):
        """單擊左側清單即切換（已經是目前這份就不重複載入）。"""
        i = self.saved_list.nearest(e.y)
        bb = self.saved_list.bbox(i) if i >= 0 else None
        if not bb or e.y > bb[1] + bb[3] or i >= len(self.saved_view): return    # 點在空白處
        idx = self.saved_view[i]; p = self.saved[idx]
        self.saved_list.selection_clear(0, tk.END); self.saved_list.selection_set(i)
        if p["name"] == self.current_saved_name and self.loaded_url == p["url"]: return
        self.load_saved_item(idx)
    def get_selected_saved(self):
        sel = self.saved_list.curselection() if hasattr(self, "saved_list") else ()
        if not sel or sel[0] >= len(self.saved_view): return None, -1
        i = self.saved_view[sel[0]]
        return self.saved[i], i
    def load_saved_item(self, idx=None, autoplay=False):
        if idx is None:
            _, idx = self.get_selected_saved()
        if idx < 0 or idx >= len(self.saved): return
        p = self.saved[idx]
        self.current_saved_name = p["name"]
        self.url_entry.delete(0, tk.END); self.url_entry.insert(0, p["url"])
        self.refresh_saved_list(); self.status.set(f"已切換到：{p['name']}")
        pos = self.list_positions.get(p["name"]) if self.settings.get("remember_last_position") else None
        self.pending_restore = dict(pos) if pos else None      # 回到這份清單上次聽到的位置
        self.autoplay_after_fetch = bool(autoplay)
        c = self.cache.get(self.normalize_url(p["url"]))
        if c and c.get("videos") and self.loaded_url != p["url"]:
            self.shuffle_history = []; self.shuffle_round = 1; self.shuffle_queue = []; self.play_next_keys = []
            self.set_videos(list(c["videos"])); self.loaded_url = p["url"]
            if self.play_mode.get() in self.SHUFFLE_MODES: self.reset_shuffle_queue(exclude_current=True)
        self.fetch_thread()
    # --- 抓取完成後一鍵加入 ---
    def offer_add(self, url, title, count):
        name = (title or "").strip() or self.auto_name(self.normalize_url(url), {p["name"] for p in self.saved})
        self.pending_add = {"name": name, "url": self.normalize_url(url), "count": count}
        self.add_text.set(f"這份清單還沒儲存：「{name}」（{count} 則）")
        if not self.add_bar.winfo_ismapped(): self.add_bar.pack(fill="x", before=self.main_frame)
    def hide_add_bar(self):
        self.pending_add = None
        if hasattr(self, "add_bar"): self.add_bar.pack_forget()
    def quick_add(self, edit=False):
        pa = self.pending_add
        if not pa: self.status.set("沒有待加入的清單，請先抓取一個新網址"); return
        name = pa["name"]; taken = {p["name"] for p in self.saved}; base = name; n = 2
        while name in taken: name = f"{base}-{n}"; n += 1
        g = self.group_filter.get()
        ent = {"name": name, "url": pa["url"], "group": "" if g in ("", self.ALL_GROUPS, self.UNGROUPED) else g, "include_in_all": True, "update_on_startup": True}
        if edit:
            ent = self.entry_dialog("新增清單", ent)
            if not ent: return
        ent["count"] = pa["count"]; ent["updated"] = int(time.time())
        self.saved.append(ent); self.current_saved_name = ent["name"]
        self.hide_add_bar(); self.save_saved(); self.refresh_saved_list()
        if ent["name"] in [self.saved[i]["name"] for i in self.saved_view]:
            self.saved_list.selection_clear(0, tk.END)
            self.saved_list.selection_set([self.saved[i]["name"] for i in self.saved_view].index(ent["name"]))
        self.status.set(f"已加入清單：{ent['name']}")
    def add_saved(self):
        res = self.entry_dialog("新增清單", None, self.url_entry.get().strip())
        if not res: return
        self.saved.append(res); self.save_saved(); self.refresh_saved_list(); self.status.set(f"已儲存：{res['name']}")
    def save_current(self):
        url = self.normalize_url(self.url_entry.get())
        if not url:
            messagebox.showwarning("沒有網址", "上面輸入框先貼上清單網址。"); return
        if self.current_saved_name:
            for p in self.saved:
                if p["name"] == self.current_saved_name:
                    p["url"] = url; self.save_saved(); self.refresh_saved_list(); self.status.set(f"已更新：{self.current_saved_name}"); return
        dup = self.find_saved_by_url(url)
        if dup is not None:
            self.status.set(f"這個網址已經存在於「{dup['name']}」"); return
        self.add_saved()
    def edit_saved(self, idx=None):
        if idx is None:
            p, idx = self.get_selected_saved()
        else: p = self.saved[idx] if 0 <= idx < len(self.saved) else None
        if not p:
            messagebox.showwarning("沒有選擇", "左邊先點一份已儲存的清單。"); return
        res = self.entry_dialog("編輯清單", p)
        if not res: return
        old = p["name"]
        p.update(res)
        if old != p["name"]:
            if old in self.list_positions: self.list_positions[p["name"]] = self.list_positions.pop(old)
            if self.current_saved_name == old: self.current_saved_name = p["name"]
        self.save_saved(); self.refresh_saved_list(); self.status.set(f"已修改：{p['name']}")
    def delete_saved(self, idx=None):
        if idx is None:
            p, idx = self.get_selected_saved()
        else: p = self.saved[idx] if 0 <= idx < len(self.saved) else None
        if not p:
            messagebox.showwarning("沒有選擇", "左邊先點一份已儲存的清單。"); return
        if not messagebox.askyesno("刪除", f"確定刪除「{p['name']}」嗎？\n不會刪掉 YouTube 上的清單，只刪掉這裡的捷徑。\n（刪除後可用 Ctrl+Z 復原）"): return
        self.undo_stack.append((idx, self.saved.pop(idx))); del self.undo_stack[:-10]
        if self.current_saved_name == p["name"]: self.current_saved_name = ""
        self.save_saved(); self.refresh_saved_list(); self.status.set(f"已刪除：{p['name']}（Ctrl+Z 可復原）")
    def undo_delete(self):
        if not self.undo_stack: self.status.set("沒有可以復原的刪除"); return
        idx, p = self.undo_stack.pop()
        if any(x["name"] == p["name"] for x in self.saved): p = dict(p, name=p["name"] + "（復原）")
        self.saved.insert(min(idx, len(self.saved)), p)
        self.save_saved(); self.refresh_saved_list(); self.status.set(f"已復原：{p['name']}")
    def move_saved(self, idx, d):
        j = idx + d
        if idx < 0 or not (0 <= j < len(self.saved)): return idx
        self.saved[idx], self.saved[j] = self.saved[j], self.saved[idx]
        self.save_saved(); self.refresh_saved_list(); return j
    def on_saved_context(self, e):
        i = self.saved_list.nearest(e.y)
        if i < 0 or i >= len(self.saved_view): return
        self.saved_list.selection_clear(0, tk.END); self.saved_list.selection_set(i)
        idx = self.saved_view[i]; p = self.saved[idx]; m = self.saved_menu
        m.delete(0, tk.END)
        m.add_command(label="載入", command=lambda: self.load_saved_item(idx))
        m.add_command(label="載入並播放", command=lambda: self.load_saved_item(idx, autoplay=True))
        m.add_command(label="🔄 更新這份清單", command=lambda: self.start_update([p], True, "選取"))
        m.add_separator()
        m.add_command(label="編輯…（F2）", command=lambda: self.edit_saved(idx))
        m.add_command(label="上移", command=lambda: self.move_saved(idx, -1))
        m.add_command(label="下移", command=lambda: self.move_saved(idx, 1))
        m.add_command(label="刪除（Del）", command=lambda: self.delete_saved(idx))
        m.add_separator()
        m.add_command(label="複製網址", command=lambda: (self.clipboard_clear(), self.clipboard_append(p["url"]), self.status.set("已複製清單網址")))
        m.add_command(label="在瀏覽器開啟", command=lambda: webbrowser.open(p["url"]))
        try: m.tk_popup(e.x_root, e.y_root)
        finally: m.grab_release()
    # --- 匯入 / 匯出 / 批次 ---
    def export_saved(self):
        p = filedialog.asksaveasfilename(title="匯出清單", defaultextension=".json", initialfile="youtube_podcast_playlists.json", filetypes=[("JSON", "*.json")])
        if not p: return
        try: write_json_atomic(p, self.saved); self.status.set(f"已匯出 {len(self.saved)} 份清單到 {p}")
        except Exception as ex: messagebox.showerror("匯出失敗", str(ex))
    def import_saved(self, path=None):
        p = path or filedialog.askopenfilename(title="匯入清單", filetypes=[("JSON", "*.json"), ("All", "*.*")])
        if not p: return
        try:
            data = json.loads(Path(p).read_text(encoding="utf-8"))
            if not isinstance(data, list): raise ValueError("檔案內容不是清單陣列")
            items = self.clean_saved(data)
        except Exception as ex:
            messagebox.showerror("匯入失敗", str(ex)); return
        added = skipped = 0
        for x in items:
            url = self.normalize_url(x["url"])
            if self.find_saved_by_url(url) is not None: skipped += 1; continue
            name = x["name"].strip(); base = name; n = 2
            while any(q["name"] == name for q in self.saved): name = f"{base}-{n}"; n += 1
            self.saved.append(dict(x, name=name, url=url)); added += 1
        self.save_saved(); self.refresh_saved_list()
        self.status.set(f"匯入完成：新增 {added} 份，略過重複 {skipped} 份")
    def batch_add(self):
        w = tk.Toplevel(self); w.title("批次新增清單"); w.geometry("560x340"); w.transient(self); w.grab_set()
        ttk.Label(w, text="每行一份：「名稱 | 網址」，或只貼網址（名稱自動產生）。", padding=8).pack(anchor="w")
        t = tk.Text(w, height=12); t.pack(fill="both", expand=True, padx=8)
        def go():
            added = skipped = 0
            for line in t.get("1.0", tk.END).splitlines():
                line = line.strip()
                if not line: continue
                if "|" in line: name, url = [x.strip() for x in line.split("|", 1)]
                else: name, url = "", line
                url = self.normalize_url(url)
                if not self.valid_url(url) or self.find_saved_by_url(url) is not None: skipped += 1; continue
                taken = {q["name"] for q in self.saved}
                if not name or name in taken: name = self.auto_name(url, taken) if not name else f"{name}-2"
                self.saved.append({"name": name, "url": url}); added += 1
            self.save_saved(); self.refresh_saved_list(); self.status.set(f"批次新增：新增 {added} 份，略過 {skipped} 行（重複或網址不正確）"); w.destroy()
        f = ttk.Frame(w, padding=8); f.pack(fill="x")
        ttk.Button(f, text="新增", command=go).pack(side="right", padx=3); ttk.Button(f, text="取消", command=w.destroy).pack(side="right")
    def fmt_ts(self, ts):
        try: return time.strftime("%m-%d %H:%M", time.localtime(int(ts))) if ts else ""
        except Exception: return ""
    def open_manager(self):
        if self.manager_win is not None:
            try:
                if self.manager_win.winfo_exists(): self.manager_win.lift(); return
            except Exception: pass
        w = tk.Toplevel(self); self.manager_win = w; w.title("儲存清單管理員"); w.geometry("860x440"); w.transient(self)
        ttk.Label(w, text="點兩下 = 載入並切換。可上下移動調整順序（也會影響側邊清單順序）。", padding=8).pack(fill="x")
        cols = ("name", "group", "count", "updated", "flags", "url")
        tv = ttk.Treeview(w, columns=cols, show="headings", selectmode="browse")
        for c, t, wd in (("name","名稱",160),("group","分組",90),("count","則數",60),("updated","最近更新",100),("flags","設定",110),("url","網址",330)):
            tv.heading(c, text=t); tv.column(c, width=wd, anchor=("center" if c == "count" else "w"))
        tv.tag_configure("err", foreground="#b00020")
        tv.pack(fill="both", expand=True, padx=8)
        def fill(select=None):
            tv.delete(*tv.get_children())
            for i, p in enumerate(self.saved):
                flags = ("" if p.get("include_in_all", True) else "不納入隨機 ") + ("" if p.get("update_on_startup", True) else "啟動不更新")
                name = ("⚠ " if p.get("last_error") else "") + p["name"]
                tv.insert("", "end", iid=str(i), values=(name, p.get("group", ""), p.get("count", ""), self.fmt_ts(p.get("updated")), flags.strip(), p["url"]), tags=(("err",) if p.get("last_error") else ()))
            if select is not None and tv.exists(str(select)): tv.selection_set(str(select)); tv.see(str(select))
        self.manager_refresh = lambda: fill(sel())
        def sel():
            s_ = tv.selection(); return int(s_[0]) if s_ else None
        def act(fn):
            i = sel()
            if i is None: messagebox.showwarning("沒有選擇", "請先點一份清單。", parent=w); return
            fn(i)
        def do_load(i): self.load_saved_item(i); w.destroy()
        def do_move(d):
            i = sel()
            if i is not None: fill(self.move_saved(i, d))
        tv.bind("<Double-1>", lambda e: act(do_load))
        tv.bind("<Delete>", lambda e: act(self.delete_saved))
        tv.bind("<Control-z>", lambda e: self.undo_delete())
        f = ttk.Frame(w, padding=8); f.pack(fill="x")
        for text, cmd in (("載入 / 切換", lambda: act(do_load)), ("新增", self.add_saved), ("編輯", lambda: act(self.edit_saved)), ("刪除", lambda: act(self.delete_saved)),
                          ("復原刪除", self.undo_delete), ("▲ 上移", lambda: do_move(-1)), ("▼ 下移", lambda: do_move(1)),
                          ("匯入", self.import_saved), ("匯出", self.export_saved), ("批次新增", self.batch_add)):
            ttk.Button(f, text=text, command=cmd).pack(side="left", padx=2)
        def close():
            self.manager_refresh = None; self.manager_win = None; w.destroy()
        ttk.Button(f, text="關閉", command=close).pack(side="right")
        w.protocol("WM_DELETE_WINDOW", close)
        fill()

    # ---------- 播放模式（三選一） + 隨機不重複 ----------
    def on_mode_change(self):
        mode = self.play_mode.get()
        self.set_pref("play_mode", mode)
        if mode == "sequential":
            self.status.set("播放模式：自動連續播放（照清單順序）")
        elif mode == "shuffle_current":
            self.shuffle_history = []; self.shuffle_round = 1
            self.reset_shuffle_queue(exclude_current=True)
            self.status.set("播放模式：隨機播放目前清單（不重複，聽完一輪才重洗）")
        elif mode == "shuffle_all":
            if not (self.all_pool and self.pool_complete):
                pool = self.pool_from_cache()
                if pool is not None: self.all_pool = pool; self.pool_complete = True
            if self.all_pool and self.pool_complete:
                self.set_videos(self.pool_to_videos(self.all_pool)); self.loaded_url = "*all*"
                self.shuffle_round = 1; self.reset_shuffle_queue(exclude_current=True)
                self.status.set(f"播放模式：隨機播放所有清單（已用啟動時更新的快取，共 {len(self.all_pool)} 則）")
            else:
                self.status.set("播放模式：隨機播放所有清單（正在合併所有已儲存清單…）")
                self.fetch_all_thread()
    def pool_to_videos(self, pool):
        return [{"title": v["title"], "channel": f"{v['channel']} / {v['from_list']}", "duration": v["duration"], "id": v["id"], "url": v["url"], "from_list": v["from_list"]} for v in pool]
    def fetch_all_thread(self):
        self.start_fetch_all(cache_only=False)
    def start_fetch_all(self, cache_only):
        if self.fetching_all: return
        self.fetching_all = True      # 在主執行緒先設旗標，避免連點時重複啟動
        inc = [p for p in self.saved if p.get("include_in_all", True)]
        saved = [dict(p) for p in inc if p.get("update_on_startup", True)] if cache_only else [dict(p) for p in inc]
        self._run_complete = len(saved) == len(inc)
        cookies = self.cookie_file.get()
        threading.Thread(target=self.fetch_all, args=(saved, cookies, cache_only), daemon=True).start()
    def fetch_all(self, saved, cookies, cache_only=False):
        """背景執行緒：只負責抓資料，不碰任何 Tk 物件；結果由 _fetch_all_done 在主執行緒處理。"""
        pool = []; seen = set(); failed = []
        try:
            for p in saved:
                try:
                    data = self.run_ytdlp_playlist(p["url"], cookies)
                except Exception as ex:
                    failed.append(f"{p['name']}（{ex}）")
                    continue
                if not data.get("entries"):
                    failed.append(f"{p['name']}（沒有抓到任何影片）"); continue
                for e in (data.get("entries") or []):
                    if not e: continue
                    vid = e.get("id", "")
                    if not vid or vid in seen or (self.settings.get("skip_invalid", True) and (e.get("title") or "").strip().lower() in INVALID_TITLES): continue
                    seen.add(vid)
                    pool.append({"title": e.get("title", "(無標題)"), "channel": e.get("channel") or e.get("uploader") or "", "duration": e.get("duration"), "id": vid, "url": f"https://www.youtube.com/watch?v={vid}", "from_list": p["name"]})
        finally:
            self.ui(self._fetch_all_done, pool, len(saved), failed, cache_only)
    def _fetch_all_done(self, pool, n_lists, failed, cache_only):
        self.fetching_all = False
        self.all_pool = pool; self.pool_complete = self._run_complete
        tail = f"；失敗 {len(failed)} 份：{'、'.join(failed)}" if failed else ""
        if cache_only:
            self.status.set(f"啟動時自動更新完成：已更新 {n_lists - len(failed)}/{n_lists} 份清單，共 {len(pool)} 則標題{tail}")
            return
        self.set_videos(self.pool_to_videos(pool)); self.loaded_url = "*all*"
        self.shuffle_round = 1; self.reset_shuffle_queue(exclude_current=True)
        self.status.set(f"隨機播放所有清單：已合併 {n_lists} 份清單，共 {len(pool)} 則（重複的已去掉）{tail}")
    def current_key(self):
        if 0 <= self.current_index < len(self.videos): return vkey(self.videos[self.current_index])
        return None
    def reset_shuffle_queue(self, exclude_current=True):
        """重建隨機佇列（存的是影片 key，清單更新後仍然有效）。排除「已排除」的，以及（依設定）已聽過的。"""
        cur = self.current_key()
        keys = [vkey(v) for v in self.videos if vkey(v) and vkey(v) not in self.excluded]
        pool = [k for k in keys if not (self.settings.get("skip_played") and k in self.played)]
        if not pool and keys:
            pool = list(keys)
            self.status.set("清單裡的影片都聽過了，重新開始一輪")
        if exclude_current and cur in pool and len(pool) > 1: pool.remove(cur)
        random.shuffle(pool); self.shuffle_queue = pool
    def pick_shuffle_next(self):
        if not self.videos: return -1
        if len(self.videos) == 1: return 0
        self.shuffle_queue = [k for k in self.shuffle_queue if k in self.video_index]
        if not self.shuffle_queue:
            self.shuffle_round += 1; self.reset_shuffle_queue(exclude_current=True)
            self.status.set(f"一輪聽完，重新洗牌（第 {self.shuffle_round} 輪）")
        if not self.shuffle_queue: return -1
        return self.video_index[self.shuffle_queue.pop(0)]
    def pick_random_index(self): return self.pick_shuffle_next()
    def remap_queue(self, old_keys=None):
        """清單內容變動（更新標題）後，讓佇列與歷史仍然有效：去掉消失的、把「新出現」的影片隨機插入。"""
        keys = set(self.video_index)
        self.shuffle_queue = [k for k in self.shuffle_queue if k in keys]
        self.shuffle_history = [k for k in self.shuffle_history if k in keys]
        self.play_next_keys = [k for k in self.play_next_keys if k in keys]
        if old_keys is not None and self.play_mode.get() in self.SHUFFLE_MODES:
            cur = self.current_key()
            for k in keys - set(old_keys):
                if k != cur and k not in self.excluded and k not in self.shuffle_queue:
                    self.shuffle_queue.insert(random.randint(0, len(self.shuffle_queue)), k)
    def seq_next_index(self):
        """順序播放：依「目前畫面上的順序」找下一則（套用搜尋 / 排序 / 隱藏後的清單）。"""
        cur = self.current_index
        if cur in self.view:
            p = self.view.index(cur); cand = self.view[p + 1:]
        else:
            cand = [i for i in self.view if i > cur]
        for i in cand:
            if vkey(self.videos[i]) not in self.excluded: return i
        return -1
    def choose_next(self):
        """決定下一則要播哪一則（會消耗佇列）。插播優先，其次依播放模式。"""
        while self.play_next_keys:
            k = self.play_next_keys.pop(0)
            if k in self.video_index: return self.video_index[k]
        if self.play_mode.get() in self.SHUFFLE_MODES: return self.pick_shuffle_next()
        return self.seq_next_index()
    def peek_next_index(self):
        """偷看下一則是哪一則（不消耗佇列），預先解析網址用。"""
        for k in self.play_next_keys:
            if k in self.video_index: return self.video_index[k]
        if self.play_mode.get() in self.SHUFFLE_MODES:
            for k in self.shuffle_queue:
                if k in self.video_index: return self.video_index[k]
            return -1
        return self.seq_next_index()

    # ---------- UI ----------
    def build_ui(self):
        top = ttk.Frame(self, padding=8); top.pack(fill="x")
        ttk.Label(top, text="播放清單 / 頻道網址：").pack(side="left")
        self.url_entry = ttk.Entry(top, width=40); self.url_entry.pack(side="left", fill="x", expand=True, padx=5)
        self.url_entry.insert(0, "https://www.youtube.com/playlist?list=WL")
        self.url_entry.bind("<Return>", lambda e: self.fetch_thread())
        ttk.Button(top, text="抓取", command=self.fetch_thread).pack(side="left", padx=2)
        ttk.Button(top, text="🔄 更新", command=lambda: self.refresh_current(True)).pack(side="left", padx=2)
        um = ttk.Menubutton(top, text="更新 ▾"); um.pack(side="left", padx=2)
        umm = tk.Menu(um, tearoff=0); um["menu"] = umm
        umm.add_command(label="更新目前清單（快速，F5）", command=lambda: self.refresh_current(True))
        umm.add_command(label="完整更新目前清單（Ctrl+F5）", command=lambda: self.refresh_current(False))
        umm.add_command(label="更新左側選取的清單", command=self.update_selected)
        umm.add_separator()
        umm.add_command(label="更新全部清單（快速）", command=lambda: self.update_all(True))
        umm.add_command(label="完整更新全部清單", command=lambda: self.update_all(False))
        umm.add_separator()
        umm.add_command(label="取消更新", command=self.cancel_update)
        umm.add_command(label="更新紀錄…", command=self.show_update_log)
        ttk.Button(top, text="儲存", command=self.save_current).pack(side="left", padx=2)
        ttk.Button(top, text="管理", command=self.open_manager).pack(side="left", padx=2)
        ttk.Button(top, text="設定", command=self.open_settings).pack(side="left", padx=2)
        more = ttk.Menubutton(top, text="更多 ▾"); more.pack(side="left", padx=2)
        mm = tk.Menu(more, tearoff=0); more["menu"] = mm
        mm.add_command(label="設定 Cookie 檔…", command=self.pick_cookie)
        mm.add_separator()
        mm.add_command(label="批次新增清單…", command=self.batch_add)
        mm.add_command(label="匯入清單…", command=self.import_saved)
        mm.add_command(label="匯出清單…", command=self.export_saved)
        mm.add_separator()
        mm.add_command(label="復原刪除（Ctrl+Z）", command=self.undo_delete)
        # 抓取完成後的「一鍵加入」提示列（平常隱藏）
        self.add_bar = ttk.Frame(self, padding=(8,0,8,4))
        self.add_text = tk.StringVar(value="")
        ttk.Label(self.add_bar, textvariable=self.add_text, foreground="#0b6b2e").pack(side="left")
        ttk.Button(self.add_bar, text="✕", width=3, command=self.hide_add_bar).pack(side="right", padx=2)
        ttk.Button(self.add_bar, text="編輯後加入…", command=lambda: self.quick_add(edit=True)).pack(side="right", padx=2)
        ttk.Button(self.add_bar, text="➕ 加入", command=self.quick_add).pack(side="right", padx=2)
        main = ttk.Frame(self, padding=(8,0,8,0)); main.pack(fill="both", expand=True); self.main_frame = main
        side = ttk.Frame(main, width=210); side.pack(side="left", fill="y", padx=(0,8)); side.pack_propagate(False)
        ttk.Label(side, text="儲存的清單", font=("", 10, "bold")).pack(anchor="w")
        self.saved_count = tk.StringVar(value=""); ttk.Label(side, textvariable=self.saved_count, foreground="gray").pack(anchor="w")
        self.group_cb = ttk.Combobox(side, textvariable=self.group_filter, state="readonly", values=["（全部）"])
        self.group_cb.pack(fill="x", pady=(2,0))
        self.group_cb.bind("<<ComboboxSelected>>", lambda e: self.on_group_change())
        self.saved_list = tk.Listbox(side, height=20, exportselection=False); self.saved_list.pack(fill="both", expand=True, pady=5)
        self.saved_list.bind("<ButtonRelease-1>", self.on_saved_click)
        self.saved_list.bind("<Double-1>", lambda e: self.load_saved_item(autoplay=True) if self.settings.get("dblclick_autoplay") else None)
        self.saved_list.bind("<Return>", lambda e: self.load_saved_item())
        self.saved_list.bind("<Delete>", lambda e: self.delete_saved())
        self.saved_list.bind("<F2>", lambda e: self.edit_saved())
        self.saved_list.bind("<Control-z>", lambda e: self.undo_delete())
        self.saved_list.bind("<Button-3>", self.on_saved_context)
        self.saved_menu = tk.Menu(self, tearoff=0)
        sf = ttk.Frame(side); sf.pack(fill="x")
        ttk.Button(sf, text="載入", command=lambda: self.load_saved_item()).pack(side="left", fill="x", expand=True, padx=1)
        ttk.Button(sf, text="新增", command=self.add_saved).pack(side="left", fill="x", expand=True, padx=1)
        sf2 = ttk.Frame(side); sf2.pack(fill="x", pady=3)
        ttk.Button(sf2, text="編輯", command=self.edit_saved).pack(side="left", fill="x", expand=True, padx=1)
        ttk.Button(sf2, text="刪除", command=self.delete_saved).pack(side="left", fill="x", expand=True, padx=1)
        ttk.Label(side, text="單擊 = 切換清單並抓取標題\n右鍵 = 更多操作｜Del 刪除｜F2 編輯\n⚠ = 上次抓取失敗", foreground="gray", wraplength=200).pack(anchor="w", pady=5)
        right = ttk.Frame(main); right.pack(side="left", fill="both", expand=True)
        # 搜尋列
        sbar = ttk.Frame(right); sbar.pack(fill="x", pady=(0,4))
        ttk.Label(sbar, text="搜尋：").pack(side="left")
        self.search_entry = ttk.Entry(sbar, textvariable=self.filter_text, width=26); self.search_entry.pack(side="left")
        self.search_entry.bind("<Escape>", lambda e: (self.filter_text.set(""), self.tree.focus_set()))
        self.search_entry.bind("<Return>", lambda e: (self.play_first_in_view(), "break")[1])
        ttk.Button(sbar, text="✕", width=3, command=lambda: self.filter_text.set("")).pack(side="left", padx=2)
        self.hide_played_var = tk.BooleanVar(value=bool(self.settings.get("hide_played")))
        ttk.Checkbutton(sbar, text="隱藏已聽過", variable=self.hide_played_var, command=self.on_hide_played).pack(side="left", padx=8)
        self.count_var = tk.StringVar(value=""); ttk.Label(sbar, textvariable=self.count_var, foreground="gray").pack(side="right")
        self.filter_text.trace_add("write", lambda *a: self._filter_changed())
        tf = ttk.Frame(right); tf.pack(fill="both", expand=True)
        cols = ("title","channel","length")
        self.tree = ttk.Treeview(tf, columns=cols, show="headings", selectmode="browse")
        self.col_names = {"title": "標題", "channel": "頻道", "length": "長度"}
        for c in cols: self.tree.heading(c, text=self.col_names[c], command=lambda c=c: self.sort_by(c))
        cw = self.settings.get("col_widths") or {}
        def _w(c, d):
            try: return max(40, int(cw.get(c, d)))
            except (TypeError, ValueError): return d
        self.tree.column("title", width=_w("title", 480)); self.tree.column("channel", width=_w("channel", 180)); self.tree.column("length", width=_w("length", 70), anchor="center")
        self.tree.tag_configure("playing", background="#d6ecff")
        self.tree.tag_configure("played", foreground="#8a8a8a")
        self.tree.tag_configure("excluded", foreground="#b0b0b0", background="#f4f4f4")
        self.tree.pack(side="left", fill="both", expand=True)
        sb = ttk.Scrollbar(tf, orient="vertical", command=self.tree.yview); sb.pack(side="right", fill="y")
        self.tree.configure(yscrollcommand=sb.set)
        self.tree.bind("<Double-1>", lambda e: self.play_selected())
        self.tree.bind("<Return>", lambda e: self.play_selected())
        self.tree.bind("<<TreeviewSelect>>", lambda e: self.on_select())
        self.tree.bind("<Button-3>", self.on_tree_context)
        self.tree.bind("<Motion>", self.on_tree_motion); self.tree.bind("<Leave>", lambda e: self.hide_tip())
        self.tree.bind("<ButtonPress>", lambda e: self.hide_tip())
        self.ctx_menu = tk.Menu(self, tearoff=0)
        prog = ttk.Frame(self, padding=(8,0,8,0)); prog.pack(fill="x")
        ttk.Label(prog, textvariable=self.time_label, width=18).pack(side="left")
        self.progress = ttk.Scale(prog, from_=0, to=100, variable=self.pos_var, orient="horizontal")
        self.progress.pack(side="left", fill="x", expand=True, padx=5)
        self.progress.bind("<ButtonPress-1>", lambda e: setattr(self,"seeking",True))
        self.progress.bind("<ButtonRelease-1>", lambda e: self.on_seek_release())
        ttk.Label(prog, text="拖動可快轉").pack(side="left", padx=5)
        ctrl = ttk.Frame(self, padding=8); ctrl.pack(fill="x")
        ttk.Button(ctrl, text="▶ 播放", command=self.play_selected).pack(side="left", padx=2)
        ttk.Button(ctrl, text="⏸ 暫停 / 繼續", command=self.toggle_pause).pack(side="left", padx=2)
        ttk.Button(ctrl, text="⏹ 停止", command=self.stop).pack(side="left", padx=2)
        ttk.Button(ctrl, text="⏮ 上一則", command=self.prev).pack(side="left", padx=2)
        ttk.Button(ctrl, text="⏭ 下一則", command=self.next).pack(side="left", padx=2)
        ttk.Button(ctrl, text="⏪ 15", width=5, command=lambda: self.seek_rel(-15)).pack(side="left", padx=(8,1))
        ttk.Button(ctrl, text="30 ⏩", width=5, command=lambda: self.seek_rel(30)).pack(side="left", padx=1)
        ttk.Label(ctrl, text="速度：").pack(side="left", padx=(12,2))
        cb_speed = ttk.Combobox(ctrl, textvariable=self.speed, values=["0.75","1.0","1.25","1.5","1.75","2.0"], width=6)
        cb_speed.pack(side="left")
        for ev in ("<<ComboboxSelected>>", "<Return>", "<FocusOut>"): cb_speed.bind(ev, lambda e: self.on_speed_change())
        ttk.Label(ctrl, text="音量：").pack(side="left", padx=(12,2))
        self.vol_scale = ttk.Scale(ctrl, from_=0, to=130, variable=self.volume, orient="horizontal", length=110, command=self.on_volume)
        self.vol_scale.pack(side="left")
        ttk.Label(ctrl, textvariable=self.vol_label, width=5).pack(side="left")
        self.mute_btn = ttk.Button(ctrl, text="🔊", width=3, command=self.toggle_mute); self.mute_btn.pack(side="left")
        self.update_mute_btn()
        mode = ttk.Frame(self, padding=(8,0,8,4)); mode.pack(fill="x")
        ttk.Label(mode, text="播放模式（三選一）：").pack(side="left")
        ttk.Radiobutton(mode, text="自動連續播放", variable=self.play_mode, value="sequential", command=self.on_mode_change).pack(side="left", padx=4)
        ttk.Radiobutton(mode, text="隨機播放目前清單", variable=self.play_mode, value="shuffle_current", command=self.on_mode_change).pack(side="left", padx=4)
        ttk.Radiobutton(mode, text="隨機播放所有清單", variable=self.play_mode, value="shuffle_all", command=self.on_mode_change).pack(side="left", padx=4)
        self.shuffle_info = tk.StringVar(value="隨機不重複：聽完一輪才重洗")
        ttk.Label(mode, textvariable=self.shuffle_info, foreground="gray").pack(side="left", padx=8)
        opt = ttk.Frame(self, padding=(8,0,8,0)); opt.pack(fill="x")
        ttk.Checkbutton(opt, text="關掉視窗也繼續播目前這一則（播完就停）", variable=self.keep_playing).pack(side="left")
        ttk.Button(opt, text="縮小到背景繼續播", command=self.minimize_to_bg).pack(side="right")
        sm = ttk.Menubutton(opt, text="😴 睡眠計時"); sm.pack(side="right", padx=8)
        menu = tk.Menu(sm, tearoff=0); sm["menu"] = menu
        menu.add_command(label="關閉計時", command=lambda: self.set_sleep(0))
        for m in (15, 30, 45, 60, 90): menu.add_command(label=f"{m} 分鐘後停止", command=lambda m=m: self.set_sleep(m))
        menu.add_command(label="這一則播完後停止", command=lambda: self.set_sleep(-1))
        ttk.Label(opt, textvariable=self.sleep_info, foreground="#c05000").pack(side="right")
        bottom = ttk.Frame(self, padding=(8,4,8,8)); bottom.pack(fill="x")
        ttk.Label(bottom, textvariable=self.status, wraplength=1000).pack(fill="x")
        self.upd_frame = ttk.Frame(bottom)      # 更新進度列（更新時才顯示）
        self.upd_text = tk.StringVar(value="")
        self.upd_bar = ttk.Progressbar(self.upd_frame, length=260, mode="determinate"); self.upd_bar.pack(side="left", padx=(0,8))
        ttk.Label(self.upd_frame, textvariable=self.upd_text).pack(side="left")
        ttk.Button(self.upd_frame, text="取消更新", command=self.cancel_update).pack(side="right")
        self.cfg_label = tk.StringVar(value=f"設定路徑：{CFG_DIR}，換電腦複製這個目錄就能帶走。")
        ttk.Label(bottom, textvariable=self.cfg_label, foreground="gray").pack(fill="x")
        ttk.Label(bottom, text="快捷鍵：F5=更新清單  空白=暫停  ←/→=後退15秒/快轉30秒  Ctrl+←/→=上/下一則  Ctrl+↑/↓=音量  M=靜音  Ctrl+F 或 / =搜尋", foreground="gray").pack(fill="x")
        # 按鈕不搶鍵盤焦點，空白鍵才不會同時觸發按鈕
        def _nofocus(w):
            for c in w.winfo_children():
                if isinstance(c, (ttk.Button, ttk.Radiobutton, ttk.Checkbutton, ttk.Menubutton)): c.configure(takefocus=False)
                _nofocus(c)
        _nofocus(self)
    # ---------- 快捷鍵 ----------
    def bind_shortcuts(self):
        def typing():
            w = self.focus_get()
            return isinstance(w, (tk.Entry, ttk.Entry, ttk.Combobox, tk.Text, tk.Listbox))
        def mk(fn, always=False):
            def h(e):
                if not always and typing(): return None
                fn(); return "break"
            return h
        b = self.bind_all
        b("<space>", mk(self.toggle_pause))
        b("<Left>", mk(lambda: self.seek_rel(-15)))
        b("<Right>", mk(lambda: self.seek_rel(30)))
        b("<Control-Left>", mk(self.prev, True)); b("<Control-Right>", mk(self.next, True))
        b("<Control-Up>", mk(lambda: self.bump_volume(5), True)); b("<Control-Down>", mk(lambda: self.bump_volume(-5), True))
        b("<Key-m>", mk(self.toggle_mute)); b("<Key-M>", mk(self.toggle_mute))
        b("<Control-f>", mk(self.focus_search, True)); b("<Key-slash>", mk(self.focus_search))
        b("<Control-s>", mk(lambda: self.quick_add() if self.pending_add else self.save_current(), True))
        b("<F5>", mk(lambda: self.refresh_current(True), True)); b("<Control-F5>", mk(lambda: self.refresh_current(False), True))
    def focus_search(self):
        self.search_entry.focus_set(); self.search_entry.select_range(0, tk.END)
    def play_first_in_view(self):
        if self.view: self.select_row(self.view[0]); self.play_index(self.view[0])

    def pick_cookie(self):
        p = filedialog.askopenfilename(title="選擇 cookies.txt", filetypes=[("Text","*.txt"),("All","*.*")])
        if p: self.cookie_file.set(p); self.set_pref("cookie_file", p); self.status.set(f"已設定 Cookie：{p}")
    def fmt_len(self, sec):
        if not sec: return ""
        sec=int(sec); return f"{sec//60}:{sec%60:02d}"
    def fmt_time(self, sec):
        if not sec or sec<0: return "00:00"
        sec=int(sec); h=sec//3600; m=(sec%3600)//60; s=sec%60
        return f"{h}:{m:02d}:{s:02d}" if h>0 else f"{m:02d}:{s:02d}"
    def ui(self, func, *args):
        """背景執行緒專用：把函式丟到主執行緒執行。"""
        self.ui_queue.put((func, args))
    def _drain_ui_queue(self):
        try:
            while True:
                func, args = self.ui_queue.get_nowait()
                try: func(*args)
                except Exception as e: print(f"[UI 回呼錯誤] {func}: {e}")
        except queue.Empty: pass
        try: self.after(100, self._drain_ui_queue)
        except tk.TclError: pass
    def run_ytdlp_playlist(self, url, cookies, end=None):
        """抓一份清單的 flat JSON（背景執行緒可用）。失敗時丟 RuntimeError，訊息含 yt-dlp 的錯誤摘要。"""
        if not url.lower().startswith(("http://", "https://")):
            raise RuntimeError("網址必須以 http:// 或 https:// 開頭")
        base = [YTDLP, "--flat-playlist", "-J", "--no-warnings"]
        if end: base += ["--playlist-end", str(int(end))]
        attempts = [["--cookies", cookies]] if cookies else [["--cookies-from-browser", "chrome"], []]
        err = ""
        for extra in attempts:
            try:
                r = subprocess.run(base + extra + ["--", url], capture_output=True, text=True, timeout=120)
            except FileNotFoundError:
                raise RuntimeError("找不到 yt-dlp，請先安裝")
            except subprocess.TimeoutExpired:
                err = "yt-dlp 逾時（120 秒）"; continue
            if r.returncode == 0 and r.stdout.strip():
                try: return json.loads(r.stdout)
                except ValueError as e: err = f"yt-dlp 輸出不是有效 JSON：{e}"; continue
            lines = (r.stderr or "").strip().splitlines()
            err = lines[-1] if lines else f"yt-dlp 結束碼 {r.returncode}"
        raise RuntimeError(err or "未知錯誤")
    def set_videos(self, videos):
        """替換目前清單，並讓 current_index / 選取列繼續指向同一則影片（找不到則為 -1）。"""
        cur = self.current_key()
        sel = vkey(self.videos[self.sel_index]) if 0 <= self.sel_index < len(self.videos) else None
        old_keys = set(self.video_index)
        self.videos = videos
        self.video_index = {}
        for i, v in enumerate(videos):
            k = vkey(v)
            if k and k not in self.video_index: self.video_index[k] = i
        self.current_index = self.video_index.get(cur, -1) if cur else -1
        self.sel_index = self.video_index.get(sel, -1) if sel else -1
        self.remap_queue(old_keys)
        self.refresh_list()
        if self.current_index < 0: self.active = False
        tgt = self.current_index if self.current_index >= 0 else self.sel_index
        if tgt >= 0: self.select_row(tgt)
    def fetch_thread(self, silent=False):
        url = self.url_entry.get().strip()
        if not url: return
        self.fetch_token += 1
        token = self.fetch_token
        self.status.set("抓取中，請稍候...")
        self.fetching_url = url
        self.hide_add_bar()
        threading.Thread(target=self.fetch, args=(url, token, self.cookie_file.get(), silent), daemon=True).start()
    def fetch(self, url, token, cookies, silent=False):
        """背景執行緒：只抓資料，不碰 Tk 物件與共用狀態。"""
        try:
            data = self.run_ytdlp_playlist(url, cookies)
            videos, skipped = parse_entries(data.get("entries"), url, bool(self.settings.get("skip_invalid", True)))
            if not videos and not skipped:
                raise RuntimeError("沒有抓到任何影片（清單是空的，或 yt-dlp 版本過舊）")
            self.ui(self._fetch_done, token, videos, data.get("title", ""), url, skipped)
        except Exception as ex:
            self.ui(self._fetch_failed, token, str(ex), silent)
    def _fetch_done(self, token, videos, title, url=None, skipped=0):
        if token != self.fetch_token: return      # 期間已有更新的抓取請求，這份結果已過期
        changed = url is not None and url != self.loaded_url
        if changed:
            # 換了一份清單：舊清單的播放歷史 / 佇列 / 搜尋 / 插播都不適用
            self.shuffle_history = []; self.shuffle_round = 1; self.shuffle_queue = []; self.play_next_keys = []
        if url is not None and url != "*all*": videos, _ = self.cache_store(url, videos, quick=False)
        self.set_videos(videos)
        if url is not None: self.loaded_url = url
        if changed and self.play_mode.get() in self.SHUFFLE_MODES: self.reset_shuffle_queue(exclude_current=True)
        self.status.set(f"抓到 {len(videos)} 則：{title}" + (f"（已略過 {skipped} 則已刪除 / 私人影片）" if skipped else ""))
        if self.pending_restore:
            last = self.pending_restore; self.pending_restore = None
            self.apply_restore(last)
        ent = self.find_saved_by_url(url) if url and url != "*all*" else None
        if ent is not None:
            ent["count"] = len(videos); ent["updated"] = int(time.time()); ent.pop("last_error", None)
            self.save_saved(); self.refresh_saved_list()
        if url and url != "*all*" and self.find_saved_by_url(url) is None:
            self.offer_add(url, title, len(videos))
        if self.autoplay_after_fetch:
            self.autoplay_after_fetch = False
            rp = self.resume_point
            if rp: self.play_index(rp[0], rp[1])
            elif self.view: self.play_index(self.view[0])
    def _fetch_failed(self, token, msg, silent=False):
        if token != self.fetch_token: return
        self.pending_restore = None; self.autoplay_after_fetch = False
        ent = self.find_saved_by_url(self.fetching_url)
        if ent is not None:
            ent["last_error"] = msg[:200]; self.save_saved(); self.refresh_saved_list()
        self.status.set(f"抓取失敗：{msg}")
        if not silent:
            messagebox.showerror("抓取失敗", f"{msg}\n\n請確認已安裝 yt-dlp，且網址正確。若是私人清單，請用 Cookie。")
    def apply_restore(self, last):
        idx = -1
        for i, v in enumerate(self.videos):
            if v.get("id") and v.get("id") == last.get("video_id"): idx = i; break
        if idx < 0 and last.get("video_url"):
            for i, v in enumerate(self.videos):
                if v.get("url") == last.get("video_url"): idx = i; break
        if idx < 0:
            self.status.set("上次那一則已經不在這份清單裡了"); return
        self.select_row(idx)
        self.current_index = idx; self.sel_index = idx
        pos = float(last.get("position") or 0)
        if self.settings.get("auto_resume_on_startup"):
            self.play_index(idx, start=pos)
            self.status.set(f"自動繼續播：{last.get('title','')}，從 {self.fmt_time(pos)} 繼續")
        else:
            self.resume_point = (idx, pos)
            self.duration_sec = self.videos[idx].get("duration") or 0
            self.pos_var.set(pos)
            self.time_label.set(f"{self.fmt_time(pos)} / {self.fmt_time(self.duration_sec)}")
            self.progress.configure(to=self.duration_sec if self.duration_sec else 100)
            self.status.set(f"已回到上次：{last.get('title','')}，停在 {self.fmt_time(pos)}，按播放從這裡繼續")
    def seek_to(self, pos):
        if self.player and self.player.poll() is None:
            self.mpv_cmd(["set_property","time-pos",float(pos)])
            self.pos_var.set(float(pos))
    def seek_rel(self, delta):
        if self.player and self.player.poll() is None:
            self.mpv_cmd(["seek", delta, "relative"])
            try: self.pos_var.set(max(0.0, float(self.pos_var.get()) + delta))
            except Exception: pass
            self.status.set(f"{'快轉' if delta > 0 else '後退'} {abs(delta)} 秒")
    # ---------- 清單顯示（搜尋 / 排序 / 已聽過 / 播放中標記）----------
    def row_tags(self, i):
        k = vkey(self.videos[i]); t = []
        if i == self.current_index and self.active: t.append("playing")
        if k in self.excluded: t.append("excluded")
        elif k in self.played: t.append("played")
        return tuple(t)
    def row_values(self, i):
        v = self.videos[i]
        k = vkey(v)
        mark = "▶ " if (i == self.current_index and self.active) else ("✕ " if k in self.excluded else ("🆕 " if k in self.new_keys else ""))
        return (mark + v["title"], v["channel"], self.fmt_len(v["duration"]))
    def update_row(self, i):
        iid = str(i)
        if i >= 0 and self.tree.exists(iid):
            self.tree.item(iid, values=self.row_values(i), tags=self.row_tags(i))
    def refresh_list(self):
        q = self.filter_text.get().strip().lower()
        hide = bool(self.settings.get("hide_played"))
        idxs = []
        for i, v in enumerate(self.videos):
            if hide and vkey(v) in self.played and i != self.current_index: continue
            if q and q not in v["title"].lower() and q not in (v["channel"] or "").lower(): continue
            idxs.append(i)
        if self.sort_col:
            if self.sort_col == "length": kf = lambda i: self.videos[i].get("duration") or 0
            else: kf = lambda i: (self.videos[i].get(self.sort_col) or "").lower()
            idxs.sort(key=kf, reverse=self.sort_rev)
        self.view = idxs
        self.tree.delete(*self.tree.get_children())
        for i in idxs: self.tree.insert("", "end", iid=str(i), values=self.row_values(i), tags=self.row_tags(i))
        for c, n in self.col_names.items():
            arrow = (" ▼" if self.sort_rev else " ▲") if c == self.sort_col else ""
            self.tree.heading(c, text=n + arrow)
        if self.sel_index in idxs: self.tree.selection_set(str(self.sel_index))
        total = len(self.videos)
        self.count_var.set(f"{len(idxs)} / {total} 則" if len(idxs) != total else f"共 {total} 則")
    def _filter_changed(self):
        if self._filter_job: self.after_cancel(self._filter_job)
        self._filter_job = self.after(200, self._apply_filter)
    def _apply_filter(self):
        self._filter_job = None; self.refresh_list()
    def on_hide_played(self):
        self.set_pref("hide_played", bool(self.hide_played_var.get())); self.refresh_list()
    def sort_by(self, col):
        if self.sort_col == col:
            if not self.sort_rev: self.sort_rev = True
            else: self.sort_col = None; self.sort_rev = False   # 第三下回到原本順序
        else: self.sort_col = col; self.sort_rev = False
        self.refresh_list()
    def select_row(self, i):
        iid = str(i)
        if i >= 0 and self.tree.exists(iid):
            self.tree.selection_set(iid); self.tree.see(iid); self.tree.focus(iid)
    def on_select(self):
        sel = self.tree.selection()
        if sel:
            try: self.sel_index = int(sel[0])
            except ValueError: pass
    # ---------- 右鍵選單 / 提示 ----------
    def on_tree_context(self, e):
        iid = self.tree.identify_row(e.y)
        if not iid: return
        self.tree.selection_set(iid); self.sel_index = int(iid)
        i = int(iid); k = vkey(self.videos[i]); m = self.ctx_menu
        m.delete(0, tk.END)
        m.add_command(label="▶ 播放", command=lambda: self.play_index(i))
        m.add_command(label="⏭ 下一首播放", command=lambda: self.queue_next(i))
        m.add_separator()
        m.add_command(label=("標記為未聽過" if k in self.played else "標記為已聽過"), command=lambda: self.toggle_played(i))
        m.add_command(label=("取消排除" if k in self.excluded else "不要再播這則（排除）"), command=lambda: self.toggle_excluded(i))
        m.add_separator()
        m.add_command(label="複製影片網址", command=lambda: self.copy_url(i))
        m.add_command(label="在瀏覽器開啟", command=lambda: webbrowser.open(self.videos[i]["url"]))
        try: m.tk_popup(e.x_root, e.y_root)
        finally: m.grab_release()
    def queue_next(self, i):
        k = vkey(self.videos[i]); self.play_next_keys.append(k)
        self.status.set(f"已排入下一首：{self.videos[i]['title']}（共 {len(self.play_next_keys)} 則插播）")
    def toggle_played(self, i):
        k = vkey(self.videos[i])
        if k in self.played: self.played.pop(k, None)
        else: self.played[k] = time.time()
        self.schedule_save_history(); self.update_row(i)
    def toggle_excluded(self, i):
        k = vkey(self.videos[i])
        if k in self.excluded: self.excluded.discard(k)
        else:
            self.excluded.add(k)
            if k in self.shuffle_queue: self.shuffle_queue.remove(k)
        self.schedule_save_history(); self.update_row(i)
    def mark_played(self, i):
        k = vkey(self.videos[i])
        if k and k not in self.played:
            self.played[k] = time.time(); self.schedule_save_history()
            if k in self.new_keys: self.new_keys.discard(k); self.schedule_save_cache()
            self.update_row(i)
    def copy_url(self, i):
        self.clipboard_clear(); self.clipboard_append(self.videos[i]["url"]); self.status.set("已複製影片網址")
    def on_tree_motion(self, e):
        iid = self.tree.identify_row(e.y)
        if iid == self._tip_row: return
        self.hide_tip(); self._tip_row = iid
        if iid and self.tree.identify_column(e.x) == "#1":
            self._tip_job = self.after(600, lambda: self.show_tip(iid, e.x_root, e.y_root))
    def show_tip(self, iid, x, y):
        self._tip_job = None
        try: v = self.videos[int(iid)]
        except (ValueError, IndexError): return
        self.hide_tip(keep_row=True)
        t = tk.Toplevel(self); t.wm_overrideredirect(True); t.wm_geometry(f"+{x+14}+{y+18}")
        tk.Label(t, text=f"{v['title']}\n{v['channel']}  {self.fmt_len(v['duration'])}", justify="left", background="#ffffe0", relief="solid", borderwidth=1, wraplength=520).pack()
        self._tip = t
    def hide_tip(self, keep_row=False):
        if self._tip_job: self.after_cancel(self._tip_job); self._tip_job = None
        if self._tip is not None:
            try: self._tip.destroy()
            except Exception: pass
            self._tip = None
        if not keep_row: self._tip_row = None
    # ---------- 音量 / 靜音 / 睡眠計時 ----------
    def on_volume(self, val=None):
        v = int(float(self.volume.get())); self.vol_label.set(f"{v}%")
        if self._vol_job: self.after_cancel(self._vol_job)
        self._vol_job = self.after(150, self._apply_volume)
    def _apply_volume(self):
        self._vol_job = None
        v = int(float(self.volume.get()))
        if self.player and self.player.poll() is None: self.mpv_cmd(["set_property", "volume", v])
        self.set_pref("volume", v)
    def bump_volume(self, d):
        self.volume.set(max(0, min(130, float(self.volume.get()) + d))); self.on_volume()
        self.status.set(f"音量：{int(self.volume.get())}%")
    def update_mute_btn(self):
        self.mute_btn.configure(text="🔇" if self.muted else "🔊")
    def toggle_mute(self):
        self.muted = not self.muted
        if self.player and self.player.poll() is None: self.mpv_cmd(["set_property", "mute", self.muted])
        self.set_pref("muted", self.muted); self.update_mute_btn()
        self.status.set("已靜音" if self.muted else "已取消靜音")
    def set_sleep(self, m):
        self.sleep_deadline = None; self.sleep_after_track = False
        if m > 0:
            self.sleep_deadline = time.time() + m * 60; self.status.set(f"睡眠計時：{m} 分鐘後停止播放")
        elif m < 0:
            self.sleep_after_track = True; self.status.set("睡眠計時：這一則播完後停止")
        else:
            self.sleep_info.set(""); self.status.set("已關閉睡眠計時")
        self.update_sleep_label()
    def update_sleep_label(self):
        if self.sleep_deadline:
            r = max(0, int(self.sleep_deadline - time.time())); self.sleep_info.set(f"將在 {r//60}:{r%60:02d} 後停止")
        elif self.sleep_after_track: self.sleep_info.set("播完這一則後停止")
        else: self.sleep_info.set("")
    def sleep_stop(self):
        self.sleep_deadline = None; self.sleep_after_track = False; self.sleep_info.set("")
        self.save_last_state(force=True)
        self.stop_player_only(); self.set_active(False)
        self.status.set("睡眠計時到了，已停止播放")
    def set_active(self, flag):
        old = self.current_index
        self.active = flag
        self.update_row(old)
        if not flag: self.title("YouTube Podcast")
    def mpv_cmd(self, cmd_list):
        """送指令給 mpv IPC，只接受 request_id 相符的回應（mpv 會穿插推送 event 行，必須略過）。"""
        self._req_id += 1
        rid = self._req_id
        s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        s.settimeout(0.5)
        try:
            s.connect(self.sock_path)
        except OSError:
            s.close(); return None
        try:
            s.sendall((json.dumps({"command": cmd_list, "request_id": rid}) + "\n").encode())
            buf = b""
            deadline = time.time() + 0.5
            while time.time() < deadline:
                try:
                    chunk = s.recv(4096)
                except OSError:
                    break
                if not chunk:
                    break
                buf += chunk
                while b"\n" in buf:
                    line, buf = buf.split(b"\n", 1)
                    try:
                        obj = json.loads(line.decode())
                    except ValueError:
                        continue
                    if obj.get("request_id") == rid:
                        return obj
        except OSError:
            pass
        finally:
            s.close()
        return None
    def on_seek_release(self):
        self.seeking=False
        if self.player and self.player.poll() is None:
            t=float(self.pos_var.get()); self.mpv_cmd(["set_property","time-pos",t]); self.status.set(f"已跳到 {self.fmt_time(t)}")
            self.save_last_state(force=True)
    def update_progress(self):
        if self.player and self.player.poll() is None and not self.seeking:
            r=self.mpv_cmd(["get_property","time-pos"]); d=self.mpv_cmd(["get_property","duration"])
            pos=0; dur=self.duration_sec
            if r and r.get("data") is not None: pos=float(r["data"])
            if d and d.get("data") is not None: dur=float(d["data"]); self.duration_sec=dur
            if dur>0:
                self.progress.configure(to=dur); self.pos_var.set(pos); self.time_label.set(f"{self.fmt_time(pos)} / {self.fmt_time(dur)}")
                self.save_last_state()
                if pos >= dur * 0.9 and 0 <= self.current_index < len(self.videos): self.mark_played(self.current_index)
        try: self.after(500,self.update_progress)
        except Exception: pass
    def play_selected(self):
        sel = self.tree.selection()
        idx = int(sel[0]) if sel else self.sel_index
        if not (0 <= idx < len(self.videos)) or str(idx) not in self.tree.get_children():
            if not self.view: return
            idx = self.view[0]; self.select_row(idx)
        alive = self.player is not None and self.player.poll() is None
        if alive and idx == self.current_index and self._paused:
            self.toggle_pause(); return          # 已暫停的同一則：按播放 = 繼續
        start = 0
        rp = self.resume_point
        if rp and rp[0] == idx: start = rp[1]   # 還原後第一次按播放：從上次位置繼續
        self.play_index(idx, start)
    def get_speed(self):
        """回傳合法的播放速度字串；輸入不合法時重設為 1.0，避免 mpv 因參數錯誤啟動失敗。"""
        try:
            sp = float(self.speed.get())
            if 0.1 <= sp <= 4.0: return f"{sp:g}"
        except ValueError: pass
        self.speed.set("1.0")
        return "1.0"
    def on_speed_change(self):
        sp = self.get_speed()
        self.set_pref("speed", sp)
        if self.player and self.player.poll() is None:
            self.mpv_cmd(["set_property","speed",float(sp)])
            self.status.set(f"播放速度：{sp}x")
    def play_index(self, idx, start=0, from_history=False):
        if idx<0 or idx>=len(self.videos): return
        old = self.current_index
        if 0 <= old < len(self.videos) and old != idx and not from_history:
            self.shuffle_history.append(vkey(self.videos[old])); del self.shuffle_history[:-200]
        v = self.videos[idx]; k = vkey(v)
        if k in self.shuffle_queue: self.shuffle_queue.remove(k)
        if k in self.new_keys: self.new_keys.discard(k); self.schedule_save_cache()
        self.stop_player_only()
        self.current_index = idx; self.sel_index = idx; self.active = True
        self.resume_point = None
        self.update_row(old); self.update_row(idx)
        token = self.play_token          # stop_player_only 已遞增；之後任何換歌/停止都會讓這個 token 過期
        self.select_row(idx)
        self.duration_sec=v.get("duration") or 0; self.pos_var.set(start)
        self.time_label.set(f"{self.fmt_time(start)} / {self.fmt_time(self.duration_sec)}")
        self.progress.configure(to=self.duration_sec if self.duration_sec else 100)
        self.status.set(f"播放中：{v['title']} - {v['channel']}")
        self.title(f"▶ {v['title']} - YouTube Podcast"); self.mini_title.set(v["title"])
        self.save_last_state(force=True)
        cookies = self.cookie_file.get()
        if cookies:
            threading.Thread(target=self.play_via_ytdlp,args=(v,token,start,cookies),daemon=True).start(); return
        self._start_mpv(v["url"], token, start)
    def _start_mpv(self, target, token, start=0):
        """啟動 mpv（必須在主執行緒呼叫）。token 已過期代表使用者在解析期間換歌或停止，直接放棄。"""
        if token != self.play_token: return
        try:
            if os.path.exists(self.sock_path): os.remove(self.sock_path)
        except OSError: pass
        cmd = ["mpv","--no-video",f"--speed={self.get_speed()}",f"--volume={int(float(self.volume.get()))}",f"--input-ipc-server={self.sock_path}","--really-quiet",
               f"--script-opts=ytdl_hook-ytdl_path={YTDLP}"]
        if self.muted: cmd.append("--mute=yes")
        mp = self.find_mpris() if self.settings.get("use_mpris") else ""
        if mp: cmd.append(f"--script={mp}")
        if start and start >= 1: cmd.append(f"--start={int(start)}")
        cmd += ["--", target]
        try:
            self.player = subprocess.Popen(cmd, start_new_session=True)
            self.player_started = time.time()
            self.after(15000, lambda t=token: self.prefetch_next() if t == self.play_token else None)
        except FileNotFoundError:
            self.set_active(False)
            messagebox.showerror("找不到 mpv","請先安裝 mpv：sudo apt install mpv")
    def resolve_audio(self, url, cookies):
        cmd=[YTDLP,"-f","bestaudio","-g","--no-warnings"]
        if cookies: cmd+=["--cookies",cookies]
        cmd+=["--",url]
        r=subprocess.run(cmd,capture_output=True,text=True,timeout=60)
        return r.stdout.strip().splitlines()[-1] if r.stdout.strip() else ""
    def prefetch_next(self):
        """預先解析下一則的音訊網址（只有帶 Cookie 的播放路徑才需要自己解析），切歌時就不用再等。"""
        cookies = self.cookie_file.get()
        if not cookies: return
        i = self.peek_next_index()
        if not (0 <= i < len(self.videos)): return
        v = self.videos[i]; k = vkey(v)
        hit = self.url_cache.get(k)
        if k in self.prefetching or (hit and time.time() - hit[1] < 1200): return
        self.prefetching.add(k)
        def work():
            try: u = self.resolve_audio(v["url"], cookies)
            except Exception: u = ""
            self.ui(self._prefetched, k, u)
        threading.Thread(target=work, daemon=True).start()
    def _prefetched(self, k, u):
        self.prefetching.discard(k)
        if u: self.url_cache[k] = (u, time.time())
        if len(self.url_cache) > 20:
            for kk in sorted(self.url_cache, key=lambda x: self.url_cache[x][1])[:-20]: self.url_cache.pop(kk, None)
    def play_via_ytdlp(self, v, token, start=0, cookies=""):
        try:
            hit = self.url_cache.get(vkey(v))
            if hit and time.time() - hit[1] < 1200: audio_url = hit[0]
            else: audio_url = self.resolve_audio(v["url"], cookies)
            if token != self.play_token: return      # 解析期間使用者已換歌或停止
            if not audio_url:
                self.ui(self.status.set, "抓不到音訊網址，可能是會員 / 地區限制"); self.ui(self.set_active, False); return
            self.ui(self._start_mpv, audio_url, token, start)
        except Exception as ex:
            if token == self.play_token: self.ui(self.status.set, f"播放失敗：{ex}"); self.ui(self.set_active, False)
    def toggle_pause(self):
        if self.player and self.player.poll() is None:
            self.mpv_cmd(["cycle","pause"])
            r=self.mpv_cmd(["get_property","pause"])
            self._paused = bool(r.get("data")) if r else not self._paused
            self.status.set("已暫停" if self._paused else "繼續播放")
            self.save_last_state(force=True)
    def stop_player_only(self):
        self.play_token += 1          # 使進行中的背景解析失效
        if self.player:
            p = self.player
            try:
                p.terminate()
                p.wait(timeout=1.5)   # 等舊 mpv 真的結束，避免和新 mpv 搶同一個 socket
            except subprocess.TimeoutExpired:
                try: p.kill()
                except Exception: pass
            except Exception: pass
            self.player=None
        self._paused=False
    def stop(self):
        self.save_last_state(force=True)
        self.stop_player_only(); self.set_active(False)
        self.pos_var.set(0); self.time_label.set(f"00:00 / {self.fmt_time(self.duration_sec)}"); self.status.set("已停止")
    def prev(self):
        alive = self.player is not None and self.player.poll() is None
        try: pos = float(self.pos_var.get())
        except Exception: pos = 0
        if alive and pos > 5:
            self.seek_to(0); self.status.set("回到這一則開頭（5 秒內再按一次才會到上一則）"); return
        if self.play_mode.get() in self.SHUFFLE_MODES:
            while self.shuffle_history:
                k = self.shuffle_history.pop()
                if k in self.video_index:
                    ck = self.current_key()
                    if ck and ck not in self.shuffle_queue: self.shuffle_queue.insert(0, ck)
                    self.play_index(self.video_index[k], from_history=True); return
            self.status.set("沒有更早的播放紀錄了"); return
        cur = self.current_index
        if cur in self.view:
            p = self.view.index(cur)
            if p > 0: self.play_index(self.view[p - 1])
        elif cur > 0: self.play_index(cur - 1)
    def next(self):
        mode = self.play_mode.get()
        if mode == "shuffle_all" and not self.videos and not self.fetching_all:
            self.fetch_all_thread(); self.status.set("正在合併所有清單，請等一下再按下一則…"); return
        idx = self.choose_next()
        if idx >= 0: self.play_index(idx)
        else: self.status.set("沒有下一則了")
    def check_player(self):
        if self.sleep_deadline or self.sleep_after_track: self.update_sleep_label()
        if self.sleep_deadline and time.time() >= self.sleep_deadline:
            self.sleep_stop()
        elif self.player and self.player.poll() is not None:
            rc = self.player.returncode
            quick_fail = rc != 0 and (time.time() - self.player_started) < 10
            self.fail_count = self.fail_count + 1 if quick_fail else 0
            self.player=None
            if rc == 0 and 0 <= self.current_index < len(self.videos): self.mark_played(self.current_index)
            if self.sleep_after_track and not quick_fail:
                self.sleep_stop()
            elif self.fail_count >= 3:
                self.fail_count = 0; self.set_active(False)
                self.status.set("連續 3 則播放失敗，已停止自動切換（請檢查網路 / yt-dlp / Cookie / 速度設定）")
            else:
                idx = self.choose_next()
                if idx >= 0: self.play_index(idx)
                else: self.set_active(False); self.status.set("播放結束")
        try: self.after(1000,self.check_player)
        except Exception: pass
    def minimize_to_bg(self):
        if self.mini and self.mini.winfo_exists(): self.mini.lift(); return
        self.withdraw()
        self.mini=tk.Toplevel(); self.mini.title("YouTube Podcast - 背景播放中"); self.mini.geometry("420x120")
        try: self.mini.attributes("-topmost", True)
        except tk.TclError: pass
        if 0<=self.current_index<len(self.videos): self.mini_title.set(self.videos[self.current_index]["title"])
        else: self.mini_title.set("未播放")
        ttk.Label(self.mini,textvariable=self.mini_title,wraplength=400).pack(pady=5)
        f=ttk.Frame(self.mini); f.pack()
        ttk.Button(f,text="上一則",command=self.prev).pack(side="left",padx=3)
        ttk.Button(f,text="暫停 / 繼續",command=self.toggle_pause).pack(side="left",padx=3)
        ttk.Button(f,text="下一則",command=self.next).pack(side="left",padx=3)
        ttk.Button(f,text="停止",command=self.stop).pack(side="left",padx=3)
        ttk.Button(f,text="回到主視窗",command=self.restore_main).pack(side="left",padx=3)
        ttk.Label(self.mini,textvariable=self.time_label,foreground="gray").pack()
        self.mini.protocol("WM_DELETE_WINDOW", self.restore_main)
    def restore_main(self):
        if self.mini:
            try: self.mini.destroy()
            except Exception: pass
            self.mini=None
        self.deiconify(); self.lift()
    def on_close(self):
        playing = self.player is not None and self.player.poll() is None
        try: self.save_last_state(force=True)
        except Exception: pass
        try:
            self.settings["geometry"] = self.geometry()
            self.settings["col_widths"] = {c: int(self.tree.column(c, "width")) for c in ("title","channel","length")}
            self.save_settings()
            if self._hist_job: self.after_cancel(self._hist_job)
            self.save_history(); self.save_cache()
        except Exception: pass
        if not playing: self.destroy(); return
        if self.keep_playing.get():
            try: self.player=None
            except Exception: pass
            messagebox.showinfo("繼續播放","視窗已關閉，mpv 會繼續播完目前這一則，播完就停。\n要提早停，請在終端機打：pkill mpv")
            self.destroy(); return
        else:
            self.stop_player_only(); self.destroy(); return

def main():
    App().mainloop()


if __name__ == "__main__":
    main()
