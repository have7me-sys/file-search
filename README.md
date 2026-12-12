# 파일검색.exe v1 (새로 만들기)

설치 없음, 오프라인, AI 없음. 스펙: `~/workspace/file-search-spec.md`

## 파일
- `search_core.py` — 인덱싱, 초성 검색, OneDrive 온라인 전용 판별
- `file_search.py` — Tkinter GUI (폴더 추가, 타이핑 즉시 검색, 더블클릭 열기)

## v1 기능
1. 폴더 지정 (드래그앤드롭은 tkinterdnd2 설치 시 활성화)
2. 최근 검색어 저장 (settings.json, 최대 10개)
3. 더블클릭 → 바로 열기 + 파일 위치 표시
4. OneDrive 온라인 전용 배지 (Windows reparse point 판별)
5. Pro 자리만 확보 — 실제 판매 없음 (확산 뒤에 붙임)

## 실행 (Windows)
```
python file_search.py
```

## exe 빌드 (Windows, PyInstaller)
```
pip install pyinstaller tkinterdnd2
pyinstaller --onefile --noconsole --name 파일검색 file_search.py
```
빌드된 `dist/파일검색.exe` 하나만 복사하면 실행된다. 관리자 권한 불필요.

## 테스트한 것 (2026-12-12, Linux)
- 초성 검색: `ㅍㅇㄱㅅ` → `파일검색.exe`, `ㅎㅇㅌㅇ` → `헤어타이.mp4` 확인
- 인덱싱/검색 동작 확인, `py_compile` 통과
- GUI는 Windows에서 태헌이 직접 확인해야 한다 (이 컴퓨터는 Linux라 exe 실행 테스트 불가)
