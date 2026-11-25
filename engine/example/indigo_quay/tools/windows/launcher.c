/* A windowed entry point for the portable Indigo Quay distribution. */
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <strsafe.h>
#include <wchar.h>

/* CreateProcessW limits the complete command line to 32,767 UTF-16 units. */
enum { BUFFER_SIZE = 32768 };
static WCHAR folder[BUFFER_SIZE];
static WCHAR python[BUFFER_SIZE];
static WCHAR command[BUFFER_SIZE];

static int launch_error(const WCHAR *action, DWORD code) {
    WCHAR detail[512] = L"";
    WCHAR message[1024];
    FormatMessageW(FORMAT_MESSAGE_FROM_SYSTEM | FORMAT_MESSAGE_IGNORE_INSERTS,
                   NULL, code, 0, detail, ARRAYSIZE(detail), NULL);
    StringCchPrintfW(message, ARRAYSIZE(message), L"%ls\n\n%ls (0x%08lX)",
                     action, detail, code);
    MessageBoxW(NULL, message, L"Indigo Quay", MB_OK | MB_ICONERROR);
    return (int)code;
}

int WINAPI wWinMain(HINSTANCE instance, HINSTANCE previous, PWSTR arguments, int show) {
    (void)instance;
    (void)previous;
    (void)show;
    DWORD count = GetModuleFileNameW(NULL, folder, ARRAYSIZE(folder));
    if (!count) {
        return launch_error(L"Windows could not locate the game folder.", GetLastError());
    }
    if (count >= ARRAYSIZE(folder)) {
        return launch_error(L"The game folder path is too long.", ERROR_FILENAME_EXCED_RANGE);
    }
    WCHAR *last = wcsrchr(folder, L'\\');
    if (!last) {
        return launch_error(L"Windows could not locate the game folder.", ERROR_BAD_PATHNAME);
    }
    last[1] = L'\0';  /* Keep the slash so the root of a drive remains absolute. */
    if (FAILED(StringCchPrintfW(python, ARRAYSIZE(python), L"%lsruntime\\pythonw.exe", folder))) {
        return launch_error(L"The bundled runtime path is too long.", ERROR_FILENAME_EXCED_RANGE);
    }

    /* lpApplicationName identifies the exact binary; the original argument tail
       belongs to Python's command-line parser, including quotes and backslashes. */
    if (FAILED(StringCchPrintfW(command, 32767, L"pythonw.exe -B -m engine.example.indigo_quay %ls",
                                arguments))) {
        return launch_error(L"The game launch arguments are too long.", ERROR_BAD_LENGTH);
    }
    STARTUPINFOW startup = {0};
    PROCESS_INFORMATION child = {0};
    startup.cb = sizeof(startup);
    if (!CreateProcessW(python, command, NULL, NULL, FALSE, 0, NULL, folder, &startup, &child)) {
        return launch_error(L"The bundled runtime could not start. Extract the complete game folder and try again.",
                            GetLastError());
    }
    CloseHandle(child.hThread);
    DWORD status = 0;
    if (WaitForSingleObject(child.hProcess, INFINITE) == WAIT_FAILED ||
        !GetExitCodeProcess(child.hProcess, &status)) {
        DWORD error = GetLastError();
        CloseHandle(child.hProcess);
        return launch_error(L"Windows could not read the game's exit status.", error);
    }
    CloseHandle(child.hProcess);
    if (status != 0) {
        WCHAR message[512];
        StringCchPrintfW(message, ARRAYSIZE(message),
                         L"The game closed with exit code 0x%08lX.\n\n"
                         L"To see the startup error, open a terminal in the extracted game folder and run\n"
                         L"runtime\\python.exe -B -m engine.example.indigo_quay", status);
        MessageBoxW(NULL, message, L"Indigo Quay", MB_OK | MB_ICONERROR);
    }
    return (int)status;
}
