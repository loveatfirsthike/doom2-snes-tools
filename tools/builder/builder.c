/* Doom II SNES Builder: the window. Drop files on it, press Build. The work is done by builder.py (see there for the
   lines it sends). Build: tools/builder/package.py. License: GNU GPL v3. */
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <commctrl.h>
#include <commdlg.h>
#include <shellapi.h>
#include <wchar.h>
#include <stdlib.h>
#include "moddb.h"

#define WM_LINE (WM_APP + 1)            /* lParam: a line of text from builder.py, to be freed */
#define WM_OVER (WM_APP + 2)
enum { ID_CHOOSE = 100, ID_ENGINE, ID_EP1, ID_EP2, ID_EP3, ID_BUILD, ID_OPEN, ID_PSX, ID_FIRST };

static HWND win, mark[3], text[3], ep[3], bar, line, note, bChoose, bEngine, bPsx, bBuild, bOpen;
static HFONT font, bold, big;
static HANDLE job, proc;
static WCHAR root[MAX_PATH * 2];
static int have[3], dpi = 96, busy, failed;     /* have: 0 no, 1 warn, 2 ok */
static COLORREF colour[3] = {RGB(190, 40, 30), RGB(190, 120, 0), RGB(20, 130, 50)};
static const WCHAR *TITLE = L"Doom II SNES Builder";

static int px(int v) { return MulDiv(v, dpi, 96); }

static void refresh(void)
{
    int i, any = 0;
    for (i = 0; i < 3; i++) {
        SetWindowText(mark[i], have[i] == 2 ? L"\x2714" : have[i] == 1 ? L"!" : L"\x2716");
        InvalidateRect(mark[i], 0, TRUE);
        int can = !busy && have[0] && have[2] && (i == 0 || have[1]);
        if (!can && !busy) SendMessage(ep[i], BM_SETCHECK, BST_UNCHECKED, 0);
        EnableWindow(ep[i], can);
        any |= SendMessage(ep[i], BM_GETCHECK, 0, 0) == BST_CHECKED;
    }
    EnableWindow(bChoose, !busy);
    EnableWindow(bEngine, !busy && have[2] != 2);
    EnableWindow(bPsx, !busy && have[1] != 2);
    EnableWindow(bBuild, !busy && any);
}

static DWORD WINAPI reader(void *pipe)
{
    char buf[4096]; DWORD n; static char l[8192]; int k = 0; DWORD i;
    while (ReadFile(pipe, buf, sizeof buf, &n, 0) && n)
        for (i = 0; i < n; i++) {
            if (buf[i] == '\n' || k == sizeof l - 1) {
                int len = MultiByteToWideChar(CP_UTF8, 0, l, k, 0, 0);
                WCHAR *w = calloc(len + 1, sizeof *w);
                MultiByteToWideChar(CP_UTF8, 0, l, k, w, len);
                PostMessage(win, WM_LINE, 0, (LPARAM)w);
                k = 0;
            } else if (buf[i] != '\r') l[k++] = buf[i];
        }
    CloseHandle(pipe);
    WaitForSingleObject(proc, INFINITE);
    PostMessage(win, WM_OVER, 0, 0);
    return 0;
}

static void run(const WCHAR *args)
{
    static WCHAR cmd[32000];
    SECURITY_ATTRIBUTES sa = {sizeof sa, 0, TRUE};
    HANDLE r, w, nul;
    STARTUPINFO si = {sizeof si};
    PROCESS_INFORMATION pi;
    if (busy) return;
    _snwprintf(cmd, 31999, L"\"%ls\\python\\python.exe\" -E -s -P -B \"%ls\\tools\\builder\\builder.py\" %ls", root, root, args);
    CreatePipe(&r, &w, &sa, 0);
    SetHandleInformation(r, HANDLE_FLAG_INHERIT, 0);
    nul = CreateFile(L"NUL", GENERIC_READ, FILE_SHARE_READ | FILE_SHARE_WRITE, &sa, OPEN_EXISTING, 0, 0);
    si.dwFlags = STARTF_USESTDHANDLES; si.hStdInput = nul; si.hStdOutput = si.hStdError = w;
    if (!CreateProcess(0, cmd, 0, 0, TRUE, CREATE_NO_WINDOW | CREATE_SUSPENDED, 0, root, &si, &pi)) {
        CloseHandle(r); CloseHandle(w); CloseHandle(nul);
        MessageBox(win, L"The builder's files are missing.\n\nPlease unpack the whole zip first, then start the builder from "
                   L"the unpacked folder.", TITLE, MB_ICONERROR);
        return;
    }
    AssignProcessToJobObject(job, pi.hProcess);
    ResumeThread(pi.hThread);
    CloseHandle(pi.hThread); CloseHandle(w); CloseHandle(nul);
    if (proc) CloseHandle(proc);
    proc = pi.hProcess; busy = 1; failed = 0;
    refresh();
    CloseHandle(CreateThread(0, 0, reader, r, 0, 0));
}

static void add(WCHAR *list, const WCHAR *path)
{
    if (wcslen(list) + wcslen(path) + 8 > 30000) return;
    wcscat(list, L" \""); wcscat(list, path);
    if (list[wcslen(list) - 1] == L'\\') wcscat(list, L"\\");
    wcscat(list, L"\"");
}

static void got(WCHAR *s)
{
    static const WCHAR *item[] = {L"wad", L"psx", L"engine"};
    WCHAR *rest; int i;
    if (!wcsncmp(s, L"@item ", 6)) {
        for (i = 0; i < 3; i++) if (!wcsncmp(s + 6, item[i], wcslen(item[i]))) {
            rest = s + 7 + wcslen(item[i]);
            have[i] = !wcsncmp(rest, L"ok", 2) ? 2 : !wcsncmp(rest, L"warn", 4) ? 1 : 0;
            rest = wcschr(rest, L' ');
            if (rest) SetWindowText(text[i], rest + 1);
        }
    } else if (!wcsncmp(s, L"@progress ", 10)) {
        SendMessage(bar, PBM_SETPOS, _wtoi(s + 10), 0);
        rest = wcschr(s + 10, L' ');
        if (rest) SetWindowText(line, rest + 1);
    } else if (!wcsncmp(s, L"@done ", 6)) {
        SendMessage(bar, PBM_SETPOS, 1000, 0);
        SetWindowText(line, s + 6);
        ShowWindow(bOpen, SW_SHOW);
        FlashWindow(win, TRUE);
        MessageBeep(MB_OK);
    } else if (!wcsncmp(s, L"@note ", 6)) MessageBox(win, s + 6, TITLE, MB_ICONINFORMATION);
    else if (!wcsncmp(s, L"@browser ", 9)) {
        failed = 1;
        SendMessage(bar, PBM_SETPOS, 0, 0);
        SetWindowText(line, L"The download did not work.");
        if (MessageBox(win, L"The download did not work. Are you online?\n\nYour web browser may have more luck. Get the file there "
                       L"now? When it is finished, drop the zip on this window (no need to unpack it).", TITLE,
                       MB_YESNO | MB_ICONWARNING) == IDYES && !wcsncmp(s + 9, L"https://github.com/", 19))
            ShellExecute(win, L"open", s + 9, 0, 0, SW_SHOWNORMAL);
    } else if (!wcsncmp(s, L"@error ", 7)) {
        failed = 1;
        SendMessage(bar, PBM_SETPOS, 0, 0);
        SetWindowText(line, L"Stopped.");
        MessageBox(win, s + 7, TITLE, MB_ICONWARNING);
    }
}

static HWND make(const WCHAR *cls, const WCHAR *txt, DWORD style, int x, int y, int w, int h, int id, HFONT f)
{
    HWND c = CreateWindow(cls, txt, WS_CHILD | WS_VISIBLE | style, px(x), px(y), px(w), px(h), win, (HMENU)(INT_PTR)id,
                          GetModuleHandle(0), 0);
    SendMessage(c, WM_SETFONT, (WPARAM)f, 0);
    return c;
}

static HFONT mkfont(int pt, int weight)
{
    return CreateFont(-MulDiv(pt, dpi, 72), 0, 0, 0, weight, 0, 0, 0, DEFAULT_CHARSET, 0, 0, CLEARTYPE_QUALITY, 0, L"Segoe UI");
}

static void create(void)
{
    static const WCHAR *names[] = {L"Episode 1: Star Base", L"Episode 2: The City", L"Episode 3: Return to Hell"};
    int i;
    font = mkfont(10, FW_NORMAL); bold = mkfont(12, FW_BOLD); big = mkfont(18, FW_BOLD);
    make(L"STATIC", TITLE, 0, 24, 16, 500, 36, 0, big);
    make(L"STATIC", L"Makes SNES ROMs from your own copy of Doom II. Drop your files on this window.", 0,
         24, 54, 560, 22, 0, font);
    for (i = 0; i < 3; i++) {
        mark[i] = make(L"STATIC", L"", SS_CENTER, 24, 90 + 32 * i, 26, 26, ID_FIRST + i, bold);
        text[i] = make(L"STATIC", L"...", SS_NOPREFIX, 56, 93 + 32 * i, i ? 398 : 520, 24, 0, font);
    }
    bPsx = make(L"BUTTON", L"Get from ModDB", WS_TABSTOP, 460, 120, 116, 28, ID_PSX, font);
    bEngine = make(L"BUTTON", L"Download", WS_TABSTOP, 460, 152, 116, 28, ID_ENGINE, font);
    bChoose = make(L"BUTTON", L"Choose files...", WS_TABSTOP, 24, 192, 130, 28, ID_CHOOSE, font);
    for (i = 0; i < 3; i++) {
        ep[i] = make(L"BUTTON", names[i], BS_AUTOCHECKBOX | WS_TABSTOP, 28, 240 + 26 * i, 300, 24, ID_EP1 + i, font);
    }
    bBuild = make(L"BUTTON", L"Build", WS_TABSTOP | BS_DEFPUSHBUTTON, 416, 244, 160, 64, ID_BUILD, bold);
    bar = make(PROGRESS_CLASS, L"", 0, 24, 334, 552, 16, 0, font);
    SendMessage(bar, PBM_SETRANGE32, 0, 1000);
    line = make(L"STATIC", L"", SS_NOPREFIX, 24, 356, 400, 22, 0, font);
    bOpen = make(L"BUTTON", L"Open ROMs folder", WS_TABSTOP, 436, 356, 140, 28, ID_OPEN, font);
    ShowWindow(bOpen, SW_HIDE);
    note = make(L"STATIC", L"Free and unofficial. Your files stay on this computer. Please don't share the ROMs.", 0, 24, 394, 560, 22, 0, font);
}

static LRESULT CALLBACK proc_(HWND h, UINT m, WPARAM w, LPARAM l)
{
    static WCHAR list[32000], buf[32000];
    int i, n;
    switch (m) {
    case WM_CREATE: win = h; create(); return 0;
    case WM_DROPFILES:
        n = DragQueryFile((HDROP)w, 0xFFFFFFFF, 0, 0);
        wcscpy(list, L"add");
        for (i = 0; i < n; i++) { DragQueryFile((HDROP)w, i, buf, 32000); add(list, buf); }
        DragFinish((HDROP)w);
        if (busy) MessageBeep(MB_ICONWARNING); else run(list);
        return 0;
    case WM_COMMAND:
        switch (LOWORD(w)) {
        case ID_CHOOSE: {
            OPENFILENAME o = {sizeof o};
            buf[0] = 0;
            o.hwndOwner = h; o.lpstrFile = buf; o.nMaxFile = 32000;
            o.lpstrFilter = L"Doom II, PSX Doom CE, DOOM-FX (*.wad;*.zip;*.pk3)\0*.wad;*.zip;*.pk3\0All files\0*.*\0";
            o.Flags = OFN_EXPLORER | OFN_ALLOWMULTISELECT | OFN_FILEMUSTEXIST | OFN_NOCHANGEDIR | OFN_HIDEREADONLY;
            if (!GetOpenFileName(&o)) return 0;
            wcscpy(list, L"add");
            WCHAR *f = buf + wcslen(buf) + 1;
            if (!*f) add(list, buf);
            for (; *f; f += wcslen(f) + 1) {
                static WCHAR one[2048];
                _snwprintf(one, 2047, L"%ls%ls%ls", buf, buf[wcslen(buf) - 1] == L'\\' ? L"" : L"\\", f);
                add(list, one);
            }
            run(list);
            return 0; }
        case ID_ENGINE:
            if (MessageBox(h, L"Download the DOOM-FX engine (about 22 MB) from GitHub?\n\nIt is Randy Linden's SNES Doom source "
                           L"code, in SunlitSpace542's version.", TITLE, MB_OKCANCEL | MB_ICONQUESTION) == IDOK) run(L"engine");
            return 0;
        case ID_PSX:
            i = get_psx(h, TITLE);
            if (i == 1) { wcscpy(list, L"add"); add(list, caught); run(list); }
            if (i == 2) SetWindowText(line, L"Waiting for your browser: the file is added here by itself.");
            return 0;
        case ID_EP1: case ID_EP2: case ID_EP3: refresh(); return 0;
        case ID_BUILD:
            wcscpy(list, L"build");
            for (i = 0; i < 3; i++) if (SendMessage(ep[i], BM_GETCHECK, 0, 0) == BST_CHECKED) { wcscat(list, L" "); wcscat(list, i == 0 ? L"1" : i == 1 ? L"2" : L"3"); }
            ShowWindow(bOpen, SW_HIDE);
            run(list);
            return 0;
        case ID_OPEN: {
            WCHAR *e;
            wcscpy(buf, root); e = wcsrchr(buf, L'\\'); if (e) wcscpy(e, L"\\ROMs");
            ShellExecute(h, L"open", buf, 0, 0, SW_SHOWNORMAL);
            return 0; }
        }
        break;
    case WM_TIMER:                              /* is the download from ModDB there? */
        if (w != WATCH || !watching || busy) return 0;
        if (have[1] == 2) { watching = 0; KillTimer(h, WATCH); return 0; }
        if (!look_for_psx()) return 0;
        watching = 0; KillTimer(h, WATCH);
        wcscpy(list, L"add"); add(list, caught);
        run(list);
        FlashWindow(h, TRUE);
        return 0;
    case WM_LINE: got((WCHAR *)l); free((void *)l); return 0;
    case WM_OVER: {
        DWORD code = 0;
        static int first = 1;
        GetExitCodeProcess(proc, &code);
        busy = 0;
        if (code && !failed) { SetWindowText(line, L"Stopped."); MessageBox(h, L"The builder stopped unexpectedly. Please try again.", TITLE, MB_ICONERROR); }
        for (i = 0; i < 3; i++) {               /* tick what can be built, the first time it can */
            static int offered[3];
            int can = have[0] && have[2] && (i == 0 || have[1]);
            if (can && !offered[i]) { offered[i] = 1; SendMessage(ep[i], BM_SETCHECK, BST_CHECKED, 0); }
        }
        refresh();
        GetWindowText(line, buf, 200);
        if (!wcsncmp(buf, L"Looking at", 10) || !wcsncmp(buf, L"Unpacking", 9) || !buf[0] || !wcsncmp(buf, L"Downloading", 11) || (!code && !wcsncmp(buf, L"The download", 12))) {
            SendMessage(bar, PBM_SETPOS, 0, 0);
            SetWindowText(line, watching ? L"Waiting for your browser: the file is added here by itself." : have[0] && have[2] ? L"Ready to build. About 2 minutes per episode." : L"Waiting for your files.");
        }
        if (first) { first = 0; if (__argc > 1) { wcscpy(list, L"add"); for (i = 1; i < __argc; i++) add(list, __wargv[i]); run(list); } }
        return 0; }
    case WM_CTLCOLORSTATIC:
        SetBkColor((HDC)w, GetSysColor(COLOR_WINDOW));
        for (i = 0; i < 3; i++) if ((HWND)l == mark[i]) SetTextColor((HDC)w, colour[have[i]]);
        if ((HWND)l == note) SetTextColor((HDC)w, RGB(110, 110, 110));
        return (LRESULT)GetSysColorBrush(COLOR_WINDOW);
    case WM_CLOSE:
        if (busy && MessageBox(h, L"The builder is still working. Stop it?", TITLE, MB_YESNO | MB_ICONQUESTION) != IDYES) return 0;
        DestroyWindow(h);
        return 0;
    case WM_DESTROY: PostQuitMessage(0); return 0;
    }
    return DefWindowProc(h, m, w, l);
}

int WINAPI wWinMain(HINSTANCE inst, HINSTANCE prev, WCHAR *args, int show)
{
    INITCOMMONCONTROLSEX ic = {sizeof ic, ICC_PROGRESS_CLASS | ICC_STANDARD_CLASSES};
    JOBOBJECT_EXTENDED_LIMIT_INFORMATION ji = {0};
    WNDCLASS wc = {0};
    RECT rc = {0, 0, 0, 0};
    MSG msg;
    WCHAR *e;
    HDC dc = GetDC(0);
    (void)prev; (void)args;
    dpi = GetDeviceCaps(dc, LOGPIXELSX); ReleaseDC(0, dc);
    InitCommonControlsEx(&ic);
    GetModuleFileName(0, root, MAX_PATH * 2);
    e = wcsrchr(root, L'\\'); if (e) wcscpy(e, L"\\files");
    job = CreateJobObject(0, 0);                /* closing the window stops everything it started */
    ji.BasicLimitInformation.LimitFlags = JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE;
    SetInformationJobObject(job, JobObjectExtendedLimitInformation, &ji, sizeof ji);
    wc.lpfnWndProc = proc_; wc.hInstance = inst; wc.lpszClassName = L"Doom2SnesBuilder";
    wc.hCursor = LoadCursor(0, IDC_ARROW); wc.hbrBackground = GetSysColorBrush(COLOR_WINDOW);
    wc.hIcon = LoadIcon(inst, MAKEINTRESOURCE(1));
    RegisterClass(&wc);
    rc.right = px(600); rc.bottom = px(426);
    AdjustWindowRect(&rc, WS_OVERLAPPED | WS_CAPTION | WS_SYSMENU | WS_MINIMIZEBOX, FALSE);
    win = CreateWindowEx(WS_EX_ACCEPTFILES, wc.lpszClassName, TITLE, WS_OVERLAPPED | WS_CAPTION | WS_SYSMENU | WS_MINIMIZEBOX,
                         CW_USEDEFAULT, CW_USEDEFAULT, rc.right - rc.left, rc.bottom - rc.top, 0, 0, inst, 0);
    ShowWindow(win, show);
    refresh();
    run(L"status");
    while (GetMessage(&msg, 0, 0, 0) > 0)
        if (!IsDialogMessage(win, &msg)) { TranslateMessage(&msg); DispatchMessage(&msg); }
    return 0;
}
