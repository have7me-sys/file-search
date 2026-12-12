"""파일검색.exe v1.2 — 다크 모던 디자인 (Tkinter, 설치 없음)
실행: python file_search.py
빌드: pyinstaller --onefile --noconsole --name 파일검색 file_search.py

차별점 (Everything이 못 하는 것):
- 초성 검색 (ㅍㅇㄱㅅ → 파일검색), 설치 없음·관리자 권한 없음
- OneDrive 로컬 플레이스홀더 + 온라인 전용 배지, 2단계 Graph 클라우드 검색 자리
- 한국 사무실 UX: 발표/문서/표·데이터 필터, 오늘 수정·큰 파일 바로 찾기
- 연결 상태 한눈에: 폴더·인덱스·OneDrive 상태를 상단 바에 표시

v1.2 디자인:
- 다크 테마 + 종류별 아이콘 + 이름/경로/크기/날짜 컬럼 표 (Everything식)
- 오른쪽 미리보기: 텍스트 첫 줄, 사진·문서 정보
- 빠른 필터 칩: 오늘 수정 / 이번 주 / 큰 파일(10MB+)
"""
import datetime
import json
import os
import subprocess
import sys
import time
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

sys.path.insert(0, str(Path(__file__).parent))
from search_core import Index  # noqa: E402

SETTINGS_PATH = Path(__file__).parent / "settings.json"
PRO_FEATURES = ["OneDrive 클라우드 전체 검색 (Graph 로그인)", "네트워크 드라이브 검색", "고급 필터"]

KIND_FILTERS = {
    "전체": None,
    "📊 발표": {".pptx", ".ppt"},
    "📄 문서": {".docx", ".doc", ".pdf", ".txt"},
    "📈 표·데이터": {".xlsx", ".xls", ".csv"},
    "🖼️ 사진": {".jpg", ".jpeg", ".png", ".gif", ".webp"},
    "🎬 동영상": {".mp4", ".mov", ".avi", ".mkv"},
}
ICONS = {".pptx": "📊", ".ppt": "📊", ".docx": "📄", ".doc": "📄", ".pdf": "📄",
         ".txt": "📝", ".xlsx": "📈", ".xls": "📈", ".csv": "📈",
         ".jpg": "🖼️", ".jpeg": "🖼️", ".png": "🖼️", ".gif": "🖼️", ".webp": "🖼️",
         ".mp4": "🎬", ".mov": "🎬", ".avi": "🎬", ".mkv": "🎬",
         ".zip": "📦", ".exe": "⚙️"}

BG, PANEL, FG, MUTED, ACCENT = "#1e1e1e", "#252526", "#e8e8e8", "#9a9a9a", "#4da3ff"

try:
    from tkinterdnd2 import DND_FILES, TkinterDnD  # type: ignore
    BaseTk = TkinterDnD.Tk
    HAS_DND = True
except Exception:
    BaseTk = tk.Tk
    HAS_DND = False


def load_settings():
    try:
        s = json.loads(SETTINGS_PATH.read_text(encoding="utf-8"))
        for k in ("roots", "recent", "favorites"):
            s.setdefault(k, [])
        return s
    except (OSError, ValueError):
        return {"roots": [], "recent": [], "favorites": []}


def save_settings(s):
    try:
        SETTINGS_PATH.write_text(json.dumps(s, ensure_ascii=False, indent=2), encoding="utf-8")
    except OSError:
        pass


def fmt_size(n):
    for u in ("B", "KB", "MB", "GB"):
        if n < 1024:
            return f"{n:.0f}{u}" if u == "B" else f"{n:.1f}{u}"
        n /= 1024
    return f"{n:.1f}TB"


def onedrive_status(roots):
    """로컬 OneDrive 폴더가 검색 대상에 있는지, 온라인 전용 파일이 몇 개인지."""
    od_roots = [r for r in roots if "onedrive" in r.lower()]
    return od_roots


class App(BaseTk):
    def __init__(self):
        super().__init__()
        self.title("파일검색")
        self.geometry("1080x620")
        self.configure(bg=BG)
        self.settings = load_settings()
        for f in self.settings["favorites"]:
            if f not in self.settings["roots"]:
                self.settings["roots"].append(f)
        self.index = Index()
        self.index.load()
        self._hits = []
        self.quick = None  # None | today | week | big
        self._build_ui()
        self._refresh_results()
        self._update_status()

    def _style(self):
        st = ttk.Style(self)
        try:
            st.theme_use("clam")
        except tk.TclError:
            pass
        st.configure("Treeview", background=PANEL, foreground=FG, fieldbackground=PANEL,
                     rowheight=26, font=("", 11))
        st.configure("Treeview.Heading", background="#333333", foreground=FG, font=("", 10, "bold"))
        st.map("Treeview", background=[("selected", "#264f78")])
        st.configure("TCombobox", fieldbackground=PANEL, background=PANEL, foreground=FG)

    def _build_ui(self):
        self._style()
        # ── 연결 상태 바 (한눈에) ──
        status_bar = tk.Frame(self, bg="#252526")
        status_bar.pack(fill="x", padx=0, pady=0)
        self.conn_label = tk.Label(status_bar, bg="#252526", fg=FG, font=("", 10), anchor="w")
        self.conn_label.pack(side="left", padx=10, pady=6)
        tk.Button(status_bar, text="OneDrive 연결", bg="#333333", fg=FG,
                  command=self.onedrive_connect).pack(side="right", padx=10)

        # ── 검색 행 ──
        search_row = tk.Frame(self, bg=BG)
        search_row.pack(fill="x", padx=10, pady=10)
        tk.Label(search_row, text="🔍", bg=BG, fg=FG, font=("", 14)).pack(side="left")
        self.query_var = tk.StringVar()
        self.query_var.trace_add("write", lambda *_: self._refresh_results())
        self.entry = ttk.Combobox(search_row, textvariable=self.query_var, font=("", 13),
                                  values=self.settings["recent"])
        self.entry.pack(side="left", fill="x", expand=True, padx=6)
        self.entry.focus_set()
        self.entry.bind("<Return>", lambda e: self.open_selected_or_first())
        self.entry.bind("<Escape>", lambda e: self.query_var.set(""))
        self.bind("<Control-f>", lambda e: self.entry.focus_set())
        self.kind_var = tk.StringVar(value="전체")
        tk.OptionMenu(search_row, self.kind_var, *KIND_FILTERS.keys(),
                      command=lambda *_: self._refresh_results()).pack(side="left")

        # ── 빠른 필터 칩 (회사에서 자주 쓰는 것) ──
        chip_row = tk.Frame(self, bg=BG)
        chip_row.pack(fill="x", padx=10, pady=(0, 8))
        for label, key in [("오늘 수정", "today"), ("이번 주", "week"), ("큰 파일 10MB+", "big")]:
            tk.Button(chip_row, text=label, bg="#333333", fg=FG,
                      command=lambda k=key: self._toggle_quick(k)).pack(side="left", padx=(0, 6))
        tk.Button(chip_row, text="폴더 추가", bg="#333333", fg=FG,
                  command=self.add_folder).pack(side="left", padx=(0, 6))
        tk.Button(chip_row, text="★ 즐겨찾기", bg="#333333", fg=FG,
                  command=self.toggle_favorite).pack(side="left", padx=(0, 6))
        tk.Button(chip_row, text="폴더 삭제", bg="#333333", fg=FG,
                  command=self.remove_root).pack(side="left")
        tk.Label(chip_row, text="폴더를 여기로 드래그하세요", bg=BG, fg=MUTED).pack(side="left", padx=10)

        # ── 폴더 목록 + 결과 표 + 미리보기 ──
        mid = tk.Frame(self, bg=BG)
        mid.pack(fill="both", expand=True, padx=10)
        self.root_list = tk.Listbox(mid, height=3, bg=PANEL, fg=FG, font=("", 10),
                                    selectbackground="#264f78")
        self.root_list.pack(fill="x", pady=(0, 8))
        self._refresh_root_list()

        body = tk.Frame(mid, bg=BG)
        body.pack(fill="both", expand=True)
        cols = ("name", "path", "size", "date")
        self.tree = ttk.Treeview(body, columns=cols, show="headings")
        for c, w, t in [("name", 260, "이름"), ("path", 420, "위치"),
                        ("size", 80, "크기"), ("date", 130, "수정일")]:
            self.tree.heading(c, text=t, command=lambda cc=c: self._sort(cc))
            self.tree.column(c, width=w)
        self.tree.pack(side="left", fill="both", expand=True)
        self.tree.bind("<Double-Button-1>", lambda e: self.open_selected())
        self.tree.bind("<Button-3>", self._show_menu)
        self.tree.bind("<<TreeviewSelect>>", lambda e: self._show_preview())
        sb = ttk.Scrollbar(body, orient="vertical", command=self.tree.yview)
        sb.pack(side="left", fill="y")
        self.tree.configure(yscrollcommand=sb.set)

        preview = tk.Frame(body, bg=PANEL, width=260)
        preview.pack(side="left", fill="y", padx=(8, 0))
        tk.Label(preview, text="미리보기", bg=PANEL, fg=FG, font=("", 11, "bold")).pack(anchor="w", padx=8, pady=8)
        self.preview_text = tk.Text(preview, bg=PANEL, fg=FG, font=("", 10), wrap="word",
                                    borderwidth=0, height=20, width=32)
        self.preview_text.pack(fill="both", expand=True, padx=8, pady=(0, 8))

        btn_row = tk.Frame(self, bg=BG)
        btn_row.pack(fill="x", padx=10, pady=8)
        tk.Button(btn_row, text="열기", bg="#333333", fg=FG, command=self.open_selected_or_first).pack(side="left")
        tk.Button(btn_row, text="위치 열기", bg="#333333", fg=FG, command=self.open_location).pack(side="left", padx=4)
        tk.Button(btn_row, text="경로 복사", bg="#333333", fg=FG, command=self.copy_path).pack(side="left")

        self.status = tk.Label(self, text="", bg=BG, fg=MUTED, anchor="w")
        self.status.pack(fill="x", padx=10, pady=(0, 8))

        if HAS_DND:
            self.drop_target_register(DND_FILES)
            self.dnd_bind("<<Drop>>", lambda e: self._on_drop(e.data))

    def _update_status(self):
        n_roots = len(self.settings["roots"])
        n_files = len(self.index.files)
        od = onedrive_status(self.settings["roots"])
        od_txt = f"☁️ OneDrive {len(od)}개 폴더" if od else "☁️ OneDrive 미연결"
        online = sum(1 for f in self.index.files if f.get("online_only"))
        self.conn_label.config(
            text=f"● 폴더 {n_roots}개  ● 파일 {n_files:,}개  ● {od_txt}"
                 f"{f' (온라인 전용 {online}개)' if online else ''}  ● 초성 검색 가능")

    def onedrive_connect(self):
        od = onedrive_status(self.settings["roots"])
        if od:
            messagebox.showinfo("OneDrive", "이미 연결돼 있어요.\n" + "\n".join(od) +
                                "\n\n2단계(클라우드 전체 검색, Graph 로그인)는 Pro 기능으로 준비 중이에요.")
            return
        home = Path.home() / "OneDrive"
        if home.is_dir():
            self.add_roots([str(home)])
            messagebox.showinfo("OneDrive", f"로컬 OneDrive 폴더를 추가했어요.\n{home}")
        else:
            d = filedialog.askdirectory(title="OneDrive 폴더를 선택해주세요")
            if d:
                self.add_roots([d])

    def _toggle_quick(self, key):
        self.quick = None if self.quick == key else key
        self._refresh_results()

    def _sort(self, col):
        reverse = getattr(self, "_sort_rev", False)
        key = {"name": lambda h: h["name"].lower(), "path": lambda h: h["path"].lower(),
               "size": lambda h: h.get("size", 0), "date": lambda h: h.get("mtime", 0)}[col]
        self._hits.sort(key=key, reverse=reverse)
        self._sort_rev = not reverse
        self._render()

    def _on_drop(self, data):
        parts = [p.strip("{}") for p in data.replace("} {", "}\x00{").split("\x00")]
        roots = []
        for p in parts:
            if os.path.isdir(p):
                roots.append(p)
            elif os.path.isfile(p):
                roots.append(str(Path(p).parent))
        self.add_roots(roots)

    def _refresh_root_list(self):
        self.root_list.delete(0, tk.END)
        for r in self.settings["roots"]:
            star = "★ " if r in self.settings["favorites"] else ""
            self.root_list.insert(tk.END, f"{star}{r}")

    def add_folder(self):
        d = filedialog.askdirectory()
        if d:
            self.add_roots([d])

    def remove_root(self):
        sel = self.root_list.curselection()
        if not sel:
            return
        r = self.settings["roots"].pop(sel[0])
        if r in self.settings["favorites"]:
            self.settings["favorites"].remove(r)
        save_settings(self.settings)
        self._refresh_root_list()
        self.rebuild_index()

    def toggle_favorite(self):
        sel = self.root_list.curselection()
        if not sel:
            messagebox.showinfo("즐겨찾기", "폴더 목록에서 폴더를 먼저 선택해주세요.")
            return
        r = self.settings["roots"][sel[0]]
        if r in self.settings["favorites"]:
            self.settings["favorites"].remove(r)
        else:
            self.settings["favorites"].append(r)
        save_settings(self.settings)
        self._refresh_root_list()

    def add_roots(self, roots):
        roots = [r for r in roots if os.path.isdir(r)]
        if not roots:
            return
        for r in roots:
            if r not in self.settings["roots"]:
                self.settings["roots"].append(r)
        save_settings(self.settings)
        self._refresh_root_list()
        self.rebuild_index()

    def rebuild_index(self):
        self.status.config(text="인덱싱 중…")
        self.update_idletasks()
        n = self.index.build(self.settings["roots"])
        self.status.config(text=f"파일 {n}개 인덱싱 완료")
        self._update_status()
        self._refresh_results()

    def _refresh_results(self):
        q = self.query_var.get()
        hits = self.index.search(q, 500)
        exts = KIND_FILTERS.get(self.kind_var.get())
        if exts:
            hits = [h for h in hits if Path(h["name"]).suffix.lower() in exts]
        now = time.time()
        if self.quick == "today":
            hits = [h for h in hits if now - h.get("mtime", 0) < 86400]
        elif self.quick == "week":
            hits = [h for h in hits if now - h.get("mtime", 0) < 7 * 86400]
        elif self.quick == "big":
            hits = [h for h in hits if h.get("size", 0) >= 10 * 1024 * 1024]
        self._hits = hits[:200]
        self._render()
        if q and q not in self.settings["recent"]:
            self.settings["recent"] = ([q] + self.settings["recent"])[:10]
            save_settings(self.settings)
            self.entry["values"] = self.settings["recent"]
        self.status.config(text=f"{len(self._hits)}건" + (f" — '{q}'" if q else ""))

    def _render(self):
        for item in self.tree.get_children():
            self.tree.delete(item)
        for h in self._hits:
            icon = ICONS.get(Path(h["name"]).suffix.lower(), "📁" if Path(h["path"]).is_dir() else "📄")
            badge = " [온라인 전용]" if h.get("online_only") else ""
            date = datetime.datetime.fromtimestamp(h.get("mtime", 0)).strftime("%Y-%m-%d %H:%M") if h.get("mtime") else ""
            self.tree.insert("", "end", values=(f"{icon} {h['name']}{badge}", h["path"],
                                                fmt_size(h.get("size", 0)), date))

    def _selected_path(self):
        sel = self.tree.selection()
        if not sel:
            return None
        idx = self.tree.index(sel[0])
        return self._hits[idx]["path"] if idx < len(self._hits) else None

    def _show_preview(self):
        path = self._selected_path()
        self.preview_text.delete("1.0", tk.END)
        if not path:
            return
        p = Path(path)
        info = f"{p.name}\n\n크기: {fmt_size(p.stat().st_size) if p.exists() else '-'}\n위치: {p.parent}\n"
        if p.suffix.lower() in (".txt", ".csv", ".md", ".log"):
            try:
                info += "\n" + p.read_text(encoding="utf-8", errors="ignore")[:800]
            except OSError:
                pass
        elif p.suffix.lower() in (".jpg", ".jpeg", ".png"):
            info += "\n사진 파일이에요. 더블클릭하면 열려요."
        self.preview_text.insert("1.0", info)

    def open_selected_or_first(self):
        if not self._selected_path() and self._hits:
            first = self.tree.get_children()
            if first:
                self.tree.selection_set(first[0])
        self.open_selected()

    def open_selected(self):
        path = self._selected_path()
        if not path:
            return
        try:
            if os.name == "nt":
                os.startfile(path)  # noqa: S606
            elif sys.platform == "darwin":
                subprocess.run(["open", path], check=False)
            else:
                subprocess.run(["xdg-open", path], check=False)
        except OSError as e:
            messagebox.showerror("열기 실패", str(e))

    def open_location(self):
        path = self._selected_path()
        if not path:
            return
        try:
            if os.name == "nt":
                subprocess.run(["explorer", "/select,", path], check=False)
            elif sys.platform == "darwin":
                subprocess.run(["open", "-R", path], check=False)
            else:
                subprocess.run(["xdg-open", str(Path(path).parent)], check=False)
        except OSError as e:
            messagebox.showerror("위치 열기 실패", str(e))

    def copy_path(self):
        path = self._selected_path()
        if not path:
            return
        self.clipboard_clear()
        self.clipboard_append(path)
        self.status.config(text="경로를 복사했어요: " + path)

    def _show_menu(self, event):
        row = self.tree.identify_row(event.y)
        if row:
            self.tree.selection_set(row)
        menu = tk.Menu(self, tearoff=0)
        menu.add_command(label="열기", command=self.open_selected)
        menu.add_command(label="위치 열기", command=self.open_location)
        menu.add_command(label="경로 복사", command=self.copy_path)
        menu.tk_popup(event.x_root, event.y_root)


if __name__ == "__main__":
    App().mainloop()
