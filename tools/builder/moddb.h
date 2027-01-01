/* PSX Doom CE from ModDB. ModDB gives its files to web browsers only, so the browser downloads it. The window looks into the
   Downloads folder meanwhile and takes the file as soon as it is complete. License: GNU GPL v3. */
#include <shlobj.h>

#define WATCH 77                        /* the timer */
static const WCHAR *PSX_FILE = L"https://www.moddb.com/downloads/start/316378";       /* 4.0.0, full version: starts by itself */
static int watching;
static WCHAR caught[MAX_PATH * 2];      /* the finished download */

/* Is this zip PSX Doom CE 4.0.0, and complete? The list of its files is at the end; it has their CRC-32. */
static int is_psx(const WCHAR *path)
{
    static const struct { const char *name; DWORD crc; } want_[] = {{"PSXDOOM.CE.zip", 0x77989087}, {"PSXDOOM.CE.Maps.LostLevels.zip", 0x6af9ccd0},
                                                                    {"game_support.pk3", 0x4a8d49c1}};
    enum { TAIL = 1 << 20 };
    HANDLE f = CreateFile(path, GENERIC_READ, 0, 0, OPEN_EXISTING, 0, 0);       /* shared with nobody: fails while it is written */
    LARGE_INTEGER size, from; DWORD n = 0, i; int k, found = 0; char *b;
    if (f == INVALID_HANDLE_VALUE) return 0;
    b = malloc(TAIL);
    if (b && GetFileSizeEx(f, &size)) {
        from.QuadPart = max(0, size.QuadPart - TAIL);
        if (!SetFilePointerEx(f, from, 0, FILE_BEGIN) || !ReadFile(f, b, TAIL, &n, 0)) n = 0;
    }
    CloseHandle(f);
    for (k = 0; k < 3; k++) {
        DWORD len = (DWORD)strlen(want_[k].name);
        for (i = 0; n >= 46 + len && i <= n - 46 - len; i++) {
            WORD whole; DWORD crc;                                              /* an entry: 46 bytes, then the name with its folder */
            if (memcmp(b + i, "PK\1\2", 4)) continue;
            memcpy(&whole, b + i + 28, 2); memcpy(&crc, b + i + 16, 4);
            if (crc == want_[k].crc && whole >= len && i + 46 + whole <= n && !memcmp(b + i + 46 + whole - len, want_[k].name, len)) { found++; break; }
        }
    }
    free(b);
    return found == 3;
}

/* Is it in the Downloads folder? -> 1, and its path in caught */
static int look_for_psx(void)
{
    static WCHAR dir[MAX_PATH], path[MAX_PATH * 2];
    WIN32_FIND_DATA d; HANDLE h; int found = 0; PWSTR p = 0;
    if (!GetEnvironmentVariable(L"BUILDER_TEST_DOWNLOADS", dir, MAX_PATH)) {
        *dir = 0;
        if (SHGetKnownFolderPath(&FOLDERID_Downloads, 0, 0, &p) == S_OK && wcslen(p) < MAX_PATH) wcscpy(dir, p);
        CoTaskMemFree(p);
        if (!*dir) return 0;
    }
    _snwprintf(path, MAX_PATH * 2 - 1, L"%ls\\*.zip", dir);
    h = FindFirstFile(path, &d);
    if (h == INVALID_HANDLE_VALUE) return 0;
    do {
        if (d.dwFileAttributes & (FILE_ATTRIBUTE_DIRECTORY | FILE_ATTRIBUTE_OFFLINE) || (!d.nFileSizeHigh && d.nFileSizeLow < 60000000)) continue;
        _snwprintf(path, MAX_PATH * 2 - 1, L"%ls\\%ls", dir, d.cFileName);
        if (is_psx(path)) { wcscpy(caught, path); found = 1; }
    } while (!found && FindNextFile(h, &d));
    FindClose(h);
    return found;
}

/* "Get from ModDB" was pressed -> 1: it is here already, 2: the browser is getting it */
static int get_psx(HWND h, const WCHAR *title)
{
    WCHAR s[4];
    if (look_for_psx()) return 1;
    if (MessageBox(h, L"Download PSX Doom CE 4.0.0 from ModDB?\n\nYour web browser opens and the download starts by itself. It is a big file.\n\n"
                   L"Leave this window open: when the file is in your Downloads folder, it is added here by itself. If you save it "
                   L"somewhere else, drop it on this window.", title, MB_OKCANCEL | MB_ICONQUESTION) != IDOK) return 0;
    if (!GetEnvironmentVariable(L"BUILDER_TEST_DOWNLOADS", s, 4)) ShellExecute(h, L"open", PSX_FILE, 0, 0, SW_SHOWNORMAL);
    watching = 1;
    SetTimer(h, WATCH, 2000, 0);
    return 2;
}
